"""Package the four fixed desk assets as a portable offline HTML file."""
from __future__ import annotations

import argparse
import base64
import hashlib
from pathlib import Path
import re

WORKBENCH = Path(__file__).resolve().parents[1] / "workbench"
SLOTS = (
    ('<link rel="stylesheet" href="style.css">', 'style.css', 'style'),
    ('<script src="data.js"></script>', 'data.js', 'script'),
    ('<script src="state.js"></script>', 'state.js', 'script'),
    ('<script src="app.js"></script>', 'app.js', 'script'),
)


def _read(filename: str) -> str:
    path = WORKBENCH / filename
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"Expected a regular workbench file: {filename}")
    return path.read_text(encoding="utf-8-sig")


def build() -> str:
    """Inline only known sources. Never change the source directory."""
    page = _read("index.html")
    head = re.search(r"<head\b[^>]*>", page, re.IGNORECASE)
    if not head:
        raise ValueError("Missing workbench document head")
    offset = head.end()
    pieces = []
    hashes = []
    for placeholder, name, tag in SLOTS:
        if page.count(placeholder) != 1 or page.find(placeholder) < offset:
            raise ValueError(f"Missing, duplicate or out-of-order workbench slot: {name}")
        src = _read(name)
        if re.search(r"</" + tag + r"(?=[\s/>])", src, re.IGNORECASE):
            raise ValueError(f"Cannot safely inline {name}")
        if tag == "script":
            digest = hashlib.sha256(src.encode("utf-8")).digest()
            hashes.append("'sha256-" + base64.b64encode(digest).decode("ascii") + "'")
        start = page.index(placeholder)
        pieces.extend((page[offset:start], f"<{tag}>{src}</{tag}>"))
        offset = start + len(placeholder)
    policy = (
        "default-src 'none'; script-src " + " ".join(hashes) + "; "
        "style-src 'unsafe-inline'; img-src data:; connect-src 'none'; "
        "object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'"
    )
    meta = f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
    return page[:head.end()] + meta + "".join(pieces) + page[offset:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .html file to create")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("Choose an output name ending in .html")
    try:
        page = build()
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(page)
    except FileExistsError:
        parser.error("The output already exists. Choose a new file.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
