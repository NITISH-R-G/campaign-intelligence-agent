"""Per-case agent loop on the OpenAI Responses API (function tools, store=False, every call via costguard).

Flow for one case:
  1. Developer instructions (stable, cache-friendly prefix) + the case packet.
  2. Up to `max_agent_turns` model turns. Tool calls run locally (tools.Toolbox); results go back as
     function_call_output items. The last allowed turn forces `submit_plan`.
  3. submit_plan -> plan.assemble (code computes amounts, metrics, feasibility) -> plan.verify (hard constraints).
  4. A verified plan is reviewed: plan.sufficiency (once), review.deterministic (requirement checklist, requested figures
     present in the output, creative grounding, unsupported figures) and review.critic (one filtered model review).
  5. Hard problems or actionable deficiencies go back for up to `max_repair_rounds` targeted repair rounds on the same
     model (role "repair"; each round may call tools, e.g. inspect a creative, before resubmitting). If deficiencies or
     problems remain, ONE escalation round runs on the stronger model (role "escalation").
  6. The final row is the verified plan with the fewest remaining deficiencies (later plan on ties). Reviewers never change
     a plan themselves and cannot override verified constraints; if no plan verifies, the agent's own last plan is
     sanitized (violating allocations and bad references removed, then re-verified), else a no-spend fallback row.
Every step is appended to the case trace.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from costguard import BudgetError


class AccountError(RuntimeError):
    """The provider refused the account itself (no credit, bad key, no access to the model). Every later call
    would fail the same way, so the run must stop instead of writing no-spend fallback rows for every case."""


def is_account_error(e: BaseException) -> bool:
    name = type(e).__name__
    if name in ("AuthenticationError", "PermissionDeniedError", "NotFoundError"):
        return True
    text = str(e).lower()
    return name == "RateLimitError" and any(k in text for k in ("insufficient_quota", "no credits", "exceeded your current quota", "billing"))

from . import plan as planmod
from . import review as reviewmod
from .data import Dataset, Request
from .tools import TOOLS, Toolbox, case_packet

PROMPT = (Path(__file__).parent / "prompts" / "agent.md").read_text(encoding="utf-8")
SUBMIT_NAME = "submit_plan"


@dataclass
class AgentConfig:
    model: str = "gpt-6.1-terra"
    escalation_model: str | None = "gpt-6.2-sol"
    max_agent_turns: int = 6
    turn_tokens: int = 4000     # a voluntary submit_plan is as long as a forced one (v2 truncated 75 turns at 2000)
    final_tokens: int = 4000
    retry_tokens: int = 8000    # one retry of a turn cut off by max_output_tokens
    reasoning_effort: str = "medium"
    max_repair_rounds: int = 2
    round_turns: int = 3        # model turns per repair/escalation round (tool calls allowed; the last one must submit)
    critic: bool = True


def _sha(obj) -> str:
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def versions(cfg: "AgentConfig") -> dict:
    """What produced this trace: hashes of the decision code, prompts and tool schemas, and the loop settings."""
    here = Path(__file__).parent
    return {"code_sha256": {n: hashlib.sha256((here / n).read_bytes()).hexdigest() for n in
                            ("agent.py", "plan.py", "review.py", "compute.py", "tools.py", "media.py", "audio.py", "booking.py",
                             "creative_evidence.py", "language.py", "data.py", "prompts/agent.md")},
            "critic_prompt_sha256": _sha(reviewmod.CRITIC_PROMPT), "tools_sha256": _sha(TOOLS + [planmod.SUBMIT]),
            "config": asdict(cfg)}


def _dump(item) -> dict:
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        return item.model_dump(exclude_none=True)
    return json.loads(json.dumps(item, default=lambda o: o.__dict__))


class Trace:
    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self.events: list[dict] = []

    def add(self, event: str, **kw):
        e = {"seq": len(self.events), "t": round(time.time(), 3), "event": event, **kw}
        self.events.append(e)
        if self.path:
            with open(self.path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")


def observable(item):
    """One input item as the trace keeps it: exactly what was sent, except that image pixels become their hash (the text
    part before each image names the file and frame time) and the provider's opaque encrypted reasoning becomes its hash."""
    if not isinstance(item, dict):
        return item
    out = dict(item)
    if out.get("encrypted_content"):
        out["encrypted_content"] = {"sha256": _sha(out["encrypted_content"]), "chars": len(out["encrypted_content"])}
    if isinstance(out.get("output"), list):
        out["output"] = _strip_images(out["output"])
    return out


