
from ecommerce_ops_agent.analysis.suggestions import strip_title_draft_placeholder_claim


def test_strip_placeholder_claim_from_title_draft_text():
    sample = (
        "针对 watches_gifts 减项类目，本地新建一条标题草稿。"
        "因 findings 未提供具体商品/卖家，payload 中 product_id、seller_id 为本地草稿占位标识，"
        "运营落地时需替换为真实商品与卖家。"
    )
    cleaned = strip_title_draft_placeholder_claim(sample)
    assert "占位" not in cleaned
    assert "标题草稿" in cleaned
