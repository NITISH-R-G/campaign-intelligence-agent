"""Independent allocation screen over all 500 scored rows. Uses only the evaluator's own record access (graders.Evidence),
never the solver's compute/allocate code. A flag is NOT a verdict: it marks a row whose funding differs from the plain
'best confirmed cells that meet the limit, up to their caps' rule and therefore needs the request text to justify it."""
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "code" / "runs" / "audit-scored-v2-20261213"
OUT.mkdir(parents=True, exist_ok=True)
CODE = ROOT / "code"
sys.path[:0] = [str(CODE / "evaluation"), str(CODE)]
sys.dont_write_bytecode = True
from campaign.data import read_requests  # noqa: E402
from graders import Evidence, binding_limit  # noqa: E402

csv.field_size_limit(10 ** 8)
reqs = {r.case_id: r.as_dict() for r in read_requests(ROOT / "dataset" / "marketing_requests.csv")}
final = {r["case_id"]: r for r in csv.DictReader(open(ROOT / "output.csv", encoding="utf-8", newline=""))}
ev = Evidence(ROOT / "dataset")
INF = float("inf")


def screen(cid):
    req, row = reqs[cid], final[cid]
    budget = float(req["budget_usd"])
    scopes = ev.q("SELECT * FROM case_scopes.case_scopes WHERE case_id=? AND eligible=1", (cid,))
    ads = ev.q("SELECT ad_id FROM ads.ads WHERE campaign_id=? AND ad_source='campaign'", (req["campaign_id"],))
    metrics = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in json.loads(row["decision_metrics_json"])}
    funded = collections.defaultdict(float)
    for a in json.loads(row["allocations_json"]):
        funded[(a["ad_variant_id"], a["scope"]["scope_id"])] += float(a["allocation_usd"])
    unalloc = float(row["unallocated_budget_usd"])
    cells = {}
    for s in scopes:
        for a in ads:
            key = (a["ad_id"], s["scope_id"])
            c = ev.cell(req, *key)
            if not c["deliveries"]:
                continue
            lim = binding_limit(ev, req, *key)
            cap = lim["max_spend_usd"] if lim and lim["max_spend_usd"] is not None else INF
            p = c["p_value"] if c["p_status"] == "confirmed" else None
            if c["p_status"] == "unknown":
                p = ((metrics.get(key) or {}).get("primary") or {}).get("value")
            good = c["s_status"] == "confirmed" and c["meets"] is True and p is not None
            if req["objective"] == "net_value" and good and c["p_status"] != "unknown" and p <= 0:
                good = False
            cells[key] = {"good": good, "p": p, "p_status": c["p_status"], "s": c["s_value"], "s_status": c["s_status"],
                          "meets": c["meets"], "outcomes": c["outcomes"], "spend": c["spend"], "cap": cap,
                          "scope_cap": s["max_spend_usd"] if s["max_spend_usd"] is not None else INF}
    scope_used = collections.defaultdict(float)
    for (ad, sc), amt in funded.items():
        scope_used[sc] += amt

    def room(key):
        v = cells[key]
        return min(v["cap"] - funded.get(key, 0), v["scope_cap"] - scope_used[key[1]], budget)

    def better(a, b):
        x, y = cells[a], cells[b]
        if req["objective"] == "cost_per_outcome":
            return x["p"] < y["p"] - 0.005
        if req["objective"] == "net_value":
            return x["p"] > y["p"] + 0.005
        return x["outcomes"] > y["outcomes"] and (x["outcomes"] / x["spend"]) > (y["outcomes"] / y["spend"]) + 1e-9

    good = [k for k, v in cells.items() if v["good"]]
    flags = []
    bad_funded = [k for k, amt in funded.items() if amt > 0 and not (k in cells and cells[k]["good"])]
    if bad_funded:
        flags.append(("funded_not_qualifying", bad_funded))
    if unalloc > 0.01:
        rooms = [k for k in good if room(k) > 0.01]
        if rooms:
            flags.append(("money_left_while_qualifying_cell_has_room", rooms))
    for f, amt in funded.items():
        if amt <= 0 or f not in cells or not cells[f]["good"]:
            continue
        ups = [k for k in good if k != f and better(k, f) and min(cells[k]["cap"] - funded.get(k, 0),
               cells[k]["scope_cap"] - scope_used[k[1]] + (amt if k[1] == f[1] else 0)) > 0.01]
        if ups:
            flags.append(("better_cell_has_room", [f] + ups))
    return {"flags": flags, "unallocated": unalloc, "funded": {f"{a}/{s}": v for (a, s), v in funded.items()},
            "cells": {f"{a}/{s}": v for (a, s), v in cells.items()}, "n_good": len(good)}


out = {cid: screen(cid) for cid in reqs}
(OUT / "screen.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
flagged = {c: v for c, v in out.items() if v["flags"]}
print("cases:", len(out), "flagged:", len(flagged))
print(collections.Counter(f[0] for v in flagged.values() for f in v["flags"]))
nothing = [c for c, v in out.items() if not v["funded"]]
print("rows with no spend:", len(nothing), "| of those flagged:", len([c for c in nothing if c in flagged]))
print("flagged ids:", sorted(flagged, key=lambda x: int(x.split("_")[1])))
