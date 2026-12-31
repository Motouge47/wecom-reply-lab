"""Linux VM capacity probe for the synthetic inbox. No credentials or external services."""
from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import sqlite3
import sys
from threading import Event, Thread


def memory_kib():
    """Guest-wide counters in KiB. Linux containers may see their host here."""
    fields = {}
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        key, _, value = line.partition(":")
        if key in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
            quantity, units = value.split()
            if units != "kB":
                raise ValueError("Unexpected memory units")
            fields[key] = int(quantity)
    if len(fields) != 4:
        raise ValueError("MemAvailable or swap counters unavailable")
    return fields


def measure(rounds):
    import resource
    from measure_lab import replay, require, stop_probes
    from serve import HTTPServer, LabHandler
    from cases import CASES

    before = memory_kib()
    readings = [before["MemAvailable"]]
    stop = Event()
    errors = []

    def watch():
        try:
            while not stop.wait(0.05):
                readings.append(memory_kib()["MemAvailable"])
        except Exception:
            errors.append("Sampling interrupted")

    reports = []
    with HTTPServer(("127.0.0.1", 0), LabHandler) as srv:
        def get(url):
            client = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=15)
            try:
                client.request("GET", url)
                response = client.getresponse()
                require(response.status == 200, "Loopback HTTP error")
                return response.read()
            finally:
                client.close()

        server = Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        sampler = Thread(target=watch, daemon=True)
        server.start()
        sampler.start()
        try:
            require(json.loads(get("/health")) == {"mode": "mock-only", "wecom_connected": False},
                    "Unexpected service mode")
            require(b"desk" in get("/workbench/"), "Missing inbox")
            for name in ("style.css", "app.js", "data.js", "state.js"):
                require(bool(get("/workbench/" + name)), "Missing asset")
            for _ in range(rounds):
                for case in CASES:
                    result = json.loads(get("/simulate/" + case))
                    require(result["code"] == case and result["ok"], "Scenario failed")
                batch = replay()
                require(batch["local_receipts"] == batch["unique"] == 1000, "Check receipts")
                reports.append({"scenarios": len(CASES), "new": batch["unique"],
                                "replayed": batch["duplicate_inputs"],
                                "receipts": batch["local_receipts"],
                                "db_bytes": batch["db_bytes_after_close"]})
                readings.append(memory_kib()["MemAvailable"])
            stops = stop_probes()
            require(len(stops) == 6 and not any(row["unexpected_after"] for row in stops),
                    "Check pause behavior")
        finally:
            srv.shutdown()
            stop.set()
            sampler.join(timeout=5)
            server.join(timeout=5)
    require(not server.is_alive() and not sampler.is_alive() and not errors, "Worker failed")
    after = memory_kib()
    readings.append(after["MemAvailable"])
    return {
        "mode": "synthetic-loopback", "python": sys.version.split()[0],
        "kernel": os.uname().release, "sqlite": sqlite3.sqlite_version,
        "logical_cpus": os.cpu_count(), "allowed_cpus": len(os.sched_getaffinity(0)),
        "memory_kib": {"before": before, "after": after, "samples": len(readings),
                       "minimum_sampled_available": min(readings),
                       "process_max_rss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
        "rounds": reports, "pause_checks": len(stops),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3, choices=range(1, 11),
                        help="Number of serial batches (default 3)")
    args = parser.parse_args()
    if not sys.platform.startswith("linux"):
        parser.error("Run inside the target Linux VM with /proc mounted")
    print(json.dumps(measure(args.rounds), sort_keys=True))


if __name__ == "__main__":
    main()
