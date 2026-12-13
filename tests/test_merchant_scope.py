"""Merchant seller-scope fixes for section 8 review."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from ecommerce_ops_agent.api import app
from ecommerce_ops_agent.config import get_settings
from ecommerce_ops_agent.db import connect_app
from ecommerce_ops_agent.execution.executor import ExecutionRejected, execute_approved_ticket
from ecommerce_ops_agent.execution.tickets import get_ticket

client = TestClient(app)
A = "scope-merchant-A"
B = "scope-merchant-B"


@pytest.fixture(autouse=True)
def _clear():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _db():
    if not get_settings().database_url:
        pytest.skip("DATABASE_URL not configured")


def _insert(action_type, payload, status="pending_approval"):
    with connect_app() as conn:
        row = conn.execute(
            """
            INSERT INTO merchant.execution_tickets(action_type, payload, status, analysis_id, basis_summary, expires_at)
            VALUES (%s, %s::jsonb, %s, 'scope-test', 'scope test', NOW() + INTERVAL '7 days')
            RETURNING id
            """,
            (action_type, json.dumps(payload, ensure_ascii=False), status),
        ).fetchone()
        conn.commit()
        return int(row["id"])


def _counts():
    with connect_app() as conn:
        return {
            t: conn.execute(f"SELECT COUNT(*) AS c FROM merchant.{t}").fetchone()["c"]
            for t in ["followups", "price_plans", "title_drafts", "action_items"]
        }


def _status(tid):
    return get_ticket(tid)["status"]


def test_merchant_reject_other_seller_refused_and_stays_pending():
    _db()
    tid = _insert("price_plan", {"product_id": "p-scope", "seller_id": B, "proposed_price": 9.9})
    before = _counts()
    res = client.post(f"/tickets/{tid}/decision", json={"decision": "reject", "role": "merchant", "seller_id": A})
    assert res.status_code == 403
    assert res.json()["detail"] == "seller_scope_mismatch"
    assert _status(tid) == "pending_approval"
    assert _counts() == before


def test_merchant_read_other_seller_hides_payload():
    _db()
    tid = _insert("title_draft", {"product_id": "p-scope", "seller_id": B, "draft_text": "secret draft B"})
    res = client.get(f"/tickets/{tid}", params={"role": "merchant", "seller_id": A})
    assert res.status_code == 403
    assert "secret draft B" not in res.text
    assert "payload" not in res.json()
    own = client.get(f"/tickets/{tid}", params={"role": "merchant", "seller_id": B})
    assert own.status_code == 200 and own.json()["payload"]["draft_text"] == "secret draft B"
    ops = client.get(f"/tickets/{tid}", params={"role": "ops"})
    assert ops.status_code == 200 and ops.json()["id"] == tid
    missing = client.get(f"/tickets/{tid}", params={"role": "merchant"})
    assert missing.status_code == 400


def test_merchant_approve_sellerless_followup_and_action_item_binds_seller():
    _db()
    t1 = _insert("mark_followup", {"object_type": "order", "object_id": "scope-noseller", "reason_summary": "x"})
    t2 = _insert("action_item", {"body": "scope noseller action", "role": "merchant"})
    r1 = client.post(f"/tickets/{t1}/decision", json={"decision": "approve", "role": "merchant", "seller_id": A})
    r2 = client.post(f"/tickets/{t2}/decision", json={"decision": "approve", "role": "merchant", "seller_id": A})
    assert r1.status_code == 200 and r1.json()["ticket"]["status"] == "executed"
    assert r2.status_code == 200 and r2.json()["ticket"]["status"] == "executed"
    with connect_app() as conn:
        f = conn.execute("SELECT seller_id FROM merchant.followups WHERE id = %s", (r1.json()["execution_result"]["written"]["id"],)).fetchone()
        a = conn.execute("SELECT seller_id FROM merchant.action_items WHERE id = %s", (r2.json()["execution_result"]["written"]["id"],)).fetchone()
        nulls = conn.execute("SELECT COUNT(*) AS c FROM merchant.followups WHERE object_id = 'scope-noseller' AND seller_id IS NULL").fetchone()["c"]
    assert f["seller_id"] == A
    assert a["seller_id"] == A
    assert nulls == 0


def test_direct_executor_merchant_sellerless_binds_and_other_seller_refused():
    _db()
    t1 = _insert("action_item", {"body": "direct sellerless"}, status="approved")
    rec = execute_approved_ticket(t1, actor_role="merchant", actor_seller_id=A)
    with connect_app() as conn:
        a = conn.execute("SELECT seller_id FROM merchant.action_items WHERE id = %s", (rec["written"]["id"],)).fetchone()
    assert a["seller_id"] == A

    t2 = _insert("mark_followup", {"object_type": "order", "object_id": "direct-B", "reason_summary": "x", "seller_id": B}, status="approved")
    before = _counts()
    with pytest.raises(ExecutionRejected) as ei:
        execute_approved_ticket(t2, actor_role="merchant", actor_seller_id=A)
    assert ei.value.reason == "seller_scope_mismatch"
    assert _counts() == before


def test_merchant_own_scope_and_ops_still_work():
    _db()
    own_reject = _insert("price_plan", {"product_id": "p-own", "seller_id": A, "proposed_price": 5})
    r = client.post(f"/tickets/{own_reject}/decision", json={"decision": "reject", "role": "merchant", "seller_id": A})
    assert r.status_code == 200 and r.json()["ticket"]["status"] == "rejected"

    own_approve = _insert("price_plan", {"product_id": "p-own", "seller_id": A, "proposed_price": 6})
    r = client.post(f"/tickets/{own_approve}/decision", json={"decision": "approve", "role": "merchant", "seller_id": A})
    assert r.status_code == 200 and r.json()["ticket"]["status"] == "executed"

    ops_reject = _insert("price_plan", {"product_id": "p-b", "seller_id": B, "proposed_price": 7})
    r = client.post(f"/tickets/{ops_reject}/decision", json={"decision": "reject", "role": "ops"})
    assert r.status_code == 200 and r.json()["ticket"]["status"] == "rejected"

    ops_approve = _insert("action_item", {"body": "ops sellerless"})
    r = client.post(f"/tickets/{ops_approve}/decision", json={"decision": "approve", "role": "ops"})
    assert r.status_code == 200 and r.json()["ticket"]["status"] == "executed"
