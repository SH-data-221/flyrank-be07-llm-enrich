"""Run the eval set through the live endpoint. Usage: python evals/run_eval.py [base_url]

Each case costs 1 model call (2 if it needs a repair). 8 cases ~ 8-10 calls.
"""
import json
import sys
from datetime import date
from pathlib import Path

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))

hits, failed, rows, version = 0, [], [], "?"
with httpx.Client(timeout=120) as http:
    for case in cases:
        r = http.post(f"{BASE}/enrich", json=case["input"])
        body = r.json()
        version = body.get("prompt_version", version)
        got = body.get("category") if r.status_code == 200 else f"HTTP {r.status_code}"
        ok = got == case["expected_category"]
        hits += ok
        if case["expected_category"] == "other" and ok and body.get("confidence", 1) >= 0.5:
            ok_note = " (but confidence >= 0.5)"
        else:
            ok_note = ""
        rows.append(f"{'PASS' if ok else 'FAIL'}  #{case['id']}  expected={case['expected_category']:<16} got={got:<16} "
                    f"conf={body.get('confidence', '-')}  repaired={body.get('repaired', '-')}{ok_note}  {case['input']['title'][:40]}")
        if not ok:
            failed.append(case["id"])

print("\n".join(rows))
print(f"\ncategory accuracy: {hits}/{len(cases)} = {hits / len(cases):.0%}   prompt={version}   date={date.today().isoformat()}")
print(f"failed cases: {failed or 'none'}")
