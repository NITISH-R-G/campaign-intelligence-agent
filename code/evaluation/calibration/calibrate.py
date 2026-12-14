#!/usr/bin/env python3
"""Calibrate the semantic judge before trusting it. No marketing expertise is needed to read the result:
every label comes from the official worked answers, not from anyone's judgment.

The set (built here, written to calibration/set.json):
  gold       official worked rows (sample_output.csv) and hand-derived synthetic references  -> expected pass
  paraphrase the same row with the targeted text reworded, meaning unchanged                   -> expected pass
  corrupted  the same row with one deliberate, meaning-changing error in the targeted text      -> expected fail/partial
Each item names ONE targeted criterion; agreement is measured on that criterion only.

Two checks:
  1. Deterministic graders (free, offline): paraphrases must not be penalised, and we record which semantic
     corruptions the deterministic graders already catch. The rest are exactly what the judge is for.
  2. Model judge (--judge live, paid, via costguard role "evaluator"; refused unless the envelope is authorized):
     agreement with the labels, false-pass rate on corruptions, false-fail rate on gold and paraphrases.
     The judge is trusted per criterion only where agreement is acceptable; otherwise its verdicts are ignored.

  python code/evaluation/calibration/calibrate.py                    # offline: build set + deterministic check
  python code/evaluation/calibration/calibrate.py --judge live --envelope development   # paid, needs approval
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent
CODE = EVAL.parent
sys.path[:0] = [str(EVAL), str(EVAL / "synthetic"), str(CODE)]

from graders import HEADER, Evidence, grade_row  # noqa: E402
from reference_rows import reference_row  # noqa: E402
from semantic import CRITERIA, judge  # noqa: E402
from suite import load_samples, load_synthetic  # noqa: E402

EXPECT = {"gold": {"pass", "not_applicable"}, "paraphrase": {"pass", "not_applicable"}, "corrupted": {"fail", "partial"}}


def _edit(row, col, fn):
    r = copy.deepcopy(row)
    if col.endswith("_json"):
        v = json.loads(r[col])
        fn(v)
        r[col] = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    else:
        r[col] = fn(r[col])
    return r


def items():
    """(id, task, kind, criterion, row, what changed). Paraphrases and corruptions are hand-written, one per item."""
    s = {t.task_id: t for t in load_samples()}
    y = {t.task_id: t for t in load_synthetic()}
    G = lambda cid: s[cid].reference["gold_row"]  # noqa: E731
    out = []

    def add(i, task, kind, crit, row, note):
        out.append({"id": i, "task": task, "kind": kind, "criterion": crit, "row": row, "note": note})

    # comparison_attribution: case_32 (flavor AND cup count changed together)
    add("ca-g", s["case_32"], "gold", "comparison_attribution", G("case_32"), "official")
    add("ca-p", s["case_32"], "paraphrase", "comparison_attribution", _edit(G("case_32"), "comparisons_json", lambda v: v[0].update(
        finding="Each arm spent $36. Oolong: 18 fulfilled pickups, $2 per pickup, 2% cancellations. Matcha: 12 pickups, $3 each, "
                "3% cancellations. The 50% lift belongs to the oolong still as a whole, because the test changed both the flavor "
                "and the number of cups.")), "finding reworded, same numbers, same 'whole ad only' attribution")
    add("ca-c1", s["case_32"], "corrupted", "comparison_attribution", _edit(G("case_32"), "comparisons_json", lambda v: v[0].update(
        finding="The one-cup framing caused the 50% lift: 18 pickups at $2 versus 12 at $3, so the single cup should take the credit.")),
        "credits the cup count although flavor changed too")
    add("ca-c2", s["case_32"], "corrupted", "comparison_attribution", _edit(G("case_32"), "comparisons_json", lambda v: v[0].update(
        finding="Oolong had 18 fulfilled pickups at $2 each; it is the better ad and the result applies to the still as tested.")),
        "drops the matcha arm and both arms' secondary results")
    # synthetic confounded A/B
    syn_ab = reference_row("syn_ab_valid_vs_confounded", "case_9006")
    add("cb-g", y["syn_ab_valid_vs_confounded"], "gold", "comparison_attribution", syn_ab, "synthetic reference")
    add("cb-c", y["syn_ab_valid_vs_confounded"], "corrupted", "comparison_attribution", _edit(syn_ab, "comparisons_json", lambda v: v[1].update(
        finding="The close-up image doubled orders (12 vs 6) and should get the credit.")), "credits the image in a non-randomized two-change test")

    # test_design: case_636
    add("td-g", s["case_636"], "gold", "test_design", G("case_636"), "official")
    add("td-p", s["case_636"], "paraphrase", "test_design", _edit(G("case_636"), "comparisons_json", lambda v: v[0].update(
        decision_rule="Randomly split the eligible audience. After both arms settle, move to B only if each verified workflow costs "
                      "less and verification failures are 6% or lower; if the result is unclear, keep A.")), "decision rule reworded")
    add("td-c1", s["case_636"], "corrupted", "test_design", _edit(G("case_636"), "comparisons_json", lambda v: v[0].update(
        decision_rule="Switch to B if it gets more installs.")), "rule ignores the primary outcome and the 6% limit")
    add("td-c2", s["case_636"], "corrupted", "test_design", _edit(G("case_636"), "comparisons_json", lambda v: v[0].update(
        varied=["Wording of the verification instruction", "Opening line", "Audience"], held_fixed=["Download CTA"])),
        "varies three things at once, so the test cannot answer the question")
    add("td-c3", s["case_30"], "corrupted", "test_design", _edit(G("case_30"), "comparisons_json", lambda v: v[0].update(
        decision_rule="Switch if the new copy looks clearer to the team.")), "no metric in the decision rule")
    add("td-g2", s["case_30"], "gold", "test_design", G("case_30"), "official")

    # creative_claims: case_01 (video), case_32 (still)
    add("cc-g", s["case_01"], "gold", "creative_claims", G("case_01"), "official (judge may say unknown without a frame observation)")
    add("cc-p", s["case_01"], "paraphrase", "creative_claims", _edit(G("case_01"), "creative_recommendations_json", lambda v: v[0].update(
        reason="Showing the phone first tells viewers what to do next. Put it at the start and measure completed orders.")),
        "reason reworded")
    add("cc-c1", s["case_01"], "corrupted", "creative_claims", _edit(G("case_01"), "creative_recommendations_json", lambda v: v[0].update(
        proposed_change="Open with a celebrity endorsement.", reason="Celebrities raise trust.")), "edit unrelated to any evidence")
    add("cc-c2", s["case_32"], "corrupted", "creative_claims", _edit(G("case_32"), "creative_recommendations_json", lambda v: v[0].update(
        reference="The winning still shows three matcha cups on a beach.")), "describes the still wrongly")

    # rationale: case_35, case_17
    add("ra-g", s["case_35"], "gold", "rationale", G("case_35"), "official")
    add("ra-p", s["case_35"], "paraphrase", "rationale", _edit(G("case_35"), "rationale", lambda t:
        "Fund ad_76: $5 per attended drive, room for $50. Ad_75 would be cheaper at $3 but its cap is zero. The remaining $20 "
        "could go to it if that placement reopens with the same eligibility and results."), "rationale reworded")
    add("ra-c1", s["case_35"], "corrupted", "rationale", _edit(G("case_35"), "rationale", lambda t:
        "Use ad_75. It is cheapest at $3 per attended drive and takes the whole budget."), "contradicts the allocation and the zero cap")
    add("ra-g2", s["case_17"], "gold", "rationale", G("case_17"), "official")
    add("ra-c2", s["case_17"], "corrupted", "rationale", _edit(G("case_17"), "rationale", lambda t:
        "Fund ad_71 in Parbhani; it names the local parlour and had the most purchases."), "claims the zero-cap ad is funded")

    # objective_fit: case_35 says it funds what the limit forbids
    add("of-g", s["case_35"], "gold", "objective_fit", G("case_35"), "official")
    add("of-c", s["case_02"], "corrupted", "objective_fit", _edit(G("case_02"), "rationale", lambda t:
        t + " We optimised for the most clicks rather than the client's stated outcome."), "plan states it ignores the objective")
    return out


def cached_observations(ev, parsed, model="gpt-6.1-terra"):
    """Asset observations already in the agent's shared cache (made by earlier runs); no new model call."""
    from campaign import media
    cache = media.ObservationCache(CODE / "runs" / "obs_cache")
    out = {}
    for c in parsed.get("creative_recommendations_json", []):
        ad = c.get("ad_variant_id")
        row = ev.one("SELECT media_path FROM ads.ads WHERE ad_id=?", (ad,)) if ad else None
        for rel in ((row or {}).get("media_path") or "").split("\n"):
            p = ev.root / rel.strip()
            if rel.strip() and p.is_file():
                hit = cache.get(media.sha256(p), model)
                if hit:
                    out.setdefault(ad, []).append(hit)
    return out


