"""Windows-only, synthetic two-logical-processor measurement. JSON to stdout.

Run with python -B scripts/measure_windows.py. The coordinator never changes
its affinity. Only each short-lived worker restricts its own allowed CPUs.
"""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import subprocess
import sys
import time


LAB = Path(__file__).resolve().parents[1] / "lab"
COUNT = 1000
HTTP_CALLS = 30
TRIALS = 3


class CheckFailed(Exception):
    """Only constant messages from this file may be shown in the report."""


def ensure(ok, message):
    if not ok:
        raise CheckFailed(message)


def affinity_and_memory():
    ensure(os.name == 'nt', 'Windows only')
    size = ct.c_size_t
    k32 = ct.WinDLL('kernel32', use_last_error=True)
    psapi = ct.WinDLL('psapi', use_last_error=True)
    get_self = k32.GetCurrentProcess
    get_self.argtypes = []
    get_self.restype = wt.HANDLE
    proc = get_self()
    ptr = ct.POINTER(size)
    read_mask = k32.GetProcessAffinityMask
    read_mask.argtypes = [wt.HANDLE, ptr, ptr]
    read_mask.restype = wt.BOOL
    set_mask = k32.SetProcessAffinityMask
    set_mask.argtypes = [wt.HANDLE, size]
    set_mask.restype = wt.BOOL
    permitted, system = size(), size()
    if not read_mask(proc, ct.byref(permitted), ct.byref(system)):
        raise ct.WinError(ct.get_last_error())
    available = [1 << i for i in range(ct.sizeof(size)*8) if (1 << i) & permitted.value]
    ensure(len(available) >= 2, 'Worker requires two allowed logical CPUs')
    mask = sum(available[:2])
    if not set_mask(proc, mask):
        raise ct.WinError(ct.get_last_error())
    if not read_mask(proc, ct.byref(permitted), ct.byref(system)):
        raise ct.WinError(ct.get_last_error())
    ensure(mask == permitted.value and mask.bit_count() == 2, 'Affinity verification failed')

    class ProcessMemoryCountersEx(ct.Structure):
        _fields_ = [('cb', wt.DWORD), ('PageFaultCount', wt.DWORD)] + [
            (f, size) for f in [
                'PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
                'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage', 'QuotaNonPagedPoolUsage',
                'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage']]
    get_mem = psapi.GetProcessMemoryInfo
    get_mem.argtypes = [wt.HANDLE, ct.POINTER(ProcessMemoryCountersEx), wt.DWORD]
    get_mem.restype = wt.BOOL

    def snapshot():
        counters = ProcessMemoryCountersEx()
        counters.cb = ct.sizeof(counters)
        if not get_mem(proc, ct.byref(counters), counters.cb):
            raise ct.WinError(ct.get_last_error())
        return {field: round(getattr(counters, field) / 1048576, 3)
                for field in ('WorkingSetSize','PeakWorkingSetSize','PrivateUsage')}
    return permitted.value.bit_count(), snapshot


