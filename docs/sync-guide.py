#!/usr/bin/env python3
"""Embed writing/lint-rules.json in docs/harness-guide.html, so the browser demo
runs the same tier 1 and 2 rules as the hook. Run it after changing the rules.

  python3 docs/sync-guide.py           update the page
  python3 docs/sync-guide.py --check   exit 1 if the page is out of date"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs" / "harness-guide.html"
START, END = "/* RULES:START */", "/* RULES:END */"
KEYS = ("hard_bans", "max_bold_spans", "tell_words", "tell_patterns", "statistics")

rules = json.loads((ROOT / "writing" / "lint-rules.json").read_text(encoding="utf-8"))
data = json.dumps({k: rules[k] for k in KEYS}, indent=1).replace("<", "\\u003c")
page = PAGE.read_text(encoding="utf-8")
head, rest = page.split(START)
tail = rest.split(END)[1]
updated = f"{head}{START}\nconst RULES = {data};\n{END}{tail}"

if "--check" in sys.argv:
    if updated != page:
        sys.exit("docs/harness-guide.html is out of date: run python3 docs/sync-guide.py")
    print("up to date")
else:
    PAGE.write_text(updated, encoding="utf-8")
    print(f"embedded {len(rules['tell_words'])} words and {len(rules['tell_patterns'])} patterns")
