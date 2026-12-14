"""Read-only access to the kickoff dataset, with the evidence cutoff enforced in code.

Every query runs on an in-memory connection with the eight databases ATTACHed read-only
(`mode=ro&immutable=1`), `PRAGMA query_only=ON` and an authorizer that permits only SELECT/READ.
Every accessor that returns time-stamped evidence takes `as_of` and drops rows reported later, so
nothing the agent sees can come from after the cutoff (problem_statement.md: "Base today's
allocation on the evidence available by as_of").

Table and column names are verbatim from the databases (research/december26/SCHEMA.md).
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

DBS = ("ab_tests", "ad_limits", "ads", "case_scopes", "delivery_report", "outcome_reports",
       "secondary_reports", "video_segment_metrics")
REQUEST_FIELDS = ("case_id", "campaign_id", "question", "as_of", "decision_deadline", "budget_usd", "objective",
                  "success_event", "outcome_value_usd", "incentive_cost_usd", "secondary_metric", "secondary_operator",
                  "secondary_limit_pct")
_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", -1)}


def _authorizer(op, *_):
    return sqlite3.SQLITE_OK if op in _ALLOWED else sqlite3.SQLITE_DENY


@dataclass(frozen=True)
class Request:
    case_id: str
    campaign_id: str
    question: str
    as_of: str
    decision_deadline: str
    budget_usd: float
    objective: str
    success_event: str
    outcome_value_usd: float | None
    incentive_cost_usd: float | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: float

    @classmethod
    def from_row(cls, r: dict) -> "Request":
        def num(v):
            return float(v) if v not in (None, "") else None
        return cls(case_id=r["case_id"], campaign_id=r["campaign_id"], question=r["question"], as_of=r["as_of"],
                   decision_deadline=r["decision_deadline"], budget_usd=float(r["budget_usd"]), objective=r["objective"],
                   success_event=r["success_event"], outcome_value_usd=num(r.get("outcome_value_usd")),
                   incentive_cost_usd=num(r.get("incentive_cost_usd")), secondary_metric=r["secondary_metric"],
                   secondary_operator=r["secondary_operator"], secondary_limit_pct=float(r["secondary_limit_pct"]))

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in REQUEST_FIELDS}


def read_requests(path: Path) -> list[Request]:
    text = Path(path).read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    missing = set(REQUEST_FIELDS) - set(rows[0].keys() if rows else REQUEST_FIELDS)
    if missing:
        raise ValueError(f"{path}: missing request columns {sorted(missing)}")
    return [Request.from_row(r) for r in rows]


class Dataset:
    """One instance per process; connections are per thread."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        for name in DBS:
            if not (self.root / f"{name}.sqlite").is_file():
                raise FileNotFoundError(self.root / f"{name}.sqlite")
        self._local = threading.local()
        self._briefs = self._load_briefs()

    # -- plumbing --------------------------------------------------------------------------------
    def _conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect("file::memory:?mode=memory", uri=True, check_same_thread=False)
            for name in DBS:
                uri = "file:" + (self.root / f"{name}.sqlite").as_posix() + "?mode=ro&immutable=1"
                c.execute(f"ATTACH DATABASE ? AS {name}", (uri,))
            c.execute("PRAGMA query_only=ON")
            c.set_authorizer(_authorizer)
            c.row_factory = sqlite3.Row
            self._local.conn = c
        return c

    def q(self, sql: str, args: tuple | dict = ()) -> list[dict]:
        return [dict(r) for r in self._conn().execute(sql, args)]

    def _load_briefs(self) -> dict[str, dict]:
        out = {}
        for p in sorted((self.root / "campaign_briefs").glob("*.md")):
            text = p.read_text(encoding="utf-8")
            m = re.search(r"Campaign ID\*\*\s*`(campaign_\d+)`", text)
            if m:
                out[m.group(1)] = {"path": f"campaign_briefs/{p.name}", "text": text}
        return out

    # -- request-level ---------------------------------------------------------------------------
    def brief(self, campaign_id: str) -> dict | None:
        return self._briefs.get(campaign_id)

    def scopes(self, case_id: str) -> list[dict]:
        return self.q("SELECT * FROM case_scopes.case_scopes WHERE case_id=? ORDER BY scope_id", (case_id,))

    def scope(self, scope_id: str) -> dict | None:
        r = self.q("SELECT * FROM case_scopes.case_scopes WHERE scope_id=?", (scope_id,))
        return r[0] if r else None

    def campaign_ads(self, campaign_id: str, source: str | None = None) -> list[dict]:
        sql = "SELECT * FROM ads.ads WHERE campaign_id=?" + (" AND ad_source=?" if source else "") + " ORDER BY ad_id"
        return self.q(sql, (campaign_id, source) if source else (campaign_id,))

    def ad(self, ad_id: str) -> dict | None:
        r = self.q("SELECT * FROM ads.ads WHERE ad_id=?", (ad_id,))
        return r[0] if r else None

    # -- evidence (cutoff enforced) --------------------------------------------------------------
    def deliveries(self, case_id: str, as_of: str) -> list[dict]:
        return self.q("SELECT d.* FROM delivery_report.delivery_report d JOIN case_scopes.case_scopes s ON s.scope_id=d.scope_id "
                      "WHERE s.case_id=? AND d.delivery_date<=? ORDER BY d.delivery_id", (case_id, as_of))

    def deliveries_for(self, ad_id: str, scope_id: str, as_of: str) -> list[dict]:
        return self.q("SELECT * FROM delivery_report.delivery_report WHERE ad_id=? AND scope_id=? AND delivery_date<=? "
                      "ORDER BY delivery_id", (ad_id, scope_id, as_of))

    def delivery(self, delivery_id: str, as_of: str) -> dict | None:
        r = self.q("SELECT * FROM delivery_report.delivery_report WHERE delivery_id=? AND delivery_date<=?", (delivery_id, as_of))
        return r[0] if r else None

    def outcome_history(self, delivery_ids: list[str], as_of: str, event: str | None = None) -> list[dict]:
        if not delivery_ids:
            return []
        ph = ",".join("?" * len(delivery_ids))
        sql = f"SELECT * FROM outcome_reports.outcome_reports WHERE delivery_id IN ({ph}) AND reported_on<=?"
        args = [*delivery_ids, as_of]
        if event:
            sql += " AND event=?"
            args.append(event)
        return self.q(sql + " ORDER BY delivery_id, event, reported_on", tuple(args))

    def secondary_history(self, delivery_ids: list[str], as_of: str, metric: str | None = None) -> list[dict]:
        if not delivery_ids:
            return []
        ph = ",".join("?" * len(delivery_ids))
        sql = f"SELECT * FROM secondary_reports.secondary_reports WHERE delivery_id IN ({ph}) AND reported_on<=?"
        args = [*delivery_ids, as_of]
        if metric:
            sql += " AND metric=?"
            args.append(metric)
        return self.q(sql + " ORDER BY delivery_id, metric, reported_on", tuple(args))

    def limits(self, scope_ids: list[str], as_of: str) -> list[dict]:
        if not scope_ids:
            return []
        ph = ",".join("?" * len(scope_ids))
        return self.q(f"SELECT * FROM ad_limits.ad_limits WHERE scope_id IN ({ph}) AND reported_on<=? "
                      "ORDER BY scope_id, ad_id, reported_on, limit_id", (*scope_ids, as_of))

    def comparisons_for(self, delivery_ids: list[str], as_of: str) -> list[str]:
        if not delivery_ids:
            return []
        ph = ",".join("?" * len(delivery_ids))
        return [r["comparison_id"] for r in self.q(
            f"SELECT DISTINCT comparison_id FROM ab_tests.ab_tests WHERE delivery_id IN ({ph}) AND reported_on<=? "
            "ORDER BY comparison_id", (*delivery_ids, as_of))]

    def comparison(self, comparison_id: str, as_of: str) -> list[dict]:
        return self.q("SELECT * FROM ab_tests.ab_tests WHERE comparison_id=? AND reported_on<=? ORDER BY arm_id, delivery_id",
                      (comparison_id, as_of))

    def segments(self, delivery_ids: list[str], as_of: str) -> list[dict]:
        if not delivery_ids:
            return []
        ph = ",".join("?" * len(delivery_ids))
        return self.q(f"SELECT * FROM video_segment_metrics.video_segment_metrics WHERE delivery_id IN ({ph}) AND reported_on<=? "
                      "ORDER BY delivery_id, segment_start_ms", (*delivery_ids, as_of))

    def peer_deliveries(self, campaign_id: str, as_of: str) -> list[dict]:
        """Peer ads related to this campaign and their deliveries into peer scopes (case_id IS NULL)."""
        return self.q("SELECT d.*, s.country, s.region, s.audience, s.platform, s.channel, s.device, s.os, s.language, s.age_band "
                      "FROM delivery_report.delivery_report d JOIN ads.ads a ON a.ad_id=d.ad_id "
                      "JOIN case_scopes.case_scopes s ON s.scope_id=d.scope_id "
                      "WHERE a.campaign_id=? AND a.ad_source='peer' AND s.case_id IS NULL AND d.delivery_date<=? "
                      "ORDER BY d.delivery_id", (campaign_id, as_of))

    def media_path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root not in p.parents:
            raise ValueError(f"media path escapes the dataset: {rel}")
        return p

    # -- source-id resolution (used by verification) ---------------------------------------------
    PREFIX_TABLE = {
        "outcome-report_": ("outcome_reports.outcome_reports", "report_id"),
        "secondary-report_": ("secondary_reports.secondary_reports", "report_id"),
        "ad-limit_": ("ad_limits.ad_limits", "limit_id"),
        "ab-test_": ("ab_tests.ab_tests", "comparison_id"),
        "video-segment_": ("video_segment_metrics.video_segment_metrics", "segment_report_id"),
        "delivery_": ("delivery_report.delivery_report", "delivery_id"),
        "scope_": ("case_scopes.case_scopes", "scope_id"),
        "ad_": ("ads.ads", "ad_id"),
    }

    def resolve(self, source_id: str) -> list[dict]:
        for prefix, (table, col) in self.PREFIX_TABLE.items():
            if source_id.startswith(prefix):
                return self.q(f"SELECT * FROM {table} WHERE {col}=?", (source_id,))
        return []
