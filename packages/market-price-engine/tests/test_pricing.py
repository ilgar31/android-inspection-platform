from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from market_price_engine import PricingRules, RulesService
from market_price_engine.pricing import calculate


def test_documented_formula(engine, query, sample, diagnostics, rules, at):
    market = engine.analyze(query, sample, at=at)
    profile = rules(adjustments=[{"id": "case", "groups": ["case"], "percent": "7"}])
    result = calculate(market, diagnostics(defect_ids=["case"]), profile, at=at)
    assert (result.lower, result.upper) == (11000, 15400)
    assert result.lower_explanation.before_rounding == Decimal("11098.62")
    assert result.upper_explanation.before_rounding == Decimal("15414.75")
    assert result.acceptance_allowed


@pytest.mark.parametrize("status", ["DRAFT", "TEST"])
def test_unapproved_rules(engine, query, sample, diagnostics, rules, at, status):
    result = calculate(
        engine.analyze(query, sample, at=at),
        diagnostics(),
        rules(status=status, approval_ref=None),
        at=at,
    )
    assert result.lower is None and result.upper is None
    assert result.reasons == ("RULES_NOT_APPROVED",)


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"checks": {}}, "REQUIRED_DIAGNOSTICS_MISSING"),
        ({"checks": {"battery": "UNKNOWN"}}, "REQUIRED_DIAGNOSTICS_MISSING"),
        ({"critical_blocks": ["frp"]}, "CRITICAL_ACCEPTANCE_BLOCK"),
        ({"condition": "unknown"}, "DIAGNOSTIC_CONDITION_UNKNOWN"),
        ({"defect_ids": ["unconfigured"]}, "UNCONFIGURED_DEFECT"),
    ],
)
def test_diagnostic_gates(engine, query, sample, diagnostics, at, changes, reason):
    result = engine.quote(engine.analyze(query, sample, at=at), diagnostics(**changes), at=at)
    assert result.market_price == 22100
    assert result.lower is None and reason in result.reasons


def test_missing_old_diagnostics_and_future_rules(engine, query, sample, rules, diagnostics, at):
    market = engine.analyze(query, sample, at=at)
    assert "DIAGNOSTICS_REQUIRED" in engine.quote(market, None, at=at).reasons
    result = engine.quote(market, diagnostics(measured_at=at - timedelta(days=2)), at=at)
    assert "DIAGNOSTICS_TIMESTAMP_INVALID_OR_STALE" in result.reasons
    result = calculate(market, diagnostics(), rules(effective_at=at + timedelta(days=1)), at=at)
    assert "RULES_NOT_EFFECTIVE" in result.reasons


def test_scope_precedence_and_gap(engine, query, sample, diagnostics, rules, at):
    market = engine.analyze(query, sample, at=at)
    bands = [
        {"id": "general", "buy_min_percent": "40", "buy_max_percent": "50"},
        {"id": "brand", "manufacturer": "Google", "buy_min_percent": "50", "buy_max_percent": "60"},
        {
            "id": "model",
            "manufacturer": "Google",
            "model": "Pixel 8",
            "buy_min_percent": "60",
            "buy_max_percent": "70",
        },
    ]
    result = calculate(market, diagnostics(), rules(bands=bands), at=at)
    assert result.band_id == "model" and result.lower == 13200
    bands[-1]["lower"] = "30000"
    assert (
        "NO_MATCHING_PRICE_BAND"
        in calculate(market, diagnostics(), rules(bands=bands), at=at).reasons
    )
    profile = rules(bands=[bands[-1]])
    assert profile.warnings()
    assert "NO_MATCHING_PRICE_BAND" in calculate(market, diagnostics(), profile, at=at).reasons


