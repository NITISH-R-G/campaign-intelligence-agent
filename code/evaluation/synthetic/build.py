"""Build the synthetic evaluation dataset from tasks.py.

Usage: python code/evaluation/synthetic/build.py [--dataset dataset] [--out code/evaluation/synthetic/data]

The output folder mirrors the kickoff dataset layout (8 SQLite files with the kickoff DDL copied
verbatim from sqlite_master, a requests CSV, campaign_briefs/ and media/), so the agent runs on it
unchanged. The kickoff dataset is opened read-only; media files are copied, never moved.
The output is generated and excluded from version control and from code.zip.
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tasks import BRIEF, MEDIA_SOURCES, TASKS  # noqa: E402

CODE = HERE.parents[1]
REPO = CODE.parent
TABLES = ("ab_tests", "ad_limits", "ads", "case_scopes", "delivery_report", "outcome_reports", "secondary_reports",
          "video_segment_metrics")
REQUEST_HEADER = ["case_id", "campaign_id", "question", "as_of", "decision_deadline", "budget_usd", "objective", "success_event",
                  "outcome_value_usd", "incentive_cost_usd", "secondary_metric", "secondary_operator", "secondary_limit_pct"]


def build(dataset: Path, out: Path) -> Path:
    if out.exists():
        shutil.rmtree(out)
    (out / "campaign_briefs").mkdir(parents=True)
    for table in TABLES:
        src = sqlite3.connect(f"file:{(dataset / f'{table}.sqlite').as_posix()}?mode=ro&immutable=1", uri=True)
        ddl = src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
        cols = [r[1] for r in src.execute(f"PRAGMA table_info({table})")]
        src.close()
        dst = sqlite3.connect(out / f"{table}.sqlite")
        dst.execute(ddl)
        for task in TASKS:
            for row in task["rows"].get(table, []):
                extra = set(row) - set(cols)
                if extra:
                    raise ValueError(f"{task['task_id']}: unknown columns {extra} for {table}")
                dst.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
        dst.commit()
        dst.close()
    with open(out / "marketing_requests.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REQUEST_HEADER, lineterminator="\n")
        w.writeheader()
        for task in TASKS:
            w.writerow(task["request"])
    (out / "campaign_briefs" / "synthetic-grocer.md").write_text(BRIEF, encoding="utf-8", newline="\n")
    for rel, src_rel in MEDIA_SOURCES.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dataset / src_rel, out / rel)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=REPO / "dataset")
    ap.add_argument("--out", type=Path, default=HERE / "data")
    a = ap.parse_args()
    print(f"built {build(a.dataset.resolve(), a.out.resolve())} with {len(TASKS)} tasks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
