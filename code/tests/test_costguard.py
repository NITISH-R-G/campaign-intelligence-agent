"""Offline tests for costguard (no network, no API key, no paid calls).

Run from the repository root:  python -m unittest discover -s code/tests -v
"""
import base64
import io
import multiprocessing as mp
import os
import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from costguard import BudgetError, Ledger, NotAuthorized, Policy, PriceTable  # noqa: E402
from costguard.estimate import estimate_request, text_tokens  # noqa: E402
from costguard.guarded import GuardedResponses  # noqa: E402
from costguard.report import render  # noqa: E402

PRICES = PriceTable.load(CODE / "config" / "prices.toml")
BASE_POLICY = Policy.load(CODE / "config" / "budget.toml")
TERRA = "gpt-6.1-terra"


def policy(**kw):
    p = replace(BASE_POLICY, **{k: v for k, v in kw.items() if k != "env_limits"})
    if "env_limits" in kw:
        p = replace(p, envelopes={k: {"limit_usd": v} for k, v in kw["env_limits"].items()})
    return p


def make(tmp, **kw):
    led = Ledger(Path(tmp) / "ledger.sqlite", PRICES, policy(**kw))
    return led


# ---- helpers for multi-process tests (must be importable by spawned children) ------------------------
def _proc_reserve(path, n_threads, results_q):
    led = Ledger(Path(path), PRICES, policy(env_limits={"t": 1.0}, case_max_calls=10**6, max_attempts_per_step=10**6,
                                            case_max_usd=10**6, case_max_calls_by_role={"agent": 10**6}))
    ok = []
    lock = threading.Lock()

    def worker(i):
        try:
            led.reserve("run-c", None, "agent", f"s-{os.getpid()}-{i}", TERRA, 10000, 2000)
            with lock:
                ok.append(i)
        except BudgetError:
            pass
    ts = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    results_q.put(len(ok))


def _proc_reserve_then_die(path):
    led = Ledger(Path(path), PRICES, policy(env_limits={"t": 1.0}))
    led.start_run("run-dead", "t")
    led.reserve("run-dead", "case_1", "agent", "turn1", TERRA, 10000, 2000)
    os._exit(0)   # dies without settling


class FakeRaw:
    def __init__(self, resp, headers=None):
        self._resp, self.headers = resp, headers or {}

    def parse(self):
        return self._resp


class FakeClient:
    def __init__(self, behaviour, max_retries=0):
        self.max_retries = max_retries
        self.sent = []
        outer = self

        class WR:
            def create(self, **params):
                outer.sent.append(params)
                return behaviour(params)
        self.responses = SimpleNamespace(with_raw_response=WR())


def ok_response(model=TERRA, tier="default", inp=9000, cached=0, write=0, out=1500, reasoning=600):
    usage = SimpleNamespace(input_tokens=inp, output_tokens=out,
                            input_tokens_details=SimpleNamespace(cached_tokens=cached, cache_write_tokens=write),
                            output_tokens_details=SimpleNamespace(reasoning_tokens=reasoning))
    return SimpleNamespace(id="resp_1", model=model, service_tier=tier, status="completed", usage=usage)


class APIStatus(Exception):
    def __init__(self, code):
        super().__init__(f"status {code}")
        self.status_code = code


class CostguardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="costguard_")

    # -- pricing -------------------------------------------------------------------------------------
    def test_upper_bound_uses_cache_write_rate_and_output_cap(self):
        self.assertAlmostEqual(PRICES.upper_bound(TERRA, 10000, 2000), (10000 * 1.25 + 2000 * 5.0) / 1e6)

    def test_actual_splits_plain_cached_and_cache_write(self):
        self.assertAlmostEqual(PRICES.actual(TERRA, 10000, 4000, 2000, 1000), (4000 * 1.0 + 4000 * 0.05 + 2000 * 1.25 + 1000 * 5.0) / 1e6)

    def test_audio_probe_reserves_at_audio_rate_and_settles_by_modality(self):
        model = "gpt-audio-1.5"
        led = make(self.tmp, env_limits={"t": 0.2})
        led.authorize("t", "test")
        led.start_run("audio", "t")
        r = led.reserve("audio", "clip1", "asset", "probe", model, 3000, 500)
        self.assertAlmostEqual(r.reserved_usd, (3000 * 32 + 500 * 64) / 1e6)
        cost = led.settle(r, {"input_tokens": 250, "audio_input_tokens": 150, "output_tokens": 50},
                           model, "default", response_id="chatcmpl-1")
        self.assertAlmostEqual(cost, (100 * 2.5 + 150 * 32 + 50 * 10) / 1e6)
        self.assertEqual(led.calls("audio")[0]["input_tokens"], 250)

    def test_long_context_refused_and_unpriced_model_refused(self):
        with self.assertRaises(ValueError):
            PRICES.upper_bound(TERRA, 272000, 10)
        with self.assertRaises(KeyError):
            PRICES.upper_bound("gpt-unknown", 10, 10)

    # -- authorization and caps ------------------------------------------------------------------------
    def test_unauthorized_envelope_blocks_everything(self):
        led = make(self.tmp)
        with self.assertRaises(NotAuthorized):
            led.start_run("r1", "benchmark")
        led.authorize("benchmark", "test")
        led.start_run("r1", "benchmark")
        led.revoke("benchmark")
        with self.assertRaises(NotAuthorized):
            led.reserve("r1", "case_1", "agent", "t1", TERRA, 1000, 500)
        self.assertEqual(led.calls("r1"), [])

    def test_authorization_requires_note(self):
        led = make(self.tmp)
        with self.assertRaises(ValueError):
            led.authorize("benchmark", "  ")

    def test_envelope_limit(self):
        led = make(self.tmp, env_limits={"t": 0.05})
        led.authorize("t", "test"); led.start_run("r", "t")
        led.reserve("r", "c1", "agent", "a", TERRA, 10000, 2000)
        led.reserve("r", "c2", "agent", "a", TERRA, 10000, 2000)
        with self.assertRaisesRegex(BudgetError, "envelope"):
            led.reserve("r", "c3", "agent", "a", TERRA, 10000, 2000)

    def test_global_cap_spans_envelopes(self):
        led = make(self.tmp, env_limits={"a": 1.0, "b": 1.0}, global_cap_usd=0.06, safety_margin_usd=0.01)
        for e in "ab":
            led.authorize(e, "test"); led.start_run(f"r{e}", e)
        led.reserve("ra", "c", "agent", "x", TERRA, 10000, 2000)
        led.reserve("rb", "c", "agent", "x", TERRA, 10000, 2000)
        with self.assertRaisesRegex(BudgetError, "global cap"):
            led.reserve("rb", "d", "agent", "x", TERRA, 10000, 2000)

    def test_case_role_attempt_and_usd_caps(self):
        led = make(self.tmp, env_limits={"t": 10.0}, case_max_calls=3, case_max_calls_by_role={"agent": 2, "critic": 1},
                   max_attempts_per_step=2, case_max_usd=1.0)
        led.authorize("t", "test"); led.start_run("r", "t")
        led.reserve("r", "c", "agent", "turn1", TERRA, 1000, 500)
        led.reserve("r", "c", "agent", "turn1", TERRA, 1000, 500)          # retry = attempt 2
        with self.assertRaisesRegex(BudgetError, "agent call cap"):
            led.reserve("r", "c", "agent", "turn2", TERRA, 1000, 500)
        led.reserve("r", "c", "critic", "check", TERRA, 1000, 500)
        with self.assertRaisesRegex(BudgetError, "call cap"):
            led.reserve("r", "c", "critic", "check2", TERRA, 1000, 500)
        led2 = make(Path(self.tmp) / "b", env_limits={"t": 10.0}, case_max_usd=0.03)
        led2.authorize("t", "test"); led2.start_run("r", "t")
        led2.reserve("r", "c", "agent", "a", TERRA, 10000, 2000)            # 0.0225
        with self.assertRaisesRegex(BudgetError, "case cap"):
            led2.reserve("r", "c", "agent", "b", TERRA, 10000, 2000)

    def test_attempt_cap(self):
        led = make(self.tmp, env_limits={"t": 10.0}, max_attempts_per_step=2)
        led.authorize("t", "test"); led.start_run("r", "t")
        for _ in range(2):
            res = led.reserve("r", "c", "agent", "turn1", TERRA, 1000, 500)
            led.fail(res, possibly_billed=False, error="429")
        with self.assertRaisesRegex(BudgetError, "attempt cap"):
            led.reserve("r", "c", "agent", "turn1", TERRA, 1000, 500)

    def test_output_and_input_limits(self):
        led = make(self.tmp, env_limits={"t": 10.0}, max_input_tokens=5000)
        led.authorize("t", "test"); led.start_run("r", "t")
        with self.assertRaisesRegex(BudgetError, "max_input_tokens"):
            led.reserve("r", "c", "agent", "a", TERRA, 6000, 100)
        with self.assertRaisesRegex(BudgetError, "exceeds the critic cap"):
            led.reserve("r", "c", "critic", "a", TERRA, 1000, 99999)
        with self.assertRaisesRegex(BudgetError, "positive"):
            led.reserve("r", "c", "agent", "a", TERRA, 1000, 0)

    def test_keep_back_pacing(self):
        led = make(self.tmp, env_limits={"t": 0.05})
        led.authorize("t", "test"); led.start_run("r", "t")
        with self.assertRaisesRegex(BudgetError, "keep-back"):
            led.reserve("r", "c", "agent", "a", TERRA, 10000, 2000, keep_back_usd=0.03)
        led.reserve("r", "c", "agent", "a", TERRA, 10000, 2000, keep_back_usd=0.02)

    # -- settlement ------------------------------------------------------------------------------------
    def test_settle_failures_and_status(self):
        led = make(self.tmp, env_limits={"t": 1.0})
        led.authorize("t", "test"); led.start_run("r", "t")
        a = led.reserve("r", "c1", "agent", "a", TERRA, 10000, 2000)
        b = led.reserve("r", "c2", "agent", "a", TERRA, 10000, 2000)
        d = led.reserve("r", "c3", "agent", "a", TERRA, 10000, 2000)
        cost = led.settle(a, {"input_tokens": 10000, "cached_tokens": 4000, "cache_write_tokens": 2000, "output_tokens": 1000}, TERRA, "default")
        led.fail(b, possibly_billed=True, error="timeout")
        led.fail(d, possibly_billed=False, error="429")
        st = led.status()["envelopes"]["t"]
        self.assertAlmostEqual(st["charged_usd"], round(cost + b.reserved_usd, 6))
        with self.assertRaises(BudgetError):
            led.settle(a, {"input_tokens": 1, "output_tokens": 1}, TERRA, "default")   # double settle refused

    def test_model_mismatch_and_priority_tier_are_flagged_and_priced_conservatively(self):
        led = make(self.tmp, env_limits={"t": 1.0})
        led.authorize("t", "test"); led.start_run("r", "t")
        a = led.reserve("r", "c", "agent", "a", TERRA, 10000, 2000)
        cost = led.settle(a, {"input_tokens": 9000, "output_tokens": 1000}, "gpt-6.2-sol-2026-11-01", "priority")
        self.assertAlmostEqual(cost, 2 * PRICES.actual("gpt-6.2-sol", 9000, 0, 0, 1000))
        flags = led.calls("r")[0]["flags"]
        self.assertIn("model_mismatch", flags); self.assertIn("service_tier:priority", flags); self.assertIn("over_reservation", flags)

    # -- concurrency and recovery --------------------------------------------------------------------
    def test_concurrent_processes_never_oversubscribe(self):
        path = Path(self.tmp) / "ledger.sqlite"
        led = Ledger(path, PRICES, policy(env_limits={"t": 1.0}))
        led.authorize("t", "test"); led.start_run("run-c", "t")
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        procs = [ctx.Process(target=_proc_reserve, args=(str(path), 20, q)) for _ in range(4)]
        [p.start() for p in procs]
        got = sum(q.get(timeout=120) for _ in procs)
        [p.join() for p in procs]
        per = PRICES.upper_bound(TERRA, 10000, 2000)
        self.assertEqual(got, int(1.0 // per))                     # 44 of 80 attempts fit exactly
        self.assertLessEqual(led.status()["envelopes"]["t"]["charged_usd"], 1.0)

    def test_crash_recovery_orphans_and_resume(self):
        path = Path(self.tmp) / "ledger.sqlite"
        led = Ledger(path, PRICES, policy(env_limits={"t": 1.0}))
        led.authorize("t", "test")
        p = mp.get_context("spawn").Process(target=_proc_reserve_then_die, args=(str(path),))
        p.start(); p.join(60)
        with self.assertRaisesRegex(BudgetError, "open reservations"):
            led.start_run("run-dead", "t")
        orphans = led.recover()
        self.assertEqual(len(orphans), 1)
        self.assertAlmostEqual(led.status()["envelopes"]["t"]["charged_usd"], round(PRICES.upper_bound(TERRA, 10000, 2000), 6))
        led.start_run("run-dead", "t")                                # resume under the same run id
        led.checkpoint("run-dead", "case_1", "done", "abc")
        self.assertEqual(led.done_cases("run-dead"), {"case_1"})

    # -- guarded client ------------------------------------------------------------------------------
    def test_guard_requires_no_sdk_retries(self):
        led = make(self.tmp, env_limits={"t": 1.0})
        with self.assertRaises(BudgetError):
            GuardedResponses(FakeClient(lambda p: None, max_retries=2), led, "r")

    def test_guarded_call_settles_and_fixes_parameters(self):
        led = make(self.tmp, env_limits={"t": 1.0})
        led.authorize("t", "test"); led.start_run("r", "t")
        cl = FakeClient(lambda p: FakeRaw(ok_response(), {"x-ratelimit-remaining-tokens": "990000"}))
        g = GuardedResponses(cl, led, "r")
        g.create(case_id="c", role="agent", step="t1", model=TERRA, input=[{"role": "user", "content": "hello"}],
                 max_output_tokens=2000, instructions="rules")
        sent = cl.sent[0]
        self.assertEqual((sent["service_tier"], sent["store"], sent["max_output_tokens"]), ("default", False, 2000))
        row = led.calls("r")[0]
        self.assertEqual(row["status"], "settled"); self.assertEqual(row["reasoning_tokens"], 600)
        self.assertIn("990000", row["ratelimit"])
        with self.assertRaises(BudgetError):
            g.create(case_id="c", role="agent", step="t2", model=TERRA, input="x", max_output_tokens=10, service_tier="priority")

    def test_guarded_failures_are_classified(self):
        led = make(self.tmp, env_limits={"t": 1.0})
        led.authorize("t", "test"); led.start_run("r", "t")

        def boom(code):
            def f(p):
                raise APIStatus(code) if code else TimeoutError("read timed out")
            return f
        for i, code in enumerate((429, None, 500)):
            g = GuardedResponses(FakeClient(boom(code)), led, "r")
            with self.assertRaises(Exception):
                g.create(case_id=f"c{i}", role="agent", step="t", model=TERRA, input="x", max_output_tokens=100)
        st = [c["status"] for c in led.calls("r")]
        self.assertEqual(st, ["failed_unbilled", "failed_billable", "failed_billable"])

    def test_guard_refuses_before_sending_when_budget_short(self):
        led = make(self.tmp, env_limits={"t": 0.001})
        led.authorize("t", "test"); led.start_run("r", "t")
        cl = FakeClient(lambda p: FakeRaw(ok_response()))
        with self.assertRaises(BudgetError):
            GuardedResponses(cl, led, "r").create(case_id="c", role="agent", step="t", model=TERRA, input="x" * 30000,
                                                  max_output_tokens=2000)
        self.assertEqual(cl.sent, [])                                   # nothing left the process

    # -- estimate and report -------------------------------------------------------------------------
    def test_estimate_is_pessimistic(self):
        s = "The quick brown fox jumps over the lazy dog. " * 100   # ~900 real tokens at ~4 chars/token
        self.assertGreaterEqual(text_tokens(s), len(s) / 3.0)
        from PIL import Image
        buf = io.BytesIO(); Image.new("RGB", (600, 600)).save(buf, "JPEG")
        url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        est = estimate_request([{"role": "user", "content": [{"type": "input_image", "image_url": url}]}])
        self.assertGreaterEqual(est, 19 * 19 * 1.5)

    def test_usage_report_contains_required_fields(self):
        led = make(self.tmp, env_limits={"t": 1.0})
        led.authorize("t", "test"); led.start_run("r", "t", n_requests=2)
        cl = FakeClient(lambda p: FakeRaw(ok_response()))
        g = GuardedResponses(cl, led, "r")
        for c in ("case_1", "case_2"):
            g.create(case_id=c, role="agent", step="t1", model=TERRA, input="x", max_output_tokens=2000)
        g.create(case_id="case_1", role="critic", step="check", model=TERRA, input="y", max_output_tokens=1500)
        text = render(led, "r")
        for needle in ("OpenAI", "gpt-6.1-terra", "Model calls | 3", "Input tokens", "Output tokens", "Total tokens",
                       "Average tokens per request", "Estimated total cost", "Estimated cost per request", "All models", "critic"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
