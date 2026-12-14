"""Enforceable global cost ledger (SQLite, process- and thread-safe).

Every model call is reserved before it is sent and settled after it returns. A reservation is the most
the call can cost (prices.PriceTable.upper_bound). A call is refused, and never sent, if its reservation
would take any of these over its limit:
  * the global cap minus the safety margin (sum over every envelope and run),
  * its envelope's limit (envelopes must be explicitly authorized first),
  * its case's USD cap, call cap, per-role call cap or per-step attempt cap,
  * the maximum input size.
Charged amount per call: settled -> actual cost; reserved / orphaned / failed_billable -> the full
reservation (we cannot prove it was not billed); failed_unbilled -> 0 (only for errors raised before the
request left this process, or an HTTP 4xx that the API documents as not processed).
Writes use BEGIN IMMEDIATE so concurrent reservations from threads or processes serialize on the
database lock; the check and the insert happen in one transaction.
"""
from __future__ import annotations

import json
import os
import socket
import sqlite3
import sys
import time
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .prices import PriceTable

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS envelopes (
    name TEXT PRIMARY KEY, limit_usd REAL NOT NULL CHECK (limit_usd >= 0), purpose TEXT,
    authorized INTEGER NOT NULL DEFAULT 0, authorized_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, envelope TEXT NOT NULL REFERENCES envelopes(name), started_at TEXT NOT NULL,
    pid INTEGER, host TEXT, status TEXT NOT NULL CHECK (status IN ('active','finished','aborted')),
    n_requests INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS calls (
    call_id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(run_id),
    envelope TEXT NOT NULL, case_id TEXT, role TEXT NOT NULL, step TEXT NOT NULL, attempt INTEGER NOT NULL,
    model TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('reserved','settled','failed_billable','failed_unbilled','orphaned')),
    est_input_tokens INTEGER NOT NULL, max_output_tokens INTEGER NOT NULL, reserved_usd REAL NOT NULL,
    actual_usd REAL, input_tokens INTEGER, cached_tokens INTEGER, cache_write_tokens INTEGER,
    output_tokens INTEGER, reasoning_tokens INTEGER, response_model TEXT, service_tier TEXT, response_id TEXT,
    response_status TEXT, ratelimit TEXT, flags TEXT, error TEXT, t_reserved REAL NOT NULL, t_closed REAL);
CREATE INDEX IF NOT EXISTS calls_run_case ON calls(run_id, case_id);
CREATE INDEX IF NOT EXISTS calls_envelope ON calls(envelope);
CREATE TABLE IF NOT EXISTS checkpoints (
    run_id TEXT NOT NULL, case_id TEXT NOT NULL, status TEXT NOT NULL, output_sha256 TEXT, t REAL NOT NULL,
    PRIMARY KEY (run_id, case_id));