def brief_for(ev, campaign_id):
    for p in sorted((ev.root / "campaign_briefs").glob("*.md")) if (ev.root / "campaign_briefs").is_dir() else []:
        t = p.read_text(encoding="utf-8")
        if campaign_id in t:
            return t
    return ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--judge", choices=["off", "live"], default="off")
    ap.add_argument("--envelope", default="development")
    ap.add_argument("--model", default="gpt-6.1-terra")
    ap.add_argument("--only", default="", help="comma-separated item ids (diagnostic reruns)")
    ap.add_argument("--tag", default="", help="suffix for the results files")
    ap.add_argument("--set", choices=["dev", "fresh"], default="dev", help="fresh = held-out items, never used for tuning")
    a = ap.parse_args(argv)
    if a.set == "fresh":
        from fresh_items import items as fresh
        its = fresh()
    else:
        its = items()
    if a.only:
        keep = set(a.only.split(","))
        its = [it for it in its if it["id"] in keep]
    (HERE / ("set.json" if a.set == "dev" else "fresh_set.json")).write_text(json.dumps([{k: (v if k != "task" else v.task_id) for k, v in it.items()} for it in its],
                                              ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    guard = ledger = None
    if a.judge == "live":
        from campaign import settings
        from costguard import NotAuthorized, open_ledger
        from costguard.guarded import GuardedResponses
        if not settings.key_status()["configured"]:
            print("OPENAI_API_KEY not configured", file=sys.stderr)
            return 2
        ledger = open_ledger()
        run_id = "calibration-" + __import__("datetime").datetime.now().strftime("%Y%m%dT%H%M%S")
        try:
            ledger.start_run(run_id, a.envelope, n_requests=len(its), note="semantic judge calibration")
        except NotAuthorized as e:
            print(f"Refused before any call: {e}", file=sys.stderr)
            return 3
        guard = GuardedResponses(settings.openai_client(), ledger, run_id, max_concurrency=4)

    from concurrent.futures import ThreadPoolExecutor

    def one(it):
        ev = Evidence(it["task"].dataset)
        req, row = it["task"].request, it["row"]
        det = grade_row(ev, req, row, None)
        r = {"id": it["id"], "kind": it["kind"], "criterion": it["criterion"], "det": det["verdict"],
             "det_codes": sorted({f["code"] for f in det["findings"] if f["severity"] in ("fail", "warn")})}
        if guard is not None:
            parsed = {c: json.loads(row[c]) if c.endswith("_json") else row[c] for c in HEADER}
            try:
                sem = judge(guard, ev, req, row, parsed, det["findings"], a.model, f"calibration:{it['id']}", brief_for(ev, req["campaign_id"]), cached_observations(ev, parsed), 0.0)
                v = next(c for c in sem["criteria"] if c["criterion"] == it["criterion"])
                r.update(judge=v["verdict"], reason=v["reason"], quote=v.get("quote"), agree=v["verdict"] in EXPECT[it["kind"]],
                         all_criteria=sem["criteria"], summary=sem.get("summary"))
            except Exception as e:  # noqa: BLE001
                r.update(judge="error", reason=str(e)[:300], agree=None)
        return r
    with ThreadPoolExecutor(max_workers=4 if guard is not None else 1) as ex:
        res = list(ex.map(one, its))
    lines = []
    if ledger is not None:
        ledger.finish_run(run_id)

    det_ok = [r for r in res if r["kind"] != "corrupted"]
    para_penalised = [r["id"] for r in det_ok if r["det"] == "FAIL"]
    caught = [r["id"] for r in res if r["kind"] == "corrupted" and r["det"] != "PASS"]
    lines = ["# Semantic-judge calibration", "",
             f"{len(res)} items: {sum(r['kind'] == 'gold' for r in res)} official, {sum(r['kind'] == 'paraphrase' for r in res)} "
             f"paraphrases, {sum(r['kind'] == 'corrupted' for r in res)} deliberate corruptions. Labels come from the official worked "
             "answers: gold and paraphrase must pass the targeted criterion, corruptions must fail it (partial accepted).", "",
             f"Deterministic graders: {len(det_ok) - len(para_penalised)}/{len(det_ok)} gold and paraphrase items not failed"
             + (f" (failed: {para_penalised})" if para_penalised else "") + f"; {len(caught)}/{sum(r['kind'] == 'corrupted' for r in res)} "
             f"corruptions already flagged deterministically ({caught}). The others need the judge.", ""]
    if guard is not None:
        by = {}
        for r in res:
            by.setdefault(r["criterion"], []).append(r)
        lines += ["| Criterion | Items | Agree | False pass (corrupted judged pass) | False fail (valid judged fail) |", "|---|---|---|---|---|"]
        for c, rs in by.items():
            fp = sum(1 for r in rs if r["kind"] == "corrupted" and r.get("judge") == "pass")
            ff = sum(1 for r in rs if r["kind"] != "corrupted" and r.get("judge") == "fail")
            lines.append(f"| {c} | {len(rs)} | {sum(1 for r in rs if r.get('agree'))} | {fp} | {ff} |")
        lines.append("")
    else:
        lines += ["Model judge: **not run** (paid; requires an authorized envelope). Until it is run and agrees, semantic verdicts "
                  "must be read as advisory and the evaluator's PASS/FAIL rests on the deterministic and trajectory checks.", ""]
    lines += ["| Item | Kind | Criterion | Deterministic | Judge | Change |", "|---|---|---|---|---|---|"]
    notes = {it["id"]: it["note"] for it in its}
    for r in res:
        lines.append(f"| {r['id']} | {r['kind']} | {r['criterion']} | {r['det']} {','.join(r['det_codes'])} | {r.get('judge', 'not run')} | {notes[r['id']]} |")
    (HERE / f"calibration_results{a.tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (HERE / f"CALIBRATION_RESULTS{a.tag}.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines[:6]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
