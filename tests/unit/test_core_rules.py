import pytest
import yaml

from dataforge.core.grounding import check_grounding
from dataforge.core.ingest import Table
from dataforge.core.joinplan import check_join, plan_unified, unified_sql
from dataforge.core.kpi import UCol, generate_candidates, rank_candidates
from dataforge.core.policy import is_pii_column, mask_value, redact_text
from dataforge.core.relationships import Link
from dataforge.core.thresholds import Thresholds
from dataforge.core.validation import ValidationError, finite_number, recover_json, validate_kpi_selection, validate_table


# ---- validation: fail closed -------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True, "5", None, 1e19])
def test_finite_number_rejects(bad):
    with pytest.raises(ValidationError):
        finite_number(bad)


def test_finite_number_accepts_and_bounds():
    assert finite_number(3) == 3.0
    with pytest.raises(ValidationError):
        finite_number(11, 0, 10)


def test_kpi_selection_validation():
    ok = {"selected": ["a", "b"], "rationale": "x"}
    assert validate_kpi_selection(ok, {"a", "b", "c"}, 5)[0] == ["a", "b"]
    for bad in ({"selected": ["zzz"]}, {"selected": []}, {"selected": ["a", "a"]}, {"selected": "a"}, [], {"selected": ["a", "b"], "rationale": 3}):
        with pytest.raises(ValidationError):
            validate_kpi_selection(bad, {"a", "b"}, 5)
    with pytest.raises(ValidationError):
        validate_kpi_selection({"selected": ["a", "b", "c"]}, {"a", "b", "c"}, 2)


def test_recover_json_three_stages():
    assert recover_json('{"a": 1}') == {"a": 1}
    assert recover_json('Sure!\n```json\n{"a": 2}\n```') == {"a": 2}
    assert recover_json('here you go: {"a": 3} thanks') == {"a": 3}
    with pytest.raises(ValidationError):
        recover_json("no json here")


def test_validate_table_limits():
    t = Table("t", ["a"], [{"a": 1}])
    validate_table(t, 10)
    for bad in (Table("t", [], [{"a": 1}]), Table("t", ["a", "a"], [{"a": 1}]), Table("t", ["a"], []), Table("t", ["a"], [{"a": 1}] * 3)):
        with pytest.raises(ValidationError):
            validate_table(bad, 2)


# ---- thresholds ------------------------------------------------------------------------------------------------------
def test_thresholds_reject_bad_config():
    base = yaml.safe_load(open("configs/thresholds.yaml"))
    Thresholds.from_mapping(base)
    for mutate in (lambda m: m["scoring"].update(w_name=0.9), lambda m: m["scoring"].update(accept=0.4),
                   lambda m: m["validation"].update(max_fanout=0.5), lambda m: m["scoring"].update(accept=float("nan")),
                   lambda m: m.pop("kpi")):
        m = yaml.safe_load(open("configs/thresholds.yaml"))
        mutate(m)
        with pytest.raises(ValueError):
            Thresholds.from_mapping(m)


# ---- join checks and planning ----------------------------------------------------------------------------------------
def test_check_join_clean_fanout_and_orphans(th):
    clean = check_join(["a", "b", "a"], ["a", "b", "c"], th)
    assert clean.ok and clean.orphan_rate == 0 and clean.fanout_ratio == 1.0
    fan = check_join(["a", "b"], ["a", "a", "b"], th)
    assert not fan.fanout_ok and fan.fanout_ratio == 1.5
    orph = check_join(["a", "x", "y", "z"], ["a"], th)
    assert not orph.orphan_ok and orph.orphan_rate == 0.75
    assert not check_join([None, ""], ["a"], th).ok


def test_normalised_keys_join_cleanly(th):
    assert check_join([" C-0042 ", "c-7"], ["C-42", "C-0007"], th).orphan_rate == 0


def _link(c, cc, p, pc, score=0.9):
    return Link(f"{c}.{cc}->{p}.{pc}", c, cc, p, pc, 1, 1, 1, 1, 1, score, "accept", "scored")


