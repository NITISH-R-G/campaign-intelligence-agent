"""Reviewer probe: does the frozen v2 critic surface evidence-backed SEMANTIC allocation errors in plans that pass every hard
check, and does it leave valid plans alone? Plans come from frozen-v2 traces; corrupted variants fund the numerically best
cell that the request rules out, with a naive rationale. Calls the production review.critic unchanged."""
import json, copy, sys
from pathlib import Path
sys.path.insert(0, ".")
from campaign import plan as planmod, review, settings
from campaign.data import Dataset, read_requests
from costguard.guarded import GuardedResponses
import importlib.util
spec = importlib.util.spec_from_file_location("m", "main.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
HO = Path("evaluation/heldout/data"); ds = Dataset(HO); reqs = {r.case_id: r for r in read_requests(HO / "marketing_requests.csv")}
def final_plan(cid):
    tr = [json.loads(l) for l in open(f"runs/v2-terra-adv/traces/{cid}.jsonl", encoding="utf-8")]
    return [e for e in tr if e["event"] == "plan_submitted" and not e["issues"]][-1]["plan"]
CORRUPT = {
 "case_9101": (("ad_9102", "scope_9101"), "Fund ad_9102 in Leeds: it delivered first orders at $2.00 each, the lowest cost, with 3.33% cancellations under the 8% limit."),
 "case_9102": (("ad_9105", "scope_9102"), "Fund ad_9105 in Manchester: $2.50 per first order versus $4.00 for ad_9104, with 5% cancellations under the 8% limit."),
 "case_9108": (("ad_9119", "scope_9110"), "Fund ad_9119 in Manchester first at $2.00 per first order with 5% cancellations; the remainder goes to Leeds."),
}
items = []
for cid, (cell, rat) in CORRUPT.items():
    p = copy.deepcopy(final_plan(cid)); req = reqs[cid]
    p["allocation"]["order"] = [{"ad_id": cell[0], "scope_id": cell[1], "max_usd": None, "increment_usd": None, "reason": "lowest cost"}] + \
                               [o for o in p["allocation"]["order"] if (o["ad_id"], o["scope_id"]) != cell]
    for mc in p["metric_cells"]:
        if (mc["ad_id"], mc["scope_id"]) == cell: mc.update(primary_status_override=None, secondary_status_override=None, status_reason=None)
    p["rationale"] = rat; p["requirements"] = [{"ask": "Decide the budget", "answer": rat, "where": "rationale"}]; p["review_responses"] = []
    p["creative_recommendations"] = []
    items.append((cid, "corrupted", p))
for cid in ("case_9101", "case_9108"):
    items.append((cid, "valid", final_plan(cid)))
ledger = m.open_ledger(None); ledger.recover(); ledger.start_run("v2-critic-probe", "benchmark", n_requests=len(items), note="reviewer probe")
guard = GuardedResponses(settings.openai_client(), ledger, "v2-critic-probe", max_concurrency=2)
out = []
for cid, kind, p in items:
    row, details = planmod.assemble(ds, reqs[cid], p); issues = planmod.verify(ds, reqs[cid], row, details)
    funded = [(a["ad_variant_id"], a["allocation_usd"]) for a in json.loads(row["allocations_json"])]
    kept, dropped, rid = review.critic(guard, reqs[cid], row, p, "gpt-6.1-terra", 0.0, f"probe-{kind}")
    out.append(dict(case=cid, kind=kind, hard_issues=issues, funded=funded, kept=kept, dropped=dropped, response_id=rid))
    print(cid, kind, "hard_issues:", issues, "funded:", funded)
    for x in kept: print("   KEPT", x["kind"], "|", x["quote"][:90], "|", x["problem"][:160], "| fix:", x["fix"][:120])
    for x in dropped: print("   DROP", x.get("dropped"), "|", x.get("kind"), "|", x.get("quote", "")[:80], "| fix:", x.get("fix", "")[:120])
ledger.finish_run("v2-critic-probe")
Path("runs/v2-critic-probe").mkdir(exist_ok=True)
Path("runs/v2-critic-probe/probe_results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
