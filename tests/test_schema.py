import config
from src import policy, schema
from src.mock import make_mock_policy_table


def test_mock_table_matches_schema():
    schema.validate_policy_table(make_mock_policy_table())


def test_baseline_table_matches_schema():
    base = policy.build_baseline_table(make_mock_policy_table())
    schema.validate_policy_table(base)
    assert (base["policy"] == "EOQ").all()


def test_eoq_formula():
    # base paper Table 9, Product A: D=12000, S=40, H=2.0 -> Q* = 693
    assert round(policy.eoq(12000, 40, 2.0)) == 693


def test_every_group_has_policy():
    assert set(config.GROUP_POLICY.values()) <= set(schema.POLICIES)