def test_grouped_fixed_percentage_and_grade(engine, query, sample, diagnostics, rules, at):
    market = engine.analyze(query, sample, at=at)
    profile = rules(
        bands=[{"id": "all", "buy_min_percent": "100", "buy_max_percent": "100"}],
        adjustments=[
            {"id": "screen", "groups": ["screen"], "percent": "20"},
            {"id": "crack", "groups": ["screen"], "fixed": "1000"},
            {"id": "battery", "groups": ["battery"], "fixed": "100"},
        ],
        condition_factors={"used": {"factor": "0.99", "groups": ["condition"]}},
        grade_factors={"B": {"factor": "0.9", "groups": ["grade"]}},
        rounding_step="1",
    )
    diag = diagnostics(defect_ids=["screen", "crack", "battery"], grade_groups=["screen"])
    result = calculate(market, diag, profile, at=at)
    assert (result.lower, result.upper) == (17359, 17359)
    assert result.lower_explanation.percent_applied == 21
    assert set(result.lower_explanation.suppressed_adjustments) == {"crack", "grade-factor"}
    no_coverage = calculate(market, diagnostics(), profile, at=at)
    assert "GRADE_COVERAGE_UNKNOWN" in no_coverage.reasons


def test_caps_and_floor(engine, query, sample, diagnostics, rules, at):
    market = engine.analyze(query, sample, at=at)
    profile = rules(
        adjustments=[
            {"id": "one", "groups": ["one"], "percent": "80", "fixed": "99999"},
            {"id": "two", "groups": ["two"], "percent": "80"},
        ],
        max_percent_deduction="90",
        max_fixed_deduction="1000",
        max_total_deduction_percent="50",
    )
    result = calculate(market, diagnostics(defect_ids=["one", "two"]), profile, at=at)
    explain = result.lower_explanation
    assert explain.percent_before_cap == 160 and explain.percent_applied == 90
    assert explain.fixed_applied == 1000 and explain.total_cap_applied
    assert explain.before_rounding == 5967 and result.lower == 5900


@pytest.mark.parametrize(
    "changes",
    [
        {"rounding_step": "0"},
        {"rounding_step": "-1"},
        {"max_percent_deduction": "101"},
        {"max_fixed_deduction": "-1"},
        {"approval_ref": None},
        {"condition_factors": {"used": {"factor": "1.1", "groups": ["c"]}}},
        {"bands": [{"id": "bad", "buy_min_percent": "90", "buy_max_percent": "50"}]},
        {"bands": [{"id": "bad", "buy_min_percent": "-1", "buy_max_percent": "50"}]},
        {
            "bands": [
                {"id": "bad", "model": "Pixel 8", "buy_min_percent": "1", "buy_max_percent": "50"}
            ]
        },
    ],
)
def test_invalid_coefficients(rules, changes):
    with pytest.raises(ValidationError):
        rules(**changes)


def test_overlap_boundaries_and_service(rules, tmp_path):
    bands = [
        {
            "id": "first",
            "lower": "0",
            "upper": "100",
            "buy_min_percent": "50",
            "buy_max_percent": "70",
        },
        {"id": "second", "lower": "99", "buy_min_percent": "50", "buy_max_percent": "70"},
    ]
    with pytest.raises(ValidationError):
        rules(bands=bands)
    bands[1]["lower"] = "100"
    assert rules(bands=bands).warnings() == ()
    service = RulesService(rules())
    profile = service.current().model_dump(mode="json")
    profile["version"] = "updated-test"
    service.update(profile)
    path = tmp_path / "rules.json"
    service.save(path)
    assert RulesService.load(path).current().version == "updated-test"
    profile["rounding_step"] = "0"
    with pytest.raises(ValidationError):
        service.update(profile)
    assert service.current().rounding_step == 100


def test_exact_fractional_rounding(engine, query, offer, diagnostics, rules, at):
    market = engine.analyze(query, [offer(i, price="100.01") for i in range(10)], at=at)
    result = calculate(market, diagnostics(), rules(rounding_step="0.01"), at=at)
    assert result.lower == Decimal("54.00") and result.upper == Decimal("75.00")
    assert result.lower_explanation.before_rounding == Decimal("54.0054")
    assert PricingRules.model_validate_json(rules().model_dump_json()) == rules()
