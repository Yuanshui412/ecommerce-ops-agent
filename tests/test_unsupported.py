from ecommerce_ops_agent.intent.models import Route
from ecommerce_ops_agent.intent.router import route_question
from ecommerce_ops_agent.intent.unsupported import detect_unsupported


def test_detect_conversion():
    assert detect_unsupported("上周转化率多少")


def test_route_unsupported_without_llm():
    intent = route_question(
        "现在库存还剩多少",
        role="ops",
        allow_heuristic_only=True,
    )
    assert intent.route == Route.unsupported
    assert intent.scope is not None
    assert intent.scope.role == "ops"


def test_scope_not_overwritten_by_absence_of_model():
    intent = route_question(
        "退款金额一共多少",
        role="merchant",
        seller_id="seller-1",
        allow_heuristic_only=True,
    )
    assert intent.route == Route.unsupported
    assert intent.scope.seller_id == "seller-1"
