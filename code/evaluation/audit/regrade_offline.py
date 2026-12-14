"""Offline: regrade every scored row (final and first verified submission) with the current deterministic graders.
No model client is created. Writes a JSON summary next to this script."""
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "code" / "runs" / "audit-scored-v2-20261213"
OUT.mkdir(parents=True, exist_ok=True)
CODE = ROOT / "code"
RUN = CODE / "runs" / "scored-v2-20261213"
sys.path[:0] = [str(CODE / "evaluation"), str(CODE)]
sys.dont_write_bytecode = True
from campaign.data import read_requests  # noqa: E402
from graders import Evidence, grade_row  # noqa: E402

csv.field_size_limit(10 ** 8)
reqs = {r.case_id: r.as_dict() for r in read_requests(ROOT / "dataset" / "marketing_requests.csv")}
final = {r["case_id"]: r for r in csv.DictReader(open(ROOT / "output.csv", encoding="utf-8", newline=""))}
_old = json.load(open(RUN / "evaluation-attempt-1.json", encoding="utf-8"))
old = {r["case_id"]: r for r in (_old if isinstance(_old, list) else _old["cases"])}
ev = Evidence(ROOT / "dataset")


def first_row(cid):
    for line in (RUN / "traces" / f"{cid}.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["event"] == "plan_submitted" and not e.get("issues") and e.get("row"):
            return e["row"]
    return None


out = {}
for cid, req in reqs.items():
    saved = json.loads((RUN / "rows" / f"{cid}.json").read_text(encoding="utf-8"))
    retrieved = set(saved.get("retrieved") or [])
    det = grade_row(ev, req, final[cid], None, retrieved)
    fr = first_row(cid)
    fdet = grade_row(ev, req, fr, None, retrieved) if fr else None
    o = old[cid]
    out[cid] = {
        "final_verdict": det["verdict"],
        "final_fail_codes": sorted({f["code"] for f in det["findings"] if f["severity"] == "fail"}),
        "final_fail_msgs": [f["message"] for f in det["findings"] if f["severity"] == "fail"][:6],
        "warn_codes": sorted({f["code"] for f in det["findings"] if f["severity"] == "warn"}),
        "first_verdict": fdet and fdet["verdict"],
        "first_fail_codes": sorted({f["code"] for f in (fdet or {}).get("findings", []) if f["severity"] == "fail"}),
        "first_differs": bool(fr) and fr != saved["row"],
        "old_verdict": o["verdict"],
        "old_det_verdict": (o.get("deterministic") or {}).get("verdict"),
        "old_det_fail_codes": sorted({f["code"] for f in (o.get("deterministic") or {}).get("findings", []) if f["severity"] == "fail"}),
    }
(OUT / "regrade.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
c = collections.Counter
print("rows:", len(out))
print("final det verdicts now:", dict(c(v["final_verdict"] for v in out.values())))
print("old det verdicts:", dict(c(v["old_det_verdict"] for v in out.values())))
print("old overall verdicts:", dict(c(v["old_verdict"] for v in out.values())))
print("changed det verdict:", {k: (v["old_det_verdict"], v["final_verdict"], v["old_det_fail_codes"]) for k, v in out.items()
                              if v["old_det_verdict"] != v["final_verdict"]})
print("final FAIL:", {k: (v["final_fail_codes"], v["final_fail_msgs"][:2]) for k, v in out.items() if v["final_verdict"] == "FAIL"})
print("first-submission det FAIL:", {k: v["first_fail_codes"] for k, v in out.items() if v["first_verdict"] == "FAIL"})
print("warn code counts:", dict(c(w for v in out.values() for w in v["warn_codes"])))