def _strip_images(parts):
    if isinstance(parts, str):
        return parts
    # keep provenance without the pixels: the preceding input_text part names the file and frame time; the hash
    # identifies the exact JPEG bytes the model saw (recompute with media.image_jpeg / video_frame_jpeg to verify)
    return [p if p.get("type") != "input_image" else
            {"type": "input_image", "bytes_b64_chars": len(p.get("image_url", "")),
             "sha256_of_data_url": hashlib.sha256(p.get("image_url", "").encode()).hexdigest()} for p in parts]


def run_case(guard, ds: Dataset, req: Request, cfg: AgentConfig, trace: Trace, toolbox: Toolbox,
             keep_back: Callable[[], float] = lambda: 0.0) -> dict:
    packet = case_packet(ds, req)
    items: list = [{"role": "developer", "content": PROMPT},
                   {"role": "user", "content": json.dumps(packet, ensure_ascii=False, default=str)}]
    toolbox._record_ids(packet)  # the packet is retrieved evidence the model sees from turn one
    trace.add("case_start", case_id=req.case_id, packet=packet, model=cfg.model, versions=versions(cfg),
              tools=TOOLS + [planmod.SUBMIT], critic_instructions=reviewmod.CRITIC_PROMPT)
    support = reviewmod.Support()
    support.add_text(items[1]["content"])
    inspected: dict[str, int] = {}
    tools = TOOLS + [planmod.SUBMIT]
    agent_turns, phase, rounds, round_turn = 0, "agent", 0, 0
    last, reviewed, best, n_verified = None, False, None, 0
    cands: list[dict] = []
    rejected_since = 0
    logged = 0  # input items already written to the trace

    def flush():
        nonlocal logged
        for i in range(logged, len(items)):
            trace.add("input_item", index=i, item=observable(items[i]))
        logged = len(items)

    def done(reason_if_none: str):
        flush()
        if best is not None:
            row, details, args, defs, role, k = best
            trace.add("case_done", outcome="verified", role=role, remaining_deficiencies=len(defs), chosen_submission=k)
            return {"row": row, "status": "verified", "role": role, "retrieved": sorted(toolbox.retrieved)}
        return _finish(ds, req, trace, last, reason_if_none)

    while True:
        if phase == "agent":
            role, model = "agent", cfg.model
            force = agent_turns >= cfg.max_agent_turns - 1
            agent_turns += 1
            step = f"turn{agent_turns}"
        else:
            role = phase
            model = cfg.escalation_model if phase == "escalation" else cfg.model
            round_turn += 1
            force = round_turn >= cfg.round_turns
            step = f"{phase}{rounds}.{round_turn}"
        max_out = cfg.final_tokens if force else cfg.turn_tokens
        # every input item is written to the trace once; the input of a call is the items up to input_items, in order, and
        # input_sha256 is the hash of that list, so a reconstruction can be proven
        flush()
        sent = {"input_items": len(items), "input_sha256": _sha([observable(x) for x in items]),
                "request": {"max_output_tokens": max_out, "reasoning_effort": cfg.reasoning_effort, "parallel_tool_calls": True,
                            "tool_choice": SUBMIT_NAME if force else "auto"}}
        for attempt in (0, 1):
            try:
                resp = guard.create(case_id=req.case_id, role=role, step=step if not attempt else step + "+retry", model=model,
                                    input=items, tools=tools, max_output_tokens=max_out, keep_back_usd=keep_back(),
                                    tool_choice={"type": "function", "name": SUBMIT_NAME} if force else "auto",
                                    parallel_tool_calls=True, reasoning={"effort": cfg.reasoning_effort},
                                    include=["reasoning.encrypted_content"])
            except BudgetError as e:
                trace.add("budget_refused", role=role, error=str(e))
                return done(f"budget guard refused a {role} call: {e}")
            except Exception as e:  # noqa: BLE001 - API failure: record and stop this case
                trace.add("model_error", role=role, error=f"{type(e).__name__}: {e}")
                if is_account_error(e):
                    raise AccountError(f"{type(e).__name__}: {e}") from e
                return done(f"model call failed ({type(e).__name__})")
            out = [_dump(i) for i in (getattr(resp, "output", None) or [])]
            if attempt or getattr(resp, "status", None) != "incomplete" or not _truncated_call(out):
                break
            # cut off by max_output_tokens mid-call: the partial call would only come back as "bad JSON". Record it and
            # re-ask the same turn with more room instead of spending a turn (or a whole repair round) on it.
            trace.add("truncated_response", role=role, model=model, response_id=getattr(resp, "id", None), max_output_tokens=max_out,
                      **sent,
                      usage=_dump(getattr(resp, "usage", None)) if getattr(resp, "usage", None) is not None else None,
                      output=[{k: v for k, v in o.items() if k != "encrypted_content"} for o in out])
            max_out = max(cfg.retry_tokens, max_out)
            sent["request"] = {**sent["request"], "max_output_tokens": max_out}  # the retry's cap, as sent
        usage = getattr(resp, "usage", None)
        trace.add("model_response", role=role, model=model, response_id=getattr(resp, "id", None), status=getattr(resp, "status", None),
                  usage=_dump(usage) if usage is not None else None, **sent,
                  output=[{k: v for k, v in o.items() if k != "encrypted_content"} for o in out])
        items += out
        calls = [o for o in out if o.get("type") == "function_call"]
        if not calls:
            items.append({"role": "user", "content": "Call submit_plan with your plan now."})
            trace.add("feedback", role=role, kind="nudge", content=items[-1]["content"])
            if phase == "agent" and agent_turns < cfg.max_agent_turns:
                continue
            if phase != "agent" and round_turn < cfg.round_turns:
                continue
            return done("the model did not submit a plan")
        feedback = None  # list of strings when this turn's submission needs another round
        for call_index, c in enumerate(calls):
            try:
                args = json.loads(c.get("arguments") or "{}")
            except json.JSONDecodeError as e:
                err = json.dumps({"error": f"bad JSON: {e}"})
                items.append({"type": "function_call_output", "call_id": c["call_id"], "output": err})
                trace.add("tool", role=role, call_id=c.get("call_id"), name=c.get("name"),
                          args={"_unparsed": c.get("arguments") or ""}, result=err)
                continue
            if c["name"] != SUBMIT_NAME:
                text, images = toolbox.dispatch(c["name"], args)
                support.add_text(text)
                if c["name"] == "inspect_creative" and '"error"' not in text[:12]:
                    a = args.get("ad_id")
                    inspected[a] = inspected.get(a, 0) + len([i for i in images if i.get("type") == "input_image"])
                output = text if not images else [{"type": "input_text", "text": text}] + images
                trace.add("tool", role=role, call_id=c.get("call_id"), name=c["name"], args=args, result=text,
                          attachments=_strip_images(images) if images else None)
                items.append({"type": "function_call_output", "call_id": c["call_id"], "output": output})
                continue
            try:
                row, details = planmod.assemble(ds, req, args)
                toolbox._record_ids(details)  # records submit_plan's own computation read (limits in force, reports)
                issues = planmod.verify(ds, req, row, details)
            except Exception as e:  # noqa: BLE001
                row, details, issues = None, None, [f"plan could not be assembled: {type(e).__name__}: {e}"]
            trace.add("plan_submitted", role=role, call_id=c.get("call_id"), plan=args, issues=issues, row=row, details=details)
            if row is not None:
                last = (row, details, issues, args)
            if issues:
                rejected_since += 1
                feedback = issues
                items.append({"type": "function_call_output", "call_id": c["call_id"],
                              "output": json.dumps({"status": "rejected", "problems": issues}, ensure_ascii=False)})
                trace.add("feedback", role=role, kind="rejected", content=items[-1]["output"])
                continue
            # verified: review it
            n_verified += 1
            sup = reviewmod.Support()
            sup.nums = support.nums + reviewmod.numbers(json.dumps(row, ensure_ascii=False) + " " + req.question)
            try:
                defs = reviewmod.deterministic(ds, req, args, row, inspected, sup)
            except Exception as e:  # noqa: BLE001 - a review failure must not lose a verified plan
                defs = []
                trace.add("review_error", layer="deterministic", error=f"{type(e).__name__}: {e}")
            crit, dropped, crit_id = [], [], None
            critic_record: dict = {}
            if cfg.critic:
                try:
                    crit, dropped, crit_id = reviewmod.critic(guard, req, row, args, cfg.model, keep_back(), f"critic{n_verified}",
                                                              support=support, record=critic_record)
                except BudgetError as e:
                    trace.add("review_error", layer="critic", error=f"BudgetError: {e}")
                except Exception as e:  # noqa: BLE001
                    trace.add("review_error", layer="critic", error=f"{type(e).__name__}: {e}")
                    if is_account_error(e):
                        raise AccountError(f"{type(e).__name__}: {e}") from e
            notes = []
            if not reviewed:
                reviewed = True
                try:
                    notes = planmod.sufficiency(ds, req, args, row, details)
                except Exception as e:  # noqa: BLE001
                    trace.add("sufficiency_error", error=f"{type(e).__name__}: {e}")
            all_defs = defs + crit
            if critic_record:
                trace.add("critic_call", submission=n_verified, **critic_record)
            seen = sum(len(t) for t in support.texts)
            trace.add("plan_review", role=role, submission=n_verified, sufficiency=notes, deterministic=defs, critic=crit,
                      critic_dropped=dropped, critic_response_id=crit_id, critic_evidence_chars=min(seen, reviewmod.EVIDENCE_CAP),
                      critic_evidence_truncated=seen > reviewmod.EVIDENCE_CAP)
            cands.append({"n": n_verified, "role": role, "row": row, "details": details, "args": args, "defs": all_defs,
                          "notes": notes, "rejected_before": rejected_since})
            rejected_since = 0
            sel = select_candidate(cands)
            trace.add("candidate_selection", after_submission=n_verified, chosen=sel["chosen"], candidates=sel["table"])
            ch = next(x for x in cands if x["n"] == sel["chosen"])
            best = (ch["row"], ch["details"], ch["args"], ch["defs"], ch["role"], ch["n"])
            backed = [d for d in all_defs if d.get("backed", True)]
            if not notes and not backed:
                if all_defs:
                    trace.add("advisory_only", submission=n_verified, findings=len(all_defs),
                              note="only uncertainty findings: no repair round (wording-only doubts must not degrade a verified plan)")
                feedback = None
                items.append({"type": "function_call_output", "call_id": c["call_id"], "output": json.dumps({"status": "accepted"})})
                for skipped in calls[call_index + 1:]:
                    trace.add("tool_skipped", role=role, call_id=skipped.get("call_id"), name=skipped.get("name"),
                              arguments=skipped.get("arguments"), reason="a verified plan was accepted earlier in the same response")
                return done("")
            feedback = notes + reviewmod.feedback(all_defs)
            items.append({"type": "function_call_output", "call_id": c["call_id"], "output": json.dumps(
                {"status": "review", "sufficiency_questions": notes, "findings": reviewmod.feedback(all_defs),
                 "instruction": "The plan passed the hard checks. For each item: fix it (call tools first if you need evidence, e.g. "
                                "inspect_creative) or, if it is wrong, keep the plan and dismiss it in review_responses with the "
                                "evidence-based reason. Never break a limit, cap, eligibility rule or cutoff to satisfy a reviewer. "
                                "A reviewer's doubt is not evidence: remove money or downgrade a settled metric only when a record "
                                "or tool result you cite shows the decision is wrong; otherwise keep the decision and add a caveat. "
                                "Keep every figure the request asks for. Then call submit_plan again with the complete plan."}, ensure_ascii=False)})
            trace.add("feedback", role=role, kind="review", content=items[-1]["output"])
        if feedback is None:
            if phase != "agent" and round_turn >= cfg.round_turns:
                return done(f"{phase} round ended without a resubmission")
            continue
        # this turn's submission needs another round
        # only_notes: the chosen plan has no evidence-backed deficiency left (sufficiency questions are answered once)
        only_notes = best is not None and best[5] == n_verified and not [d for d in best[3] if d.get("backed", True)]
        if phase == "agent" or (phase == "repair" and rounds < cfg.max_repair_rounds):
            if phase != "agent" and only_notes:
                return done("")
            phase, rounds, round_turn = "repair", rounds + 1 if phase == "repair" else 1, 0
        elif phase == "repair" and cfg.escalation_model and not only_notes:
            phase, round_turn = "escalation", 0
            trace.add("escalation_started", reason=feedback[:6])
        else:
            return done("plan still failed verification after repair and escalation")


