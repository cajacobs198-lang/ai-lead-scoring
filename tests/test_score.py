from scoring.rules import load_rules
from scoring.score import score_lead, tier_for


GOOD_LEAD = {
    "email": "sara@notion.so",
    "title": "Director of Revenue Operations",
    "industry": "Productivity Software",
    "employee_count": 800,
    "country": "US",
    "technologies": ["Salesforce"],
}

BAD_LEAD = {
    "email": "jake@tinybakery.com",
    "title": "Owner",
    "industry": "Food Service",
    "employee_count": 8,
    "country": "US",
    "technologies": [],
}


def _stub_llm(_lead):
    return {"fit": 0.9, "intent": 0.7, "fit_reason": "high fit", "intent_reason": "hiring SE"}


def test_good_lead_high_score(tmp_path):
    rs = load_rules("rules.yaml")
    out = score_lead(GOOD_LEAD, rs, classify_fn=_stub_llm)
    assert out["tier"] == "A"
    assert out["score"] >= 70
    assert any(s["name"] == "intent" for s in out["signals"])


def test_bad_lead_low_score():
    rs = load_rules("rules.yaml")
    rs.llm_enabled = False
    out = score_lead(BAD_LEAD, rs)
    assert out["tier"] in ("C", "D")


def test_score_capped_at_100():
    from scoring.rules import RuleSet
    from scoring import score as score_mod

    # Many positive rules should still cap at 100.
    rs = RuleSet(
        rules=[{"name": f"r{i}", "when": "True", "weight": 50, "reason": "x"} for i in range(10)],
        llm_enabled=False, llm_fit_weight=0, llm_intent_weight=0,
        tiers={"A": 70},
    )
    out = score_mod.score_lead({}, rs)
    assert out["score"] == 100


def test_tier_for():
    tiers = {"A": 70, "B": 50, "C": 30}
    assert tier_for(85, tiers) == "A"
    assert tier_for(60, tiers) == "B"
    assert tier_for(40, tiers) == "C"
    assert tier_for(10, tiers) == "D"


def test_same_lead_with_and_without_classifier():
    rules = load_rules("rules.yaml")
    hybrid = score_lead(GOOD_LEAD, rules, classify_fn=_stub_llm)
    rules.llm_enabled = False
    baseline = score_lead(GOOD_LEAD, rules)
    assert (baseline["score"], hybrid["score"]) == (83, 100)
    assert baseline["tier"] == hybrid["tier"] == "A"


def test_department_keeps_revenue_director_in_tier_a_without_salesforce():
    rules = load_rules("rules.yaml")
    rules.llm_enabled = False
    lead = {**GOOD_LEAD, "technologies": []}
    result = score_lead(lead, rules)
    assert (result["score"], result["tier"]) == (75, "A")
    assert {s["name"]: s["weight"] for s in result["signals"]} == {
        "company_size_fit": 20,
        "icp_industry": 15,
        "target_country": 5,
        "seniority": 25,
        "department_fit": 10,
    }

    control = score_lead({**lead, "title": "Director of Accounting"}, rules)
    assert (control["score"], control["tier"]) == (65, "B")
