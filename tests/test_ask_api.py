import pytest
from fastapi.testclient import TestClient

from ecommerce_ops_agent.api import app
from ecommerce_ops_agent.config import get_settings

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clear_settings_cache(monkeypatch):
    monkeypatch.setenv("AGENT_LOOP_BACKEND", "stub")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_READONLY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_ask_unsupported_without_model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    res = client.post("/ask", json={"question": "店铺流量是多少？", "role": "ops"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "unsupported"
    assert body["route"] == "unsupported"


def test_ask_clarify_without_model(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    assert get_settings().llm_api_key == ""
    res = client.post("/ask", json={"question": "2018年商品销售额是多少？", "role": "ops"})
    assert res.status_code == 200
    body = res.json()
    assert body["route"] == "clarify"
    assert body["status"] == "clarify"
    assert body.get("clarification")


def test_ask_merchant_cross_seller_unsupported(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()
    res = client.post(
        "/ask",
        json={"question": "看看其他卖家的销售额", "role": "merchant", "seller_id": "sample_s1"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "unsupported"
    assert "无权查看其他卖家" in body["answer"]


def test_ask_merchant_requires_seller():
    res = client.post("/ask", json={"question": "我的销售额", "role": "merchant"})
    assert res.status_code == 400