def trial():
    ncpu, memory = affinity_and_memory()
    import hashlib
    import http.client
    import sqlite3
    import threading
    from socketserver import TCPServer

    sys.path.insert(0, str(LAB))

    def fingerprint():
        return {
            f.removesuffix(".py"): hashlib.sha256((LAB / f).read_bytes()).hexdigest()
            for f in ("serve.py", "cases.py", "engine.py", "routing.py")
        }

    before = fingerprint()
    from serve import LabHandler, HTTPServer
    from engine import Engine, Event, MockChannel, REPLIES, ACCOUNT

    class LocalHTTPServer(HTTPServer):
        def server_bind(self):
            # Avoid HTTPServer's reverse lookup. The only endpoint is loopback.
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address

    record = {
        "cpu_count_verified": ncpu,
        "python": sys.version.split()[0],
        "sqlite": sqlite3.sqlite_version,
        "windows_build": sys.getwindowsversion().build,
        "snapshots_mib": {},
        "source_sha256": before,
    }

    def sample(stage):
        record["snapshots_mib"][stage] = memory()

    def template(i):
        return list(REPLIES)[i % len(REPLIES)]

    def message(i):
        return Event(f"local-{i}", peer=("guest-A", "guest-B")[i % 2],
                     text=template(i) + "？")

    starter = time.perf_counter()
    with LocalHTTPServer(("127.0.0.1", 0), LabHandler) as srv:
        def get(path):
            client = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
            try:
                client.request("GET", path)
                response = client.getresponse()
                raw = response.read()
                ensure(response.status == 200, "unexpected HTTP response")
                return json.loads(raw)
            finally:
                client.close()

        db = Engine()
        db.set_online(True)
        recipient = MockChannel()
        worker = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02},
                                  daemon=True)
        worker.start()
        try:
            ensure(get("/health") == {"mode": "mock-only", "wecom_connected": False},
                   "unsafe mode")
            sample("ready_idle")
            durations = []
            for _ in range(HTTP_CALLS):
                start = time.perf_counter()
                result = get("/simulate/regular")
                durations.append((time.perf_counter() - start) * 1000)
                ensure(result["code"] == "regular" and result["ok"]
                       and len(result["receipts"]) == 1, "invalid demo case")
            durations.sort()
            half = HTTP_CALLS // 2
            record["loopback_http"] = {
                "requests": HTTP_CALLS,
                "elapsed_ms": round(sum(durations), 3),
                "median_ms": round((durations[(HTTP_CALLS-1)//2] + durations[half]) / 2, 3),
                "p95_ms": round(durations[(95 * HTTP_CALLS + 99)//100 - 1], 3),
            }
            sample("http_warm")

            # Separate Engine run, with a fixed logical clock and no HTTP ingest.
            t0 = time.perf_counter()
            cpu0 = time.process_time()
            for j in range(COUNT):
                ensure(db.receive(message(j), 0) == "pending", "first pass")
            t1 = time.perf_counter()
            sample("pending")
            for j in range(COUNT):
                ensure(db.receive(message(j), 0) == "duplicate", "duplicate pass")
            t2 = time.perf_counter()
            sample("replayed")
            outcomes = db.dispatch(recipient, 0)
            end = time.perf_counter()
            cpu_end = time.process_time()
            sample("dispatched")

            ensure(len(outcomes) == COUNT and set(outcomes) == {"confirmed"},
                   "invalid delivery outcomes")
            actual = set(recipient.receipts)
            expected = {
                (ACCOUNT, message(i).peer, message(i).mid, "【自动助手】" + REPLIES[template(i)])
                for i in range(COUNT)
            }
            ensure(len(recipient.receipts) == COUNT and actual == expected,
                   "wrong peer, content or delivery count")
            rows = db.states()
            ensure(len(rows) == COUNT and all(item[2] == "confirmed" for item in rows),
                   "invalid state")
            ensure(db.dispatch(recipient, 0) == [] and len(recipient.receipts) == COUNT,
                   "redelivery")
            ensure(get("/health")["wecom_connected"] is False, "invalid final health status")
            sample("verified_with_test_data")
            record["engine"] = {
                "new": COUNT, "replays": COUNT, "receipt_count": len(recipient.receipts),
                "unique_expected_matches": len(actual), "extra": len(recipient.receipts) - COUNT,
                "elapsed_ms": round((end - t0) * 1000, 3),
                "enqueue_ms": round((t1 - t0) * 1000, 3),
                "replay_ms": round((t2 - t1) * 1000, 3),
                "dispatch_ms": round((end - t2) * 1000, 3),
                "process_cpu_ms": round((cpu_end - cpu0) * 1000, 3),
            }
        finally:
            srv.shutdown()
            worker.join(timeout=3)
            db.close()
    ensure(before == fingerprint(), "code changed during trial")
    record["total_wall_ms_excluding_imports"] = round((time.perf_counter() - starter) * 1000, 3)
    return record


def bounds(seq):
    values = sorted(seq)
    return {"min": values[0], "median": values[len(values)//2], "max": values[-1]}


def measure():
    results = []
    for _ in range(TRIALS):
        worker = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--worker"],
            capture_output=True, timeout=30, check=False,
        )
        ensure(worker.stdout, "worker returned no data")
        report = json.loads(worker.stdout)
        if worker.returncode:
            raise CheckFailed(report.get("error", "worker failed"))
        results.append(report)
    ensure(all(r["source_sha256"] == results[0]["source_sha256"] for r in results),
           "source drift")
    samples = [r["snapshots_mib"] for r in results]
    summary = {
        "trials": len(results), "new_per_trial": COUNT, "repeats_per_trial": COUNT,
        "http_per_trial": HTTP_CALLS,
        "ready_working_mib": bounds(s["ready_idle"]["WorkingSetSize"] for s in samples),
        "ready_private_mib": bounds(s["ready_idle"]["PrivateUsage"] for s in samples),
        "peak_working_mib": bounds(s["verified_with_test_data"]["PeakWorkingSetSize"]
                                  for s in samples),
        "max_sampled_private_mib": bounds(max(p["PrivateUsage"] for p in s.values())
                                         for s in samples),
        "engine_ms": bounds(r["engine"]["elapsed_ms"] for r in results),
        "loopback_http_p95_ms_per_trial": bounds(r["loopback_http"]["p95_ms"] for r in results),
    }
    return {
        "summary": summary, "workers": results,
        "scope": {
            "windows_python_worker_only": True,
            "includes_loopback_client_and_verification_data": True,
            "memory_limit_imposed": False, "sqlite_in_memory": True,
            "external_messaging": False, "live_inference": False,
            "persistence_tested": False, "sustained_load_tested": False,
        },
    }


def main():
    try:
        ensure(os.name == "nt", "Windows only")
        ensure(sys.argv[1:] in ([], ["--worker"]), "unexpected arguments")
        report = trial() if sys.argv[1:] else measure()
    except Exception as exc:
        # Do not expose process handles, paths, network details or raw error text.
        error = str(exc) if isinstance(exc, CheckFailed) else type(exc).__name__
        print(json.dumps({"error": error}))
        return 1
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
