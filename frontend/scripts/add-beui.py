"""Install beUI components (https://beui.dev) as source into src/.

Usage: python scripts/add-beui.py slug [slug ...]
Each registry item lists every file it needs (helpers included); existing files are kept.
Prints the npm packages the installed files require.
"""
import json
import sys
import urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
deps: set[str] = set()

for slug in sys.argv[1:]:
    with urllib.request.urlopen(f"https://beui.dev/r/{slug}", timeout=30) as r:
        item = json.load(r)
    deps.update(item.get("dependencies", []))
    for f in item["files"]:
        if "/previews/" in f["path"]:
            continue
        dest = SRC / f["path"]
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f["content"], encoding="utf-8")
        print("wrote", f["path"])

print("deps:", " ".join(sorted(deps)))
