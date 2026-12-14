"""Ablation: replay the frozen-v2 critic on IDENTICAL stored plans to separate critic variability from agent variability.
Usage: critic_replay.py RUN:CASE:SUBMISSION:REPEATS ..."""
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
from campaign import review, settings
from campaign.data import read_requests
from costguard.guarded import GuardedResponses
import importlib.util
spec = importlib.util.spec_from_file_location("m", "main.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
reqs = {r.case_id: r for p in (Path("../dataset/sample_marketing_requests.csv"), Path("evaluation/heldout/data/marketing_requests.csv")) for r in read_requests(p)}
ledger = m.open_ledger(None); ledger.recover(); ledger.start_run("v2-critic-replay", "benchmark", n_requests=1, note="critic replay ablation")
guard = GuardedResponses(settings.openai_client(), ledger, "v2-critic-replay", max_concurrency=2)
out = []
for spec_ in sys.argv[1:]:
    rid, cid, sub, n = spec_.split(":")
    tr = [json.loads(l) for l in open(f"runs/{rid}/traces/{cid}.jsonl", encoding="utf-8")]
    ver = [e for e in tr if e["event"] == "plan_submitted" and not e["issues"]][int(sub) - 1]
    orig = [e for e in tr if e["event"] == "plan_review" and e["submission"] == int(sub)][0]
    res = []
    for i in range(int(n)):
        kept, dropped, rid_ = review.critic(guard, reqs[cid], ver["row"], ver["plan"], "gpt-6.1-terra", 0.0, f"replay-{rid}-{sub}-{i}")
        res.append([(x["kind"], x["quote"][:70]) for x in kept])
    out.append({"run": rid, "case": cid, "submission": int(sub), "original": [(x["kind"], x["quote"][:70]) for x in orig["critic"]], "replays": res})
    print(rid, cid, "sub", sub, "original:", out[-1]["original"], "| replays:", res)
ledger.finish_run("v2-critic-replay")
Path("runs/v2-critic-replay").mkdir(exist_ok=True)
Path("runs/v2-critic-replay/replay_results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