def _truncated_call(out: list[dict]) -> bool:
    """True when the response holds no usable function call because the last one was cut off (unparseable JSON)."""
    calls = [o for o in out if o.get("type") == "function_call"]
    if not calls:
        return True
    try:
        json.loads(calls[-1].get("arguments") or "{}")
        return False
    except json.JSONDecodeError:
        return True


def decision_fp(row: dict) -> tuple:
    """What a reviewer must not degrade without evidence: which cells get how much money, and each reported metric's
    status (settled value present or not)."""
    alloc = tuple(sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"])) for a in json.loads(row["allocations_json"])))
    mets = tuple(sorted((m["ad_variant_id"], m["scope"]["scope_id"], p, m[p]["status"], m[p].get("value") is not None)
                        for m in json.loads(row["decision_metrics_json"]) for p in ("primary", "secondary") if m.get(p)))
    return alloc, float(row["unallocated_budget_usd"]), mets


def _degrades(prev: tuple, new: tuple) -> list[str]:
    """Decision changes from prev to new: any allocation change, or a metric that was settled and no longer is."""
    out = []
    if prev[0] != new[0] or abs(prev[1] - new[1]) > 0.005:
        out.append("allocation changed")
    pm = {(a, s, p): (st, has) for a, s, p, st, has in prev[2]}
    for a, s, p, st, has in new[2]:
        o = pm.get((a, s, p))
        if o and o[0] == "confirmed" and o[1] and not (st == "confirmed" and has):
            out.append(f"{a}/{s} {p} downgraded from confirmed to {st}")
    return out


def _only_adds(prev: tuple, new: tuple) -> bool:
    """True when the revision keeps every funded amount and every settled metric and only puts more money to work."""
    was = {(a, s): v for a, s, v in prev[0]}
    now = {(a, s): v for a, s, v in new[0]}
    kept = all(now.get(c, 0) >= v - 0.005 for c, v in was.items())
    return kept and not [c for c in _degrades(prev, new) if c != "allocation changed"]


DECISION_NOTES = ("Not evaluated before concluding", "Confirmed cells that meet the limit", "stays unallocated while your own max_usd",
                  "pending results settle by")


def _decision_backing(prev: dict) -> list[str]:
    """Evidence on the revised candidate's review that bears on the DECISION: code sufficiency questions about which cells
    are funded, code-verified decision findings (e.g. an unsupported status downgrade), and critic contradictions whose
    evidence quote was verified. Wording findings (missing figure, unanswered ask, uncertainty) never back a decision change."""
    out = [f"sufficiency: {n[:60]}" for n in prev["notes"] if any(k in n for k in DECISION_NOTES)]
    for d in prev["defs"]:
        if d.get("decision") and d.get("backed", True):
            out.append(f"code check: {d['kind']}")
        elif d.get("severity") == "contradicted" and d.get("backed"):
            out.append(f"critic contradiction ({d['kind']}): {d.get('evidence', '')[:60]}")
    return out


def select_candidate(cands: list[dict]) -> dict:
    """Evidence-backed candidate selection (replaces "fewest reviewer complaints").

    1. A later candidate that changes the decision (money, or a settled metric's status) of the candidate it revised is
       SUPPORTED only if that revision was demanded by evidence: a verification rejection in between, a code sufficiency
       question, a code-verified finding (deterministic), or a critic contradiction whose evidence quote was verified.
       Uncertainty never supports a decision change; such a candidate is not eligible while a supported one exists.
    2. Among eligible candidates: fewest evidence-backed deficiencies, then fewest advisory ones, then the later one."""
    table, accepted_fp, eligible = [], None, []
    for i, c in enumerate(cands):
        fp = decision_fp(c["row"])
        backed = [d for d in c["defs"] if d.get("backed", True)]
        entry = {"n": c["n"], "role": c["role"], "backed_deficiencies": len(backed), "advisory": len(c["defs"]) - len(backed),
                 "decision_changes": [], "supported": True, "backing": []}
        if i and accepted_fp is not None:
            changes = _degrades(accepted_fp, fp)
            if changes:
                backing = (["verification rejection"] if c.get("rejected_before") else []) + _decision_backing(cands[i - 1])
                if not backing and _only_adds(accepted_fp, fp):
                    # the protection is against losing a supported decision. A verified revision that only adds money may
                    # complete an unanswered ask; doubt alone still backs nothing
                    backing = [f"adds money only, after: {d['kind']}" for d in cands[i - 1]["defs"] if d.get("backed", True)]
                entry.update(decision_changes=changes, supported=bool(backing), backing=backing)
        if entry["supported"]:
            accepted_fp = fp
            eligible.append((len(backed), len(c["defs"]) - len(backed), -i, c["n"]))
        table.append(entry)
    chosen = min(eligible)[3] if eligible else cands[-1]["n"]
    for e in table:
        e["chosen"] = e["n"] == chosen
    return {"chosen": chosen, "table": table}


def _finish(ds: Dataset, req: Request, trace: Trace, last, reason: str) -> dict:
    if last is not None:
        row, details, issues, args = last
        clean = sanitize(ds, req, args, issues)
        if clean is not None:
            outcome = "verified_kept" if not clean[1] else "sanitized"
            trace.add("case_done", outcome=outcome, reason=reason, removed=clean[1])
            return {"row": clean[0], "status": outcome, "reason": reason}
    trace.add("case_done", outcome="fallback", reason=reason)
    return {"row": planmod.fallback_row(ds, req, reason), "status": "fallback", "reason": reason}


def sanitize(ds: Dataset, req: Request, plan: dict, issues: list[str]):
    """Remove the parts of the model's own plan that failed verification, then re-verify. No new decisions are made."""
    import copy
    p = copy.deepcopy(plan)
    removed = []
    bad_cells = {tuple(x.split(" ")[0].split("/")) for x in issues if " is funded " in x or "Allocation order names" in x}
    bad_cells |= {tuple(x.split("Allocation order names ")[1].split(":")[0].split("/")) for x in issues if "Allocation order names" in x}
    if bad_cells:
        p["allocation"]["order"] = [o for o in p["allocation"]["order"] if (o["ad_id"], o["scope_id"]) not in bad_cells]
        removed.append(f"allocations {sorted(bad_cells)}")
    bad_refs = {x.split(" ")[1] for x in issues if x.startswith("Evidence ")}
    if bad_refs:
        p["evidence_refs"] = [e for e in p.get("evidence_refs", []) if e["source_id"] not in bad_refs]
        removed.append(f"evidence {sorted(bad_refs)}")
    if any("comparison" in x.lower() or x.startswith("ab-test") for x in issues):
        p["comparisons"] = [c for c in p.get("comparisons", []) if c["status"] == "proposed" and c.get("decision_rule")]
        removed.append("invalid analyzed comparisons")
    if any("Creative recommendation" in x or "timestamp" in x or "has no video" in x for x in issues):
        p["creative_recommendations"] = []
        removed.append("creative recommendations with invalid references")
    try:
        row, details = planmod.assemble(ds, req, p)
    except Exception:  # noqa: BLE001
        return None
    left = [x for x in planmod.verify(ds, req, row, details) if "primary metric is" not in x]
    if left:
        return None
    if removed:
        row["rationale"] = (row["rationale"] + " (Parts of the plan that failed verification were removed: " + "; ".join(removed) + ".)").strip()
    return row, removed
