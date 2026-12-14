"""Component metrics measured from the 500 scored traces and the ledger snapshot (read-only)."""
import collections
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "code" / "runs" / "audit-scored-v2-20261213"
OUT.mkdir(parents=True, exist_ok=True)
RUN = ROOT / "code" / "runs" / "scored-v2-20261213"
SNAP = ROOT / "code" / "runs" / "_preserved" / "ledger-snapshot-20261213T0440Z.sqlite"
C = collections.Counter
tools, tool_err, rej_reasons = C(), C(), C()
det_kinds, crit_kinds, crit_drop = C(), C(), C()
cats = C()
cases_using = collections.defaultdict(set)
repair_effect = C()
trunc = C()
images = 0
per = {}


def fp(row):
    return sorted((a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]) for a in json.loads(row["allocations_json"]))


for f in sorted((RUN / "traces").glob("*.jsonl")):
    cid = f.stem
    ev = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    subs, reviews, chosen, escalated = [], [], None, False
    for e in ev:
        k = e["event"]
        if k == "tool":
            tools[e["name"]] += 1
            cases_using[e["name"]].add(cid)
            head = (e.get("result") or "")[:200]
            if head.startswith('{"error"'):
                tool_err[(e["name"], head[10:90])] += 1
            images += sum(1 for a in (e.get("attachments") or []) if a.get("type") == "input_image")
        elif k == "model_response":
            if e.get("status") == "incomplete":
                trunc[e["role"]] += 1
        elif k == "plan_submitted":
            subs.append(e)
            for i in e.get("issues") or []:
                rej_reasons[i[:90]] += 1
        elif k == "plan_review":
            reviews.append(e)
            for d in e.get("deterministic", []):
                det_kinds[d["kind"]] += 1
            for d in e.get("critic", []):
                crit_kinds[d["kind"]] += 1
            for d in e.get("critic_dropped", []):
                crit_drop[str(d.get("dropped"))[:60]] += 1
        elif k == "escalation_started":
            escalated = True
        elif k == "case_done":
            chosen = e.get("chosen_submission")
    ok = [s for s in subs if not s.get("issues") and s.get("row")]
    first = reviews[0] if reviews else None
    first_rejected = bool(subs) and bool(subs[0].get("issues"))
    first_clean = bool(first) and not (first.get("deterministic") or first.get("critic") or first.get("sufficiency"))
    entered_repair = any(e["event"] == "model_response" and e["role"] == "repair" for e in ev)
    cats[("first_rejected" if first_rejected else "first_clean" if first_clean else "first_flagged",
          "repair" if entered_repair else "no_repair", "escalated" if escalated else "not_escalated")] += 1
    if entered_repair and len(ok) > 1 and chosen:
        final = ok[chosen - 1]
        a, b = fp(ok[0]["row"]), fp(final["row"])
        repair_effect["allocation_changed_first_to_final" if a != b else "allocation_unchanged"] += 1
        repair_effect["chosen_first" if chosen == 1 else "chosen_later"] += 1
    per[cid] = {"first_clean": first_clean, "repair": entered_repair, "escalated": escalated, "n_ok": len(ok), "chosen": chosen}

print("first-submission outcome x path:", {" / ".join(k): v for k, v in sorted(cats.items())})
print("sum:", sum(cats.values()))
print("tool calls:", dict(tools.most_common()), "| total", sum(tools.values()))
print("cases using each tool:", {k: len(v) for k, v in cases_using.items()})
print("tool results that are errors:", sum(tool_err.values()), dict(tool_err.most_common(8)))
print("rejected submissions:", dict(rej_reasons.most_common(8)))
print("images shown to the solver:", images, "| incomplete responses recorded:", dict(trunc))
print("deterministic findings:", dict(det_kinds.most_common()))
print("critic findings kept:", dict(crit_kinds.most_common()), "| dropped:", dict(crit_drop.most_common(6)))
print("repair effect:", dict(repair_effect))
db = sqlite3.connect(f"file:{SNAP.as_posix()}?mode=ro&immutable=1", uri=True)
tabs = [r[0] for r in db.execute("select name from sqlite_master where type='table'")]
print("ledger tables:", tabs)
for t in tabs:
    cols = [r[1] for r in db.execute(f"pragma table_info({t})")]
    if "role" in cols:
        usd = next((c for c in ("actual_usd", "cost_usd", "settled_usd", "charged_usd") if c in cols), None)
        inp = next((c for c in ("input_tokens",) if c in cols), None)
        run = "run_id" if "run_id" in cols else None
        q = f"select role, count(*)" + (f", round(sum({usd}),3)" if usd else "") + (f", sum(input_tokens), sum(output_tokens)" if inp else "")
        q += f" from {t}" + (f" where {run} like 'scored-v2-20261213%'" if run else "") + " group by role"
        print(t, cols[:14])
        for r in db.execute(q):
            print("  ", r)
((OUT / "per_case.json")).write_text(json.dumps(per), encoding="utf-8")
