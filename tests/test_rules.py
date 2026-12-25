import pytest
from scoring.rules import safe_eval, load_rules, apply_rules


def test_safe_eval_arithmetic_and_comparison():
    assert safe_eval("200 <= x <= 5000", {"x": 800}) is True
    assert safe_eval("200 <= x <= 5000", {"x": 50}) is False


def test_safe_eval_in_operator():
    assert safe_eval("industry in ['SaaS', 'Fintech']", {"industry": "SaaS"}) is True
    assert safe_eval("industry in ['SaaS']", {"industry": "Food"}) is False


def test_safe_eval_any_helper():
    assert safe_eval(
        "any(t in (title or '') for t in ['VP', 'Director'])",
        {"title": "Director of Sales"},
    ) is True


def test_safe_eval_blocks_attribute_access():
    with pytest.raises(ValueError):
        safe_eval("x.__class__", {"x": 1})


@pytest.mark.parametrize("expr", ["title.lower()", "True or unknown()", "x ** 2", "x >"])
def test_invalid_condition_rejected_at_load(tmp_path, expr):
    path = tmp_path / "rules.yaml"
    path.write_text(f'rules:\n  - name: broken\n    when: "{expr}"\n')
    with pytest.raises(ValueError, match="broken"):
        load_rules(path)


def test_malformed_input_reports_the_affected_rule():
    with pytest.raises(ValueError, match="company_size_fit"):
        apply_rules({"employee_count": "many"}, load_rules("rules.yaml"))


def test_guarded_expression_skips_missing_values():
    assert safe_eval("size is not None and size > 10", {}) is False
    assert safe_eval("size is None or size > 10", {}) is True


@pytest.mark.parametrize("title, expected", [("Director of SALES", True), (None, False)])
def test_department_matches_normalized_title_without_mutating_input(title, expected):
    lead = {"title": title, "title_lower": "sales"}
    signals = apply_rules(lead, load_rules("rules.yaml"))
    assert any(s.name == "department_fit" for s in signals) is expected
    assert lead == {"title": title, "title_lower": "sales"}


def test_load_and_apply(tmp_path):
    yaml = tmp_path / "r.yaml"
    yaml.write_text("""
rules:
  - name: small_co
    when: "employee_count < 50"
    weight: -10
    reason: "only {employee_count} employees"
llm: {enabled: false}
tiers: {A: 70, B: 50}
""")
    rs = load_rules(yaml)
    sigs = apply_rules({"employee_count": 8}, rs)
    assert len(sigs) == 1
    assert sigs[0].weight == -10
    assert "8 employees" in sigs[0].reason
