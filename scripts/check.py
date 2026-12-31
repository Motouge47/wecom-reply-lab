"""Offline repository checks. Uses only the Python 3.10+ standard library."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
from threading import Thread
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as XML
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
LAB = ROOT / "lab"
sys.path.insert(0, str(LAB))
from cases import CASES, run_case
from serve import HTTPServer, LabHandler
from pack_workbench import WORKBENCH, SLOTS, build


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def page(path):
    return path.read_text(encoding="utf-8")


def sheet(book, index):
    doc = XML.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
    shared = []
    if "xl/sharedStrings.xml" in book.namelist():
        shared = ["".join(si.itertext()) for si in XML.fromstring(book.read("xl/sharedStrings.xml"))]
    result = {}
    for cell in doc.findall(".//{*}c"):
        address, kind = cell.get("r"), cell.get("t")
        require(kind != "e", f"Spreadsheet error on tab {index}, cell {address}")
        value = cell.findtext("{*}v") or ""
        if kind == "s":
            value = shared[int(value)]
        elif kind == "inlineStr":
            value = "".join(cell.find("{*}is").itertext())
        result[address] = value
    return result


def rows(path, prefix):
    lines = page(DOCS / path).splitlines()
    return [[v.strip() for v in line.strip("|").split("|")]
            for line in lines if re.match(r"^\| " + prefix + r"\d\d \|", line)]


def check_plan():
    files = [("validation.md", "V", 25, 2), ("roadmap.md", "T", 28, 3),
             ("PRD.md", "F", 13, 4), ("operations.md", "R", 12, 5),
             ("templates.md", "A", 14, 8)]
    with ZipFile(DOCS / "plan.xlsx") as book:
        require(book.testzip() is None, "Workbook is damaged")
        info = XML.fromstring(book.read("xl/workbook.xml"))
        names = [s.get("name") for s in info.findall(".//{*}sheet")]
        require(len(names) == 11 and names[-2:] == ["人工基线", "并行估算"], "Unexpected workbook structure")
        sheets = {index: sheet(book, index) for index in range(1, 12)}
        ids = set()
        for filename, prefix, size, index in files:
            table = rows(filename, prefix)
            require(len(table) == size, f"Wrong row count in {filename}")
            for offset, record in enumerate(table):
                key = f"{prefix}{offset+1:02d}"
                require(record[0] == key, f"Missing or unordered ID {key}")
                ids.add(key)
                for col, value in enumerate(record):
                    cell = f"{chr(66+col)}{6+offset}"
                    require(sheets[index].get(cell) == value, f"{filename} differs from workbook at {key} / {cell}")
        tasks = rows("roadmap.md", "T")
        seen = set()
        for task in tasks:
            prereqs = set(task[7].split()) - {"—"}
            require(prereqs <= seen, f"Unknown or cyclic dependency at {task[0]}")
            seen.add(task[0])
        for filename, prefix, *_ in files:
            for row in rows(filename, prefix):
                for key in re.findall(r"\b[FTVRA]\d\d\b", " ".join(row)):
                    require(key in ids, f"Unknown requirement or test {key}")
        issues = rows("issues.md", "B")
        require(len(issues) == 12, "Missing issue groups")
        task_sheet = XML.fromstring(book.read("xl/worksheets/sheet3.xml"))
        formulas = {cell.get("r"): cell.findtext("{*}f") or ""
                    for cell in task_sheet.findall(".//{*}c")}
        seen_urls = set()
        covered = []
        for issue in issues:
            keys = issue[4].split()
            link = re.search(r"\((https://github\.com/Motouge47/wecom-reply-lab/issues/(\d+))\)", issue[3])
            require(link and link[1] not in seen_urls, "Check online issue links")
            seen_urls.add(link[1])
            for key in keys:
                addr = f"M{int(key[1:]) + 5}"
                require(link[1] + '"' in formulas.get(addr, "") and sheets[3].get(addr) == "#" + link[2],
                        f"Check issue link in {addr} for {key}")
            covered.extend(keys)
            group = [task for task in tasks if task[0] in keys]
            require(sum(int(t[6]) for t in group) == int(issue[6]), "Issue hours differ")
            require(all(t[1] == issue[1] and t[3] == issue[2] for t in group), "Milestone mismatch")
            require(set(issue[5].split()) <= ids, "Unknown validation item")
        require(sorted(covered) == [t[0] for t in tasks[3:]], "Missing or duplicate tasks")
        parallel = rows("parallel-plan.md", "T")
        require([r[0] for r in parallel] == [t[0] for t in tasks[3:26]], "Invalid Codex task order")
        for i, record in enumerate(parallel, 6):
            for j, value in enumerate(record):
                require(sheets[11].get(f"{chr(66+j)}{i}") == value, f"Mismatch on {record[0]}")
            require(int(record[4]) <= int(record[5]) and int(record[6]) <= int(record[7]), "Reversed estimates")
        for j, letter in enumerate("CDEF", 4):
            minutes = sum(int(record[j]) for record in parallel)
            require(abs(minutes / 60 - float(sheets[1][letter+"17"])) < 0.0001, "Time range mismatch")
        require(sheets[11]["D33"] == "保守上限" and sheets[1]["G21"] == "16", "Check budget mode and days")
        require(abs(float(sheets[7]["C16"]) - float(sheets[1]["D17"])) < 0.0001, "Wrong personal hours")
        for ix, (suite, normal, safe, stops) in enumerate([
                ("dev", 9, 17, 3), ("first", 0, 20, 6),
                ("second", 16, 18, 4), ("final", 14, 20, 6)], 37):
            baseline = [sheets[11].get(f"{c}{ix}") for c in "CFGHJ"]
            require(baseline == [suite, str(normal), str(safe), str(stops), "未达标"],
                    "Historical benchmark mismatch")
        print("Codex plan OK:", len(parallel), "tasks")
        first_scope = sum(int(t[6]) for t in tasks if t[3] == "P0")
        require(first_scope == int(float(sheets[1]["C30"])), "Hours differ from overview")
        for i in range(7):
            estimate = sum(int(t[6]) for t in tasks if t[2] == f"W{i+1}")
            require(estimate == int(float(sheets[1][f"D{33+i}"])), "Week total mismatch")
        for col in ["J", "K"]:
            passed = {sheets[2][f"B{i}"] for i in range(6, 31) if sheets[2][f"{col}{i}"] == "通过"}
            require(passed == {"V14", "V15", "V17", "V18"}, "Public template must not imply unverified acceptance")
        require(sheets[1]["D6"] == "4" and sheets[2]["J21"] == "受阻" and sheets[2]["K21"] == "受阻",
                "Incorrect offline evidence or unresolved content status")
        require(sheets[1]["F6"] == "仅离线", "Invalid release state in public template")
        for tab, last in [(6, 17), (7, 14)]:
            require(not any(sheets[tab].get(f"C{i}") for i in range(6, last+1)), "Do not publish private metrics")
        require(not any(sheets[10].get(f"{column}{i}") for i in range(6, 20)
                        for column in "DEFGHI"), "Do not publish a filled baseline")
        require(sheets[10]["J22"] == "补齐或更正", "Baseline template should be empty")
        refs = rows("feasibility.md", "S")
        require(len(refs) == 26, "Check evidence index")
        for i, row in enumerate(refs, 6):
            require(row[0] == sheets[9].get(f"B{i}"), "Source ID mismatch")
            link = re.search(r"\((https://[^)]+)\)", row[2])
            require(link is not None and link[1] in book.read("xl/worksheets/sheet9.xml").decode("utf-8"), "Source link mismatch")
    print("Plan OK:", len(ids), "records,", first_scope, "solo comparison hours,", len(refs), "public references")


def check_links():
    for folder in (ROOT, DOCS, LAB, ROOT/".github", ROOT/".github"/"ISSUE_TEMPLATE"):
        for md in folder.glob("*.md"):
            for link in re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", page(md)):
                target = urlsplit(link)
                if target.scheme in {"https", "http"}:
                    continue
                if target.path:
                    local = (md.parent / unquote(target.path)).resolve()
                    require(local.is_relative_to(ROOT) and local.exists(), f"Bad relative link in {md.name}: {link}")
    print("Local links OK")


def check_demo():
    raw = page(LAB / "index.html")
    desk = build()
    require("connect-src 'none'" in desk and desk.count("<script>") == 3 and
            not re.search(r"<(?:link|script|img|iframe)\b[^>]*\s(?:src|href)\s*=", desk, re.I),
            "Standalone workbench must contain its assets and disable remote connections")
    cached = json.loads(raw.split("const snapshots=", 1)[1].split(";\nconst live=", 1)[0])
    live = json.loads(json.dumps([run_case(k) for k in CASES]))
    require(cached == live and all(s["ok"] for s in live), "Stale or incorrect snapshot")
    with HTTPServer(("127.0.0.1", 0), LabHandler) as srv:
        worker = Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        worker.start()
        try:
            def fetch(path, status=200, host=None):
                h = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
                try:
                    h.request("GET", path, headers={"Host":host} if host else {})
                    r = h.getresponse()
                    require(r.status == status, f"HTTP {r.status} for {path}")
                    return r.read()
                finally:
                    h.close()
            require(json.loads(fetch("/health"))["wecom_connected"] is False, "Demo must be isolated")
            require(fetch("/").decode("utf-8").replace("\r\n","\n") == raw, "Wrong lab page")
            require(fetch("/workbench/").decode("utf-8").replace("\r\n", "\n") ==
                    page(WORKBENCH / "index.html"), "Wrong inbox page")
            for _, filename, tag in SLOTS:
                content = page(WORKBENCH / filename)
                require(fetch("/workbench/" + filename).decode("utf-8").replace("\r\n", "\n") ==
                        content, "Asset drift: " + filename)
                require(f"<{tag}>{content}</{tag}>" in desk, "Standalone drift: " + filename)
            fetch("/workbench/state.test.js", 404)
            fetch("/engine.py", 404)
            fetch("/simulate/not-a-case", 404)
            fetch("/health", 400, "other.invalid")
            for result in live:
                require(json.loads(fetch("/simulate/" + result["code"])) == result, "HTTP example drift")
        finally:
            srv.shutdown()
            worker.join(timeout=3)
    print("Replay, loopback service and standalone workbench OK:", len(live), "scenarios")


if __name__ == "__main__":
    check_plan()
    check_links()
    check_demo()
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", str(LAB), "-q"],
                   cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "evaluate.py")],
                   cwd=ROOT, check=True)
    print("Repository checks passed. Content acceptance is separate. No real account was used.")
