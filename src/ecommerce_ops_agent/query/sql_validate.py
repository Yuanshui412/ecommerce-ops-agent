"""sqlglot-based pre-execution SQL validation for query views only."""

from __future__ import annotations

from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

ALLOWED_VIEWS = {
    "v_order_items",
    "v_orders",
    "v_order_reviews",
    "v_payments",
    # schema-qualified forms
    "olist.v_order_items",
    "olist.v_orders",
    "olist.v_order_reviews",
    "olist.v_payments",
}

WRITE_TYPES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.TruncateTable,
    exp.Command,
)


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    normalized_sql: str | None = None


def _table_name(t: exp.Table) -> str:
    name = t.name
    db = t.db
    if db:
        return f"{db}.{name}".lower()
    return name.lower()


def _has_seller_filter(node: exp.Expression, seller_id: str) -> bool:
    """Require a predicate that constrains seller_id to the given value."""
    target = seller_id
    for eq in node.find_all(exp.EQ):
        left, right = eq.left, eq.right
        cols = []
        lits = []
        for side in (left, right):
            if isinstance(side, exp.Column) and side.name.lower() == "seller_id":
                cols.append(side)
            if isinstance(side, exp.Literal):
                lits.append(side)
            if isinstance(side, exp.Placeholder):
                # parameterized — accept if paired with seller_id column
                lits.append(side)
        if cols and lits:
            for lit in lits:
                if isinstance(lit, exp.Literal) and lit.this is not None:
                    if str(lit.this).strip("'") == target:
                        return True
                else:
                    # placeholder / bind — treat as present when merchant path injects params
                    return True
    # also accept WHERE seller_id IN ('x')
    for inn in node.find_all(exp.In):
        if isinstance(inn.this, exp.Column) and inn.this.name.lower() == "seller_id":
            for lit in inn.expressions:
                if isinstance(lit, exp.Literal) and str(lit.this).strip("'") == target:
                    return True
    return False


def _seller_filter_widened_by_or(node: exp.Expression) -> bool:
    """True when an OR can admit rows outside the seller_id equality."""
    return any(True for _ in node.find_all(exp.Or))


SELLER_VIEWS = {"v_order_items", "v_orders"}



def _is_constant_seller_projection(projection: exp.Expression) -> bool:
    alias = (projection.alias_or_name or "").lower()
    if alias != "seller_id":
        return False
    inner = projection.this if isinstance(projection, exp.Alias) else projection
    if isinstance(inner, exp.Column) and inner.name.lower() == "seller_id":
        return False
    return True


def merchant_seller_projection_is_constant(sql: str) -> bool:
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except sqlglot.errors.ParseError:
        return False
    if not isinstance(tree, exp.Select):
        return False
    return any(_is_constant_seller_projection(p) for p in tree.expressions)


def ensure_merchant_seller_column(sql: str, *, role: str, seller_id: str | None) -> str:
    """Make a merchant SELECT expose the real seller_id column.

    Does not invent a constant seller_id. If the query cannot expose the column
    from a view that has seller_id, the SQL is returned unchanged and the result
    check still fails when the column is missing.
    """
    if role != "merchant" or not seller_id or not sql:
        return sql
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except sqlglot.errors.ParseError:
        return sql
    if not isinstance(tree, exp.Select):
        return sql

    for projection in tree.expressions:
        alias = projection.alias_or_name.lower() if projection.alias_or_name else ""
        if alias == "seller_id":
            return sql
        if isinstance(projection, exp.Column) and projection.name.lower() == "seller_id":
            return sql

    source = None
    for table in tree.find_all(exp.Table):
        if table.name.lower() in SELLER_VIEWS:
            source = table
            break
    if source is None:
        return sql

    qualifier = source.alias_or_name
    seller_col = exp.column("seller_id", table=qualifier)
    tree = tree.select(seller_col, append=True, copy=True)

    grouped = tree.args.get("group")
    has_agg = any(tree.find_all(exp.AggFunc))
    if grouped is not None:
        tree = tree.group_by(seller_col.copy(), append=True, copy=False)
    elif has_agg:
        tree = tree.group_by(seller_col.copy(), copy=False)
    return tree.sql(dialect="postgres")


def validate_sql(
    sql: str,
    *,
    role: str,
    seller_id: str | None = None,
    default_limit: int = 200,
    inject_limit: bool = True,
) -> ValidationResult:
    errors: list[str] = []
    text = (sql or "").strip().rstrip(";")
    if not text:
        return ValidationResult(ok=False, errors=["empty SQL"])

    # Reject multiple statements early
    if ";" in text:
        return ValidationResult(ok=False, errors=["multiple statements are not allowed"])

    try:
        expressions = sqlglot.parse(text, read="postgres")
    except sqlglot.errors.ParseError as e:
        return ValidationResult(ok=False, errors=[f"parse error: {e}"])

    if len(expressions) != 1 or expressions[0] is None:
        return ValidationResult(ok=False, errors=["exactly one SQL statement required"])

    tree = expressions[0]
    if not isinstance(tree, exp.Select) and not (
        isinstance(tree, exp.With) and isinstance(tree.this, exp.Select)
    ):
        # WITH ... SELECT is ok via With; Union of selects:
        if isinstance(tree, exp.Union):
            pass
        else:
            return ValidationResult(ok=False, errors=["only SELECT (optionally WITH) is allowed"])

    for w in tree.find_all(WRITE_TYPES):
        errors.append(f"write/DDL construct not allowed: {type(w).__name__}")

    tables: list[str] = []
    for t in tree.find_all(exp.Table):
        tn = _table_name(t)
        # skip CTE names
        tables.append(tn)

    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for tn in tables:
        base = tn.split(".")[-1]
        if base in cte_names or tn in cte_names:
            continue
        if tn not in ALLOWED_VIEWS and f"olist.{base}" not in ALLOWED_VIEWS and base not in {
            "v_order_items",
            "v_orders",
            "v_order_reviews",
            "v_payments",
        }:
            errors.append(f"table/view not in whitelist: {tn}")

    if role == "merchant" and any(_is_constant_seller_projection(p) for p in getattr(tree, "expressions", []) or []):
        errors.append("merchant seller_id output must be the real seller_id column, not a constant")

    if role == "merchant" and seller_id and _seller_filter_widened_by_or(tree):
        errors.append("merchant seller filter is widened by OR")
    if role == "merchant":
        if not seller_id:
            errors.append("merchant role requires seller_id")
        elif not _has_seller_filter(tree, seller_id):
            errors.append("merchant query must filter by seller_id")

    # LIMIT presence
    has_limit = any(True for _ in tree.find_all(exp.Limit))
    normalized = tree.sql(dialect="postgres")
    if inject_limit and not has_limit:
        normalized = f"{normalized.rstrip(';')} LIMIT {int(default_limit)}"

    ok = not errors
    return ValidationResult(
        ok=ok,
        errors=errors,
        tables=sorted(set(tables)),
        normalized_sql=normalized if ok else None,
    )