def test_plan_unified_picks_finest_grain_root_and_follows_chains():
    plan = plan_unified({"items": 300, "orders": 100, "customers": 20, "ships": 80},
                        [_link("items", "o", "orders", "id"), _link("orders", "c", "customers", "id"), _link("ships", "o", "orders", "id")])
    assert plan.root in ("items", "ships")
    assert {s.parent_table for s in plan.steps} >= {"orders", "customers"}


def test_unified_sql_is_safe_with_hostile_identifiers():
    """Execute the generated SQL against real tables with hostile names: it must run and drop nothing."""
    from dataforge.adapters.duck_engine import DuckEngine

    hostile = 'a"; DROP TABLE victim;--'
    plan = plan_unified({hostile: 3, "b": 3}, [_link(hostile, "k", "b", "k")])
    sql, _ = unified_sql(plan, {hostile: ['c"1', "k"], "b": ["k"]})
    eng = DuckEngine()
    eng.load_table("victim", ["x"], ["int"], [(1,)])
    eng.load_table(hostile, ['c"1', "k", "k__k"], ["int", "string", "string"], [(1, "a", "a"), (2, "b", "b"), (3, "z", "z")])
    eng.load_table("b", ["k", "k__k"], ["string", "string"], [("a", "a"), ("b", "b")])
    cols, rows = eng.query(sql)
    assert len(rows) == 3 and eng.scalar("SELECT COUNT(*) FROM victim") == 1


# ---- grounding ----------------------------------------------------------------------------------------------------------
def test_grounding_accepts_formatted_numbers_and_rejects_invented_ones():
    allowed = [1234567.0, 0.125, 4321.0]
    ok = check_grounding("Revenue was $1.2M, up 12.5% (2025-03) across 4,321 rows; top 3 cities.", allowed)
    assert ok.fraction == 1.0
    bad = check_grounding("Revenue was 9,999 and grew 40%.", allowed)
    assert bad.fraction == 0.0 and len(bad.ungrounded) == 2


def test_grounding_ignores_identifiers_and_dates():
    assert check_grounding("Order ORD-1042 on 2025-03-04", []).total == 0


# ---- policy -----------------------------------------------------------------------------------------------------------
def test_policy_masks_and_detects():
    assert mask_value("ann@example.com").endswith("@example.com") and mask_value("ann@example.com")[1] == "*"
    assert "ann@example.com" not in redact_text("mail ann@example.com or call +91 98765 43210, card 4111111111111111")
    assert is_pii_column("Email", []) and is_pii_column("x", ["a@b.co", "c@d.io"]) and not is_pii_column("city", ["Pune"])


# ---- KPI generation ----------------------------------------------------------------------------------------------------
def _cols():
    return [UCol("items__qty", "items", "qty", "int", "measure", 5), UCol("items__unit_price", "items", "unit_price", "float", "measure", 90),
            UCol("products__list_price", "products", "list_price", "float", "measure", 50), UCol("products__category", "products", "category", "string", "dimension", 8),
            UCol("orders__order_date", "orders", "order_date", "date", "time", 100), UCol("customers__customer_id", "customers", "customer_id", "int", "id", 50, False, True)]


def test_kpis_sum_only_root_measures_and_derive_revenue():
    cands, main = generate_candidates("unified", _cols(), "items", 8)
    ids = {c.id for c in cands}
    assert "revenue_total" in ids and "sum_products_list_price" not in ids and "avg_products_list_price" in ids
    assert main.title == "Revenue" and main.dim_alias == "products__category" and main.time_alias == "orders__order_date"
    assert "distinct_customers" in ids


def test_kpi_sql_never_contains_unquoted_user_names():
    hostile = [UCol('t__a"b', "t", 'a"b', "float", "measure", 9)]
    cands, _ = generate_candidates("unified", hostile, "t", 5)
    assert all('"a""b"' in c.sql or c.sql.startswith("SELECT COUNT(*)") or "t__a\"\"b" in c.sql for c in cands)


def test_persona_and_goal_change_ranking(th):
    cands, _ = generate_candidates("unified", _cols(), "items", 8)
    exec_first = rank_candidates(cands, dict(th.personas["executive"]), set())[0]
    goal_first = rank_candidates(cands, dict(th.personas["operations"]), {"category"})[0]
    assert exec_first.id and goal_first.id and exec_first.id != goal_first.id
