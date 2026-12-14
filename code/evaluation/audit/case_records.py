"""Read-only dump of the SOURCE records relevant to one case, straight from dataset/*.sqlite (independent of the
agent's tools). For auditors. Usage (from the repo root): python code/evaluation/audit/case_records.py case_157 [--no-video]

Records dated after the request's as_of are kept but marked "after_cutoff": true, so an auditor can check temporal
authority (which signed report was available at the cutoff, which limit was in force at the deadline)."""
import csv
import io
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DS = ROOT / "dataset"


def q(db, sql, args=()):
    c = sqlite3.connect(f"file:{(DS / db).as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return [dict(r) for r in c.execute(sql, args)]


def main(cid, video=True):
    req = next(r for r in csv.DictReader(io.StringIO((DS / "marketing_requests.csv").read_text(encoding="utf-8-sig"), newline=""))
               if r["case_id"] == cid)
    as_of = req["as_of"]
    scopes = q("case_scopes.sqlite", "select * from case_scopes where case_id=?", (cid,))
    sids = [s["scope_id"] for s in scopes]
    ph = ",".join("?" * len(sids))
    ads = q("ads.sqlite", "select * from ads where campaign_id=?", (req["campaign_id"],))
    dels = q("delivery_report.sqlite", f"select * from delivery_report where scope_id in ({ph}) order by delivery_date", sids)
    dids = [d["delivery_id"] for d in dels]
    dh = ",".join("?" * len(dids)) or "''"

    def mark(rows, key="reported_on"):
        for r in rows:
            r["after_cutoff"] = bool(r.get(key)) and r[key] > as_of
        return rows
    out = {
        "request": req,
        "brief_dir": f"dataset/campaign_briefs (campaign {req['campaign_id']})",
        "scopes": scopes,
        "ads": ads,
        "deliveries": mark(dels, "delivery_date"),
        "outcome_reports": mark(q("outcome_reports.sqlite", f"select * from outcome_reports where delivery_id in ({dh}) order by delivery_id, reported_on", dids)),
        "secondary_reports": mark(q("secondary_reports.sqlite", f"select * from secondary_reports where delivery_id in ({dh}) order by delivery_id, reported_on", dids)),
        "ad_limits": mark(q("ad_limits.sqlite", f"select * from ad_limits where scope_id in ({ph}) order by scope_id, ad_id, effective_on", sids)),
        "ab_tests": mark(q("ab_tests.sqlite", f"select * from ab_tests where delivery_id in ({dh})", dids)),
    }
    if video:
        out["video_segment_metrics"] = mark(q("video_segment_metrics.sqlite", f"select * from video_segment_metrics where delivery_id in ({dh})", dids))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], "--no-video" not in sys.argv)
