"""Section 8 approval gate + local merchant execution tests."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from ecommerce_ops_agent.analysis.suggestions import create_pending_ticket, validate_action_payload
from ecommerce_ops_agent.api import app
from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.execution.executor import (
    ExecutionRejected,
    execute_approved_ticket,
    is_ticket_expired,
)
from ecommerce_ops_agent.execution.tickets import TicketDecisionError, decide_ticket, get_ticket

client = TestClient(app)

OLIST_TABLES = [
    "orders",
    "order_items",
    "order_payments",
    "order_reviews",
    "products",
    "customers",
    "sellers",
    "product_category_name_translation",
]


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _require_db():
    s = get_settings()
    if not s.database_url:
        pytest.skip("DATABASE_URL not configured")
    return s


def _counts(conn):
    out = {}
    for t in ["followups", "price_plans", "title_drafts", "action_items", "execution_tickets"]:
        out[t] = conn.execute(f"SELECT COUNT(*) AS c FROM merchant.{t}").fetchone()["c"]
    out["execution_traces"] = conn.execute(
        "SELECT COUNT(*) AS c FROM agent_ops.execution_traces"
    ).fetchone()["c"]
    return out


def _olist_snapshot(conn):
    snap = {}
    for t in OLIST_TABLES:
        n = conn.execute(f"SELECT COUNT(*) AS c FROM olist.{t}").fetchone()["c"]
        # content fingerprint: count + checksum of ctid-ordered first/last id-ish proxy via md5 of row count and xmin aggregate
        h = conn.execute(
            f"SELECT md5(string_agg(md5(t::text), ',' ORDER BY t::text)) AS h FROM (SELECT * FROM olist.{t} LIMIT 5000) t"
        ).fetchone()["h"]
        snap[t] = {"count": n, "sample_hash": h}
    return snap


def _insert_ticket(conn, action_type: str, payload: dict, *, expires_at=None, analysis_id="test-analysis"):
    if expires_at is None:
        expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    row = conn.execute(
        """
        INSERT INTO merchant.execution_tickets (
          action_type, payload, status, analysis_id, basis_summary, expires_at
        ) VALUES (
          %s, %s::jsonb, 'pending_approval', %s, %s, %s
        )
        RETURNING id
        """,
        (
            action_type,
            json.dumps(payload, ensure_ascii=False),
            analysis_id,
            f"test basis for {action_type}",
            expires_at,
        ),
    ).fetchone()
    conn.commit()
    return int(row["id"])


def test_validate_payload_whitelist():
    validate_action_payload(
        "mark_followup",
        {"object_type": "order", "object_id": "o1", "reason_summary": "delay"},
    )
    validate_action_payload(
        "price_plan",
        {"product_id": "p1", "seller_id": "s1", "proposed_price": 12.5},
    )
    validate_action_payload(
        "title_draft",
        {"product_id": "p1", "seller_id": "s1", "draft_text": "本地新标题草稿"},
    )
    validate_action_payload("action_item", {"body": "跟进延迟订单", "role": "ops"})
    with pytest.raises(ValueError):
        validate_action_payload("restock", {"sku": "x"})
    with pytest.raises(Exception):
        validate_action_payload("price_plan", {"product_id": "p1", "seller_id": "s1", "proposed_price": -1})


def test_expired_helper():
    now = datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc)
    assert is_ticket_expired({"expires_at": now - timedelta(seconds=1)}, now=now)
    assert not is_ticket_expired({"expires_at": now + timedelta(hours=1)}, now=now)
    assert is_ticket_expired({"expires_at": None}, now=now)


def test_reject_does_not_write_merchant_tables():
    _require_db()
    with connect_app() as conn:
        before = _counts(conn)
        tid = _insert_ticket(
            conn,
            "action_item",
            {"body": "should not write on reject", "role": "ops"},
        )
    result = decide_ticket(tid, "reject", note="nope", role="ops")
    assert result["wrote"] is False
    assert result["ticket"]["status"] == "rejected"
    with connect_app() as conn:
        after = _counts(conn)
        assert after["followups"] == before["followups"]
        assert after["price_plans"] == before["price_plans"]
        assert after["title_drafts"] == before["title_drafts"]
        assert after["action_items"] == before["action_items"]
        assert after["execution_traces"] == before["execution_traces"] + 1
        row = conn.execute(
            "SELECT decision, result FROM agent_ops.execution_traces WHERE ticket_id = %s ORDER BY id DESC LIMIT 1",
            (tid,),
        ).fetchone()
        assert row["decision"] == "reject"


def test_executor_rejects_pending_and_rejected():
    _require_db()
    with connect_app() as conn:
        before = _counts(conn)
        tid = _insert_ticket(
            conn,
            "action_item",
            {"body": "pending must not execute", "role": "ops"},
        )
    with pytest.raises(ExecutionRejected) as ei:
        execute_approved_ticket(tid)
    assert "status_not_approved" in ei.value.reason

    decide_ticket(tid, "reject", role="ops")
    with pytest.raises(ExecutionRejected) as ei2:
        execute_approved_ticket(tid)
    assert "status_not_approved" in ei2.value.reason

    with connect_app() as conn:
        after = _counts(conn)
        assert after["action_items"] == before["action_items"]


def test_executor_rejects_expired_even_if_approved():
    _require_db()
    with connect_app() as conn:
        before = _counts(conn)
        tid = _insert_ticket(
            conn,
            "action_item",
            {"body": "expired approved", "role": "ops"},
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        conn.execute(
            "UPDATE merchant.execution_tickets SET status = 'approved', decided_at = NOW() WHERE id = %s",
            (tid,),
        )
        conn.commit()
    with pytest.raises(ExecutionRejected) as ei:
        execute_approved_ticket(tid)
    assert ei.value.reason == "ticket_expired"
    with connect_app() as conn:
        after = _counts(conn)
        assert after["action_items"] == before["action_items"]


def test_executor_rejects_illegal_action_and_payload():
    _require_db()
    with connect_app() as conn:
        before = _counts(conn)
        # illegal action_type bypassing create helper
        row = conn.execute(
            """
            INSERT INTO merchant.execution_tickets (
              action_type, payload, status, analysis_id, basis_summary, expires_at
            ) VALUES (
              'restock', '{"sku":"x"}'::jsonb, 'approved', 'a', 'bad', NOW() + INTERVAL '1 day'
            ) RETURNING id
            """
        ).fetchone()
        tid_bad_action = int(row["id"])
        row2 = conn.execute(
            """
            INSERT INTO merchant.execution_tickets (
              action_type, payload, status, analysis_id, basis_summary, expires_at
            ) VALUES (
              'price_plan', '{"product_id":"p","seller_id":"s","proposed_price":-3}'::jsonb,
              'approved', 'a', 'bad', NOW() + INTERVAL '1 day'
            ) RETURNING id
            """
        ).fetchone()
        tid_bad_payload = int(row2["id"])
        conn.commit()

    with pytest.raises(ExecutionRejected) as e1:
        execute_approved_ticket(tid_bad_action)
    assert "action_type_not_allowed" in e1.value.reason
    with pytest.raises(ExecutionRejected) as e2:
        execute_approved_ticket(tid_bad_payload)
    assert "payload_schema" in e2.value.reason

    with connect_app() as conn:
        after = _counts(conn)
        assert after["price_plans"] == before["price_plans"]
        assert after["followups"] == before["followups"]


def test_approve_four_action_types_writes_and_traces_olist_unchanged():
    _require_db()
    with connect_app() as conn:
        before = _counts(conn)
        olist_before = _olist_snapshot(conn)
        # seed a fake analysis_traces row so related_trace_ids can link
        conn.execute(
            """
            INSERT INTO agent_ops.analysis_traces (
              analysis_id, question, query_trace_ids, findings, suggestions,
              blocked_ungrounded, status
            ) VALUES (
              'section8-analysis', 'test', '["qt-section8"]'::jsonb, '[]'::jsonb, '[]'::jsonb,
              false, 'ok'
            )
            ON CONFLICT (analysis_id) DO UPDATE SET query_trace_ids = EXCLUDED.query_trace_ids
            """
        )
        conn.commit()
        payloads = {
            "mark_followup": {
                "object_type": "order",
                "object_id": "sec8-order-1",
                "seller_id": "seller-sec8",
                "priority": "high",
                "reason_summary": "延迟跟进",
            },
            "price_plan": {
                "product_id": "prod-sec8",
                "seller_id": "seller-sec8",
                "proposed_price": 99.5,
                "currency": "BRL",
            },
            "title_draft": {
                "product_id": "prod-sec8",
                "seller_id": "seller-sec8",
                "draft_text": "本地新建标题草稿-section8",
            },
            "action_item": {"body": "本地行动项-section8", "role": "ops", "seller_id": "seller-sec8"},
        }
        ids = {}
        for at, pl in payloads.items():
            ids[at] = _insert_ticket(conn, at, pl, analysis_id="section8-analysis")

    for at, tid in ids.items():
        result = decide_ticket(tid, "approve", note=f"ok-{at}", role="ops")
        assert result["wrote"] is True, result
        assert result["ticket"]["status"] == "executed"
        assert result["execution_result"]["written"]["table"].startswith("merchant.")
        assert "已同步平台" not in json.dumps(result, ensure_ascii=False)

    with connect_app() as conn:
        after = _counts(conn)
        assert after["followups"] == before["followups"] + 1
        assert after["price_plans"] == before["price_plans"] + 1
        assert after["title_drafts"] == before["title_drafts"] + 1
        assert after["action_items"] == before["action_items"] + 1
        # each approve: decision trace + execution trace
        assert after["execution_traces"] >= before["execution_traces"] + 8
        olist_after = _olist_snapshot(conn)
        assert olist_after == olist_before
        for tid in ids.values():
            rows = conn.execute(
                """
                SELECT decision, analysis_id, related_trace_ids
                FROM agent_ops.execution_traces WHERE ticket_id = %s
                """,
                (tid,),
            ).fetchall()
            assert rows
            assert any(r["decision"] == "approve" for r in rows)
            assert any(r["analysis_id"] == "section8-analysis" for r in rows)
            linked = False
            for r in rows:
                rel = r["related_trace_ids"]
                if isinstance(rel, str):
                    rel = json.loads(rel)
                if isinstance(rel, list) and "qt-section8" in rel:
                    linked = True
            assert linked


def test_api_decision_approve_and_reject():
    _require_db()
    with connect_app() as conn:
        before_items = conn.execute("SELECT COUNT(*) AS c FROM merchant.action_items").fetchone()["c"]
        tid_reject = _insert_ticket(
            conn, "action_item", {"body": "api reject", "role": "ops"}
        )
        tid_approve = _insert_ticket(
            conn, "action_item", {"body": "api approve", "role": "ops"}
        )

    res_r = client.post(f"/tickets/{tid_reject}/decision", json={"decision": "reject", "note": "n"})
    assert res_r.status_code == 200
    body_r = res_r.json()
    assert body_r["ticket"]["status"] == "rejected"
    assert body_r["wrote"] is False

    res_a = client.post(f"/tickets/{tid_approve}/decision", json={"decision": "approve", "role": "ops"})
    assert res_a.status_code == 200
    body_a = res_a.json()
    assert body_a["ticket"]["status"] == "executed"
    assert body_a["wrote"] is True

    with connect_app() as conn:
        after_items = conn.execute("SELECT COUNT(*) AS c FROM merchant.action_items").fetchone()["c"]
        assert after_items == before_items + 1

    # pending/rejected cannot be decided again
    res_again = client.post(f"/tickets/{tid_reject}/decision", json={"decision": "approve"})
    assert res_again.status_code == 400


def test_approve_expired_via_api_refused():
    _require_db()
    with connect_app() as conn:
        before = _counts(conn)
        tid = _insert_ticket(
            conn,
            "action_item",
            {"body": "api expired", "role": "ops"},
            expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
    res = client.post(f"/tickets/{tid}/decision", json={"decision": "approve"})
    assert res.status_code == 400
    assert res.json()["detail"] == "ticket_expired"
    with connect_app() as conn:
        after = _counts(conn)
        assert after["action_items"] == before["action_items"]
        ticket = get_ticket(tid)
        assert ticket["status"] == "pending_approval"


def test_index_html_has_approval_controls():
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "static" / "index.html").read_text(encoding="utf-8")
    assert "批准" in html and "拒绝" in html
    assert "/tickets/" in html and "/decision" in html
    assert "回执" in html
    assert "已同步淘宝" not in html and "已同步平台" not in html
    assert "动作" in html or "action_type" in html
