from pathlib import Path

from ecommerce_ops_agent.metrics.loader import load_forbidden_terms, load_metric_catalog

ROOT = Path(__file__).resolve().parents[1]


def test_catalog_loads_and_required_fields():
    cat = load_metric_catalog(ROOT / "config" / "metrics.yaml")
    assert cat.version
    assert cat.default_time_field == "order_purchase_timestamp"
    assert cat.currency == "BRL"
    required = [
        "gmv",
        "gmv_with_freight",
        "freight",
        "units_sold",
        "order_count",
        "aov",
        "unit_price",
        "customer_count",
    ]
    for mid in required:
        m = cat.get(mid)
        assert m.name
        assert m.definition
        assert m.formula
        assert m.grain
        assert m.time_field
        assert m.unit
        assert isinstance(m.derived, bool)
        assert isinstance(m.synonyms, list)
        assert isinstance(m.default_filters, list)
        assert isinstance(m.caveats, list)


def test_gmv_excludes_freight_by_default():
    cat = load_metric_catalog(ROOT / "config" / "metrics.yaml")
    gmv = cat.get("gmv")
    assert "freight" not in gmv.formula.lower() or "price + freight" not in gmv.formula.lower()
    assert gmv.formula.replace(" ", "").upper() == "SUM(PRICE)" or "SUM(price)" in gmv.formula
    assert any("不含运费" in c or "不含运费" in gmv.definition for c in (gmv.caveats + [gmv.definition]))


def test_aov_default_formula():
    cat = load_metric_catalog(ROOT / "config" / "metrics.yaml")
    aov = cat.get("aov")
    assert "gmv_with_freight" in aov.formula
    assert "order_count" in aov.formula
    assert any("含运费成交额" in c for c in aov.caveats + [aov.definition])


def test_unit_price_formula():
    cat = load_metric_catalog(ROOT / "config" / "metrics.yaml")
    up = cat.get("unit_price")
    assert "gmv" in up.formula
    assert "units_sold" in up.formula


def test_customer_count_uses_unique_id():
    cat = load_metric_catalog(ROOT / "config" / "metrics.yaml")
    m = cat.get("customer_count")
    assert "customer_unique_id" in m.formula
    assert "customer_id" not in m.formula.replace("customer_unique_id", "")


def test_forbidden_terms_load():
    data = load_forbidden_terms(ROOT / "config" / "forbidden_terms.yaml")
    assert "流量" in data["forbidden_terms"] or "流量" in data["forbidden_dimensions"]
    assert any("退款" in n for n in data.get("notes", []))
