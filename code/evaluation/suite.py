"""Evaluation suites. Reference answers live here and in synthetic/tasks.py only.

The solving agent (code/campaign/) never imports this module, never reads sample_output.csv and never
sees a reference; tests/test_isolation.py enforces that by scanning the agent's source.

Suites:
  samples    - the 37 official worked plans (reference = dataset/sample_output.csv); capability.
  synthetic  - 9 targeted tasks with hand-derived references (synthetic/tasks.py); capability.
  regression - tasks that once passed and must keep passing (listed in regression.json, grown as
               capability tasks saturate).
"""
from __future__ import annotations

import csv
import io
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
REPO = CODE.parent
sys.path.insert(0, str(HERE / "synthetic"))


@dataclass
class Task:
    task_id: str
    suite: str
    dataset: Path
    request: dict
    reference: dict | None
    capability: str = ""
    success_criteria: list = field(default_factory=list)
    prohibited: list = field(default_factory=list)
    accept_alternatives: list = field(default_factory=list)


def _csv(path: Path) -> list[dict]:
    return list(csv.DictReader(io.StringIO(Path(path).read_text(encoding="utf-8-sig"), newline="")))


def reference_from_sample(gold: dict) -> dict:
    allocs = json.loads(gold["allocations_json"])
    comps = json.loads(gold["comparisons_json"])
    refs = [e["source_id"] for e in json.loads(gold["evidence_refs_json"])]
    return {
        "allocations": [(a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])) for a in allocs],
        "unallocated": float(gold["unallocated_budget_usd"]),
        "analyzed": [c["comparison_id"] for c in comps if c["status"] == "analyzed"],
        "required_refs": [r for r in refs if r.split("_")[0] in ("outcome-report", "secondary-report", "ad-limit", "ab-test")],
        "gold_row": gold,
    }


def load_samples(dataset: Path | None = None) -> list[Task]:
    ds = Path(dataset or REPO / "dataset")
    reqs = {r["case_id"]: r for r in _csv(ds / "sample_marketing_requests.csv")}
    gold = {r["case_id"]: r for r in _csv(ds / "sample_output.csv")}
    return [Task(cid, "samples", ds, reqs[cid], reference_from_sample(gold[cid]), capability="official worked sample")
            for cid in reqs]


def load_synthetic(data_dir: Path | None = None) -> list[Task]:
    from tasks import TASKS
    d = Path(data_dir or HERE / "synthetic" / "data")
    out = []
    for t in TASKS:
        ref = dict(t["reference"])
        ref["metrics"] = ref.get("metrics", {})
        out.append(Task(t["task_id"], "synthetic", d, t["request"], ref, t["capability"], t["success_criteria"],
                        t["prohibited"], t["accept_alternatives"]))
    return out


def load_regression() -> set[str]:
    p = HERE / "regression.json"
    return set(json.loads(p.read_text(encoding="utf-8"))["tasks"]) if p.is_file() else set()


def load_heldout(data_dir: Path | None = None) -> list[Task]:
    """Held-out adversarial tasks (heldout/tasks.py), written before any held-out run."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("heldout_tasks", HERE / "heldout" / "tasks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    d = Path(data_dir or HERE / "heldout" / "data")
    return [Task(t["task_id"], "heldout", d, t["request"], dict(t["reference"]), t["capability"]) for t in mod.TASKS]