"""

CHARGED = """CASE status WHEN 'settled' THEN actual_usd WHEN 'failed_unbilled' THEN 0 ELSE
             MAX(reserved_usd, COALESCE(actual_usd, 0)) END"""


class BudgetError(RuntimeError):
    """Raised when a reservation is refused. The call must not be sent."""


class NotAuthorized(BudgetError):
    pass


@dataclass(frozen=True)
class Reservation:
    call_id: int
    run_id: str
    case_id: str | None
    role: str
    model: str
    reserved_usd: float
    max_output_tokens: int


@dataclass(frozen=True)
class Policy:
    global_cap_usd: float
    safety_margin_usd: float
    max_input_tokens: int
    envelopes: dict[str, dict]
    case_max_calls: int
    case_max_calls_by_role: dict[str, int]
    max_attempts_per_step: int
    case_max_usd: float
    max_output_tokens: dict[str, int]

    @classmethod
    def load(cls, path: Path) -> "Policy":
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        pc = d["per_case"]
        return cls(global_cap_usd=float(d["global_cap_usd"]), safety_margin_usd=float(d["safety_margin_usd"]),
                   max_input_tokens=int(d["max_input_tokens"]), envelopes=d["envelopes"],
                   case_max_calls=int(pc["max_calls"]), case_max_calls_by_role=dict(pc["max_calls_by_role"]),
                   max_attempts_per_step=int(pc["max_attempts_per_step"]), case_max_usd=float(pc["max_usd"]),
                   max_output_tokens=dict(d["max_output_tokens"]))


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":   # os.kill(pid, 0) would terminate the process on Windows
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            return bool(ok) and code.value == 259      # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class Ledger:
    def __init__(self, path: Path, prices: PriceTable, policy: Policy):
        self.path = Path(path)
        self.prices = prices
        self.policy = policy
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._auto() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            for name, env in policy.envelopes.items():
                c.execute("INSERT INTO envelopes(name, limit_usd, purpose) VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET "
                          "limit_usd=excluded.limit_usd, purpose=excluded.purpose", (name, float(env["limit_usd"]), env.get("purpose")))
            c.execute("INSERT INTO meta VALUES ('global_cap_usd', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (str(policy.global_cap_usd),))

    # -- connection / transaction helpers ------------------------------------------------------------
    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=60, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=60000")
        return c

    @contextmanager
    def _auto(self):
        c = self._conn()
        try:
            yield c
        finally:
            c.close()

    def _tx(self):
        c = self._conn()
        c.execute("BEGIN IMMEDIATE")
        return c

    @staticmethod
    def _charged(c, where: str, args: tuple) -> float:
        return float(c.execute(f"SELECT COALESCE(SUM({CHARGED}),0) FROM calls WHERE {where}", args).fetchone()[0])

    # -- envelopes and runs --------------------------------------------------------------------------
    def authorize(self, envelope: str, note: str) -> None:
        if not note.strip():
            raise ValueError("an authorization note (who approved, when) is required")
        with self._auto() as c:
            if c.execute("UPDATE envelopes SET authorized=1, authorized_at=?, note=? WHERE name=?",
                         (_now_iso(), note, envelope)).rowcount != 1:
                raise KeyError(envelope)

    def revoke(self, envelope: str) -> None:
        with self._auto() as c:
            c.execute("UPDATE envelopes SET authorized=0 WHERE name=?", (envelope,))

    def start_run(self, run_id: str, envelope: str, n_requests: int | None = None, note: str = "") -> None:
        c = self._tx()
        try:
            env = c.execute("SELECT authorized FROM envelopes WHERE name=?", (envelope,)).fetchone()
            if env is None:
                raise KeyError(f"unknown envelope {envelope!r}")
            if not env["authorized"]:
                raise NotAuthorized(f"envelope {envelope!r} is not authorized; no paid call may be made against it")
            row = c.execute("SELECT status, envelope FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                c.execute("INSERT INTO runs VALUES (?,?,?,?,?,'active',?,?)",
                          (run_id, envelope, _now_iso(), os.getpid(), socket.gethostname(), n_requests, note))
            else:   # resume: only after recover() closed the previous owner's open reservations
                if row["envelope"] != envelope:
                    raise BudgetError(f"run {run_id} belongs to envelope {row['envelope']}")
                open_ = c.execute("SELECT COUNT(*) FROM calls WHERE run_id=? AND status='reserved'", (run_id,)).fetchone()[0]
                if open_:
                    raise BudgetError(f"run {run_id} has {open_} open reservations; run recover() first")
                c.execute("UPDATE runs SET status='active', pid=?, host=? WHERE run_id=?", (os.getpid(), socket.gethostname(), run_id))
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        finally:
            c.close()

    def finish_run(self, run_id: str, status: str = "finished") -> None:
        with self._auto() as c:
            c.execute("UPDATE runs SET status=? WHERE run_id=?", (status, run_id))

    def recover(self, force: bool = False) -> list[int]:
        """Close reservations left open by a process that died. They stay charged at the full reservation."""
        orphaned = []
        c = self._tx()
        try:
            for run in c.execute("SELECT run_id, pid, host FROM runs WHERE status='active'").fetchall():
                local = run["host"] == socket.gethostname()
                if force or (local and not _pid_alive(run["pid"] or 0)):
                    ids = [r[0] for r in c.execute("SELECT call_id FROM calls WHERE run_id=? AND status='reserved'", (run["run_id"],))]
                    c.execute("UPDATE calls SET status='orphaned', t_closed=?, error=COALESCE(error,'process ended before settlement') "
                              "WHERE run_id=? AND status='reserved'", (time.time(), run["run_id"]))
                    c.execute("UPDATE runs SET status='aborted' WHERE run_id=?", (run["run_id"],))
                    orphaned += ids
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        finally:
            c.close()
        return orphaned

    # -- reservations --------------------------------------------------------------------------------
    def reserve(self, run_id: str, case_id: str | None, role: str, step: str, model: str,
                est_input_tokens: int, max_output_tokens: int, keep_back_usd: float = 0.0) -> Reservation:
        """Reserve the worst-case cost of one call. `keep_back_usd` is envelope money that must remain
        unreserved after this call (e.g. the minimum needed to finish the remaining cases)."""
        p = self.policy
        role_cap_tokens = p.max_output_tokens.get(role)
        if role_cap_tokens is not None and max_output_tokens > max(role_cap_tokens, p.max_output_tokens.get(f"{role}_final", 0)):
            raise BudgetError(f"max_output_tokens {max_output_tokens} exceeds the {role} cap")
        if max_output_tokens <= 0:
            raise BudgetError("max_output_tokens must be positive and explicit")
        if est_input_tokens > p.max_input_tokens:
            raise BudgetError(f"input estimate {est_input_tokens} exceeds max_input_tokens {p.max_input_tokens}")
        upper = self.prices.upper_bound(model, est_input_tokens, max_output_tokens)
        c = self._tx()
        try:
            run = c.execute("SELECT r.envelope, r.status, e.limit_usd, e.authorized FROM runs r JOIN envelopes e "
                            "ON e.name=r.envelope WHERE r.run_id=?", (run_id,)).fetchone()
            if run is None:
                raise BudgetError(f"unknown run {run_id}")
            if run["status"] != "active":
                raise BudgetError(f"run {run_id} is {run['status']}")
            if not run["authorized"]:
                raise NotAuthorized(f"envelope {run['envelope']} is not authorized")
            glob = self._charged(c, "1=1", ())
            if glob + upper > p.global_cap_usd - p.safety_margin_usd + 1e-12:
                raise BudgetError(f"global cap: charged ${glob:.4f} + reservation ${upper:.4f} > "
                                  f"${p.global_cap_usd - p.safety_margin_usd:.2f}")
            env = self._charged(c, "envelope=?", (run["envelope"],))
            if env + upper + keep_back_usd > run["limit_usd"] + 1e-12:
                raise BudgetError(f"envelope {run['envelope']}: charged ${env:.4f} + reservation ${upper:.4f} "
                                  f"+ keep-back ${keep_back_usd:.4f} > ${run['limit_usd']:.2f}")
            if case_id is not None:
                n_case = c.execute("SELECT COUNT(*) FROM calls WHERE run_id=? AND case_id=?", (run_id, case_id)).fetchone()[0]
                if n_case + 1 > p.case_max_calls:
                    raise BudgetError(f"{case_id}: call cap {p.case_max_calls} reached")
                n_role = c.execute("SELECT COUNT(*) FROM calls WHERE run_id=? AND case_id=? AND role=? AND status!='failed_unbilled'",
                                   (run_id, case_id, role)).fetchone()[0]
                if n_role + 1 > p.case_max_calls_by_role.get(role, p.case_max_calls):
                    raise BudgetError(f"{case_id}: {role} call cap reached")
                case_usd = self._charged(c, "run_id=? AND case_id=?", (run_id, case_id))
                if case_usd + upper > p.case_max_usd + 1e-12:
                    raise BudgetError(f"{case_id}: case cap ${p.case_max_usd:.2f} (charged ${case_usd:.4f} + ${upper:.4f})")
            attempt = c.execute("SELECT COUNT(*) FROM calls WHERE run_id=? AND case_id IS ? AND role=? AND step=?",
                                (run_id, case_id, role, step)).fetchone()[0] + 1
            if attempt > p.max_attempts_per_step:
                raise BudgetError(f"{case_id}/{role}/{step}: attempt cap {p.max_attempts_per_step} reached")
            cur = c.execute("INSERT INTO calls(run_id, envelope, case_id, role, step, attempt, model, status, est_input_tokens, "
                            "max_output_tokens, reserved_usd, t_reserved) VALUES (?,?,?,?,?,?,?,'reserved',?,?,?,?)",
                            (run_id, run["envelope"], case_id, role, step, attempt, model, est_input_tokens,
                             max_output_tokens, upper, time.time()))
            c.execute("COMMIT")
            return Reservation(cur.lastrowid, run_id, case_id, role, model, upper, max_output_tokens)
        except BaseException:
            c.execute("ROLLBACK")
            raise
        finally:
            c.close()

    def settle(self, res: Reservation, usage: dict, response_model: str | None, service_tier: str | None,
               response_id: str | None = None, response_status: str | None = None, ratelimit: dict | None = None) -> float:
        """Record actual usage. Usage keys: input_tokens, output_tokens, cached_tokens, cache_write_tokens, reasoning_tokens."""
        flags = []
        model_for_price = res.model
        if response_model and not response_model.startswith(res.model):
            flags.append(f"model_mismatch:{response_model}")
            priced = [m for m in self.prices.models if response_model.startswith(m)]
            model_for_price = priced[0] if priced else max(self.prices.models, key=lambda m: self.prices.models[m].output)
        tier_mult = 1.0
        if service_tier not in (None, "default", "auto", "flex", "batch"):
            flags.append(f"service_tier:{service_tier}")
            tier_mult = 2.0                                  # priority / fast processing is billed at up to 2x
        it = int(usage.get("input_tokens") or 0)
        ot = int(usage.get("output_tokens") or 0)
        audio_input = int(usage.get("audio_input_tokens") or 0)
        audio_output = int(usage.get("audio_output_tokens") or 0)
        if audio_input or audio_output:
            flags.append(f"audio_tokens:input={audio_input},output={audio_output}")
        cost = tier_mult * self.prices.actual(model_for_price, it, int(usage.get("cached_tokens") or 0),
                                             int(usage.get("cache_write_tokens") or 0), ot,
                                             audio_input_tokens=audio_input, audio_output_tokens=audio_output)
        if cost > res.reserved_usd + 1e-9:
            flags.append(f"over_reservation:{cost - res.reserved_usd:.6f}")
        with self._auto() as c:
            n = c.execute("UPDATE calls SET status='settled', actual_usd=?, input_tokens=?, cached_tokens=?, cache_write_tokens=?, "
                          "output_tokens=?, reasoning_tokens=?, response_model=?, service_tier=?, response_id=?, response_status=?, "
                          "ratelimit=?, flags=?, t_closed=? WHERE call_id=? AND status='reserved'",
                          (cost, it, usage.get("cached_tokens"), usage.get("cache_write_tokens"), ot, usage.get("reasoning_tokens"),
                           response_model, service_tier, response_id, response_status, json.dumps(ratelimit) if ratelimit else None,
                           json.dumps(flags) if flags else None, time.time(), res.call_id)).rowcount
            if n != 1:
                raise BudgetError(f"call {res.call_id} was not open (already settled or orphaned)")
        return cost

    def fail(self, res: Reservation, possibly_billed: bool, error: str) -> None:
        status = "failed_billable" if possibly_billed else "failed_unbilled"
        with self._auto() as c:
            c.execute("UPDATE calls SET status=?, error=?, t_closed=? WHERE call_id=? AND status='reserved'",
                      (status, error[:500], time.time(), res.call_id))

    # -- checkpoints ---------------------------------------------------------------------------------
    def checkpoint(self, run_id: str, case_id: str, status: str, output_sha256: str | None = None) -> None:
        with self._auto() as c:
            c.execute("INSERT INTO checkpoints VALUES (?,?,?,?,?) ON CONFLICT(run_id, case_id) DO UPDATE SET "
                      "status=excluded.status, output_sha256=excluded.output_sha256, t=excluded.t",
                      (run_id, case_id, status, output_sha256, time.time()))

    def done_cases(self, run_id: str) -> set[str]:
        with self._auto() as c:
            return {r[0] for r in c.execute("SELECT case_id FROM checkpoints WHERE run_id=? AND status='done'", (run_id,))}

    # -- reporting -----------------------------------------------------------------------------------
    def status(self) -> dict:
        with self._auto() as c:
            envs = {}
            for e in c.execute("SELECT * FROM envelopes ORDER BY name"):
                ch = self._charged(c, "envelope=?", (e["name"],))
                op = float(c.execute("SELECT COALESCE(SUM(reserved_usd),0) FROM calls WHERE envelope=? AND status='reserved'",
                                     (e["name"],)).fetchone()[0])
                envs[e["name"]] = {"limit_usd": e["limit_usd"], "authorized": bool(e["authorized"]), "charged_usd": round(ch, 6),
                                   "open_reservations_usd": round(op, 6), "remaining_usd": round(e["limit_usd"] - ch, 6)}
            total = self._charged(c, "1=1", ())
            return {"global_cap_usd": self.policy.global_cap_usd, "safety_margin_usd": self.policy.safety_margin_usd,
                    "charged_usd": round(total, 6), "remaining_usd": round(self.policy.global_cap_usd - self.policy.safety_margin_usd - total, 6),
                    "envelopes": envs}

    def calls(self, run_id: str) -> list[dict]:
        with self._auto() as c:
            return [dict(r) for r in c.execute("SELECT * FROM calls WHERE run_id=? ORDER BY call_id", (run_id,))]

    def run(self, run_id: str) -> dict | None:
        with self._auto() as c:
            r = c.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
            return dict(r) if r else None

    def envelope_remaining(self, envelope: str) -> float:
        return self.status()["envelopes"][envelope]["remaining_usd"]
