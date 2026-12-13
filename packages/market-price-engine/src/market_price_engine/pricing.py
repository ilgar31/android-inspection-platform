"""Deterministic local rules, Decimal arithmetic and a GUI-neutral rules service."""

import json
import os
import tempfile
from datetime import datetime
from decimal import ROUND_FLOOR, Decimal, localcontext
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .models import (
    Condition,
    DiagnosticResult,
    Factor,
    Identifier,
    InputMoney,
    MarketSnapshot,
    Model,
    Money,
    Percent,
)
from .normalization import clean


class Adjustment(Model):
    id: Identifier
    groups: tuple[Identifier, ...] = Field(min_length=1)
    percent: Percent = Decimal(0)
    fixed: InputMoney = Decimal(0)


class FactorRule(Model):
    factor: Factor
    groups: tuple[Identifier, ...] = Field(min_length=1)


class BuyBand(Model):
    id: Identifier
    manufacturer: str | None = None
    model: str | None = None
    lower: InputMoney = Decimal(0)
    upper: InputMoney | None = None
    buy_min_percent: Percent
    buy_max_percent: Percent

    @model_validator(mode="after")
    def valid_band(self):
        if self.model and not self.manufacturer:
            raise ValueError("MODEL_REQUIRES_MANUFACTURER")
        if self.buy_min_percent > self.buy_max_percent:
            raise ValueError("REVERSED_BUY_PERCENT")
        if self.upper is not None and self.upper <= self.lower:
            raise ValueError("INVALID_PRICE_BAND")
        if any(
            value is not None and not clean(value)
            for value in (
                self.manufacturer,
                self.model,
            )
        ):
            raise ValueError("EMPTY_SELECTOR")
        return self


class PricingRules(Model):
    schema_version: Literal["pricing-rules/1"] = "pricing-rules/1"
    version: Identifier
    status: Literal["DRAFT", "TEST", "APPROVED"]
    approval_ref: Identifier | None = None
    effective_at: datetime
    bands: tuple[BuyBand, ...] = ()
    required_checks: tuple[Identifier, ...] = ()
    blocking_checks: tuple[Identifier, ...] = ()
    diagnostic_max_age_seconds: int = Field(default=86400, strict=True, gt=0)
    condition_factors: dict[Condition, FactorRule] = Field(default_factory=dict)
    grade_factors: dict[Literal["A", "B", "C", "D"], FactorRule] = Field(default_factory=dict)
    adjustments: tuple[Adjustment, ...] = ()
    max_percent_deduction: Percent = Decimal(100)
    max_fixed_deduction: InputMoney | None = None
    max_total_deduction_percent: Percent = Decimal(100)
    rounding_step: InputMoney = Field(default=Decimal(100), gt=0)

    @model_validator(mode="after")
    def coherent(self):
        if self.status == "APPROVED" and not self.approval_ref:
            raise ValueError("APPROVAL_REFERENCE_REQUIRED")
        if self.status == "APPROVED" and not self.required_checks:
            raise ValueError("REQUIRED_CHECKS_MUST_BE_CONFIGURED")
        if not set(self.blocking_checks).issubset(self.required_checks):
            raise ValueError("BLOCKING_CHECK_MUST_BE_REQUIRED")
        for values in (self.bands, self.adjustments):
            if len({x.id for x in values}) != len(values):
                raise ValueError("DUPLICATE_RULE_ID")
        if {x.id for x in self.adjustments} & {"condition-factor", "grade-factor"}:
            raise ValueError("RESERVED_RULE_ID")
        for index, left in enumerate(self.bands):
            scope = (clean(left.manufacturer or ""), clean(left.model or ""))
            for right in self.bands[index + 1 :]:
                if scope != (clean(right.manufacturer or ""), clean(right.model or "")):
                    continue
                if (left.upper is None or right.lower < left.upper) and (
                    right.upper is None or left.lower < right.upper
                ):
                    raise ValueError("OVERLAPPING_PRICE_BANDS")
        return self

    def warnings(self) -> tuple[str, ...]:
        warnings = []
        scopes = {(clean(x.manufacturer or ""), clean(x.model or "")) for x in self.bands}
        for scope in scopes:
            bands = sorted(
                (
                    x
                    for x in self.bands
                    if (clean(x.manufacturer or ""), clean(x.model or "")) == scope
                ),
                key=lambda x: x.lower,
            )
            if (
                bands[0].lower > 0
                or bands[-1].upper is not None
                or any(
                    left.upper != right.lower for left, right in zip(bands, bands[1:], strict=False)
                )
            ):
                warnings.append("PRICE_BAND_GAP:" + ":".join(scope))
        if not self.bands:
            warnings.append("NO_PRICE_BANDS")
        return tuple(sorted(warnings))


class Boundary(Model):
    base: Money
    selected_adjustments: tuple[Identifier, ...]
    suppressed_adjustments: tuple[Identifier, ...]
    percent_before_cap: Money
    percent_applied: Percent
    fixed_before_cap: Money
    fixed_applied: Money
    total_cap_applied: bool
    before_rounding: Money
    recommended: Money


class Recommendation(Model):
    schema_version: Literal["buyback-quote/1"] = "buyback-quote/1"
    market_snapshot_id: Identifier
    input_market_snapshot_id: Identifier
    market_snapshot: MarketSnapshot
    rules_snapshot: PricingRules
    evaluated_at: datetime
    diagnostic_snapshot_id: Identifier | None
    rules_version: Identifier
    rules_status: Literal["DRAFT", "TEST", "APPROVED"]
    status: Literal["READY", "BLOCKED"]
    reasons: tuple[str, ...]
    observed_median: Money | None
    market_price: Money | None
    lower: Money | None = None
    upper: Money | None = None
    band_id: Identifier | None = None
    lower_explanation: Boundary | None = None
    upper_explanation: Boundary | None = None
    acceptance_allowed: bool = False


def _select_adjustments(reference: Decimal, adjustments: list[Adjustment]):
    # One common selection at the upper base preserves lower <= upper.
    ordered = sorted(adjustments, key=lambda x: (-(reference * x.percent / 100 + x.fixed), x.id))
    selected, suppressed, groups = [], [], set()
    for adjustment in ordered:
        if groups.intersection(adjustment.groups):
            suppressed.append(adjustment.id)
        else:
            groups.update(adjustment.groups)
            selected.append(adjustment)
    return selected, suppressed


def _boundary(
    base: Decimal, selected: list[Adjustment], suppressed: list[str], rules: PricingRules
) -> Boundary:
    percent = sum((x.percent for x in selected), Decimal(0))
    fixed = sum((x.fixed for x in selected), Decimal(0))
    used_percent = min(percent, rules.max_percent_deduction)
    used_fixed = (
        fixed if rules.max_fixed_deduction is None else min(fixed, rules.max_fixed_deduction)
    )
    raw = max(Decimal(0), base * (1 - used_percent / 100) - used_fixed)
    floor = base * (1 - rules.max_total_deduction_percent / 100)
    before = max(raw, floor)
    rounded = (before / rules.rounding_step).to_integral_value(rounding=ROUND_FLOOR)
    return Boundary(
        base=base,
        selected_adjustments=tuple(x.id for x in selected),
        suppressed_adjustments=tuple(suppressed),
        percent_before_cap=percent,
        percent_applied=used_percent,
        fixed_before_cap=fixed,
        fixed_applied=used_fixed,
        total_cap_applied=raw < floor,
        before_rounding=before,
        recommended=rounded * rules.rounding_step,
    )


def calculate(
    market: MarketSnapshot,
    diagnostics: DiagnosticResult | None,
    rules: PricingRules,
    *,
    at: datetime,
) -> Recommendation:
    """Pure calculation on an evaluated market. Use Engine.quote to recheck live grants."""
    if at.utcoffset() is None:
        raise ValueError("TIMEZONE_REQUIRED")
    with localcontext() as context:
        context.prec = 50
        return _calculate(market, diagnostics, rules, at=at)


def _calculate(market, diagnostics, rules, *, at):
    reasons = []
    if market.market_price is None:
        reasons.append("NO_USABLE_MARKET_PRICE")
    if rules.status != "APPROVED":
        reasons.append("RULES_NOT_APPROVED")
    if rules.effective_at > at:
        reasons.append("RULES_NOT_EFFECTIVE")
    if diagnostics is None:
        reasons.append("DIAGNOSTICS_REQUIRED")
    else:
        if (
            diagnostics.measured_at > at
            or (at - diagnostics.measured_at).total_seconds() > rules.diagnostic_max_age_seconds
        ):
            reasons.append("DIAGNOSTICS_TIMESTAMP_INVALID_OR_STALE")
        if diagnostics.critical_blocks:
            reasons.append("CRITICAL_ACCEPTANCE_BLOCK")
        if any(diagnostics.checks.get(key) in ("FAIL", "WARNING") for key in rules.blocking_checks):
            reasons.append("CRITICAL_DIAGNOSTIC_CHECK")
        if any(
            diagnostics.checks.get(key) not in ("PASS", "FAIL", "WARNING")
            for key in rules.required_checks
        ):
            reasons.append("REQUIRED_DIAGNOSTICS_MISSING")
        if diagnostics.condition == "unknown":
            reasons.append("DIAGNOSTIC_CONDITION_UNKNOWN")
        if any(
            (
                clean(getattr(diagnostics.device, name))
                if isinstance(getattr(diagnostics.device, name), str)
                else getattr(diagnostics.device, name)
            )
            != (
                clean(getattr(market.query, name))
                if isinstance(getattr(market.query, name), str)
                else getattr(market.query, name)
            )
            for name in ("manufacturer", "model", "storage_gb", "ram_gb", "variant")
            if getattr(market.query, name) is not None
        ):
            reasons.append("DIAGNOSTIC_DEVICE_MISMATCH")
        known = {x.id for x in rules.adjustments}
        if set(diagnostics.defect_ids) - known:
            reasons.append("UNCONFIGURED_DEFECT")
        if rules.condition_factors and diagnostics.condition not in rules.condition_factors:
            reasons.append("CONDITION_FACTOR_MISSING")
        if rules.grade_factors and diagnostics.grade not in rules.grade_factors:
            reasons.append("GRADE_FACTOR_MISSING")
        if rules.grade_factors and not diagnostics.grade_groups:
            reasons.append("GRADE_COVERAGE_UNKNOWN")
    band = None
    if market.market_price is not None:
        scoped = [
            x
            for x in rules.bands
            if (
                (
                    x.manufacturer is None
                    or clean(x.manufacturer) == clean(market.query.manufacturer)
                )
                and (x.model is None or clean(x.model) == clean(market.query.model))
            )
        ]

        def specificity(item):
            return 2 if item.model else 1 if item.manufacturer else 0

        priority = max((specificity(x) for x in scoped), default=-1)
        matching = [
            x
            for x in scoped
            if specificity(x) == priority
            and x.lower <= market.market_price
            and (x.upper is None or market.market_price < x.upper)
        ]
        if matching:
            band = matching[0]
        else:
            reasons.append("NO_MATCHING_PRICE_BAND")
    output = dict(
        market_snapshot_id=market.snapshot_id,
        input_market_snapshot_id=market.snapshot_id,
        market_snapshot=market,
        rules_snapshot=rules,
        evaluated_at=at,
        diagnostic_snapshot_id=diagnostics.snapshot_id if diagnostics else None,
        rules_version=rules.version,
        rules_status=rules.status,
        observed_median=market.observed_median,
        market_price=market.market_price,
    )
    if reasons:
        return Recommendation(**output, status="BLOCKED", reasons=tuple(reasons))
    adjustments = [x for x in rules.adjustments if x.id in diagnostics.defect_ids]
    condition = rules.condition_factors.get(diagnostics.condition)
    grade = rules.grade_factors.get(diagnostics.grade)
    if condition:
        adjustments.append(
            Adjustment(
                id="condition-factor", groups=condition.groups, percent=100 * (1 - condition.factor)
            )
        )
    if grade:
        adjustments.append(
            Adjustment(
                id="grade-factor",
                groups=tuple(sorted(set(grade.groups) | set(diagnostics.grade_groups))),
                percent=100 * (1 - grade.factor),
            )
        )
    with localcontext() as context:
        context.prec = 50
        lower_base = market.market_price * band.buy_min_percent / 100
        upper_base = market.market_price * band.buy_max_percent / 100
        selected, suppressed = _select_adjustments(upper_base, adjustments)
        lower = _boundary(lower_base, selected, suppressed, rules)
        upper = _boundary(upper_base, selected, suppressed, rules)
    return Recommendation(
        **output,
        status="READY",
        reasons=(),
        band_id=band.id,
        lower=lower.recommended,
        upper=upper.recommended,
        lower_explanation=lower,
        upper_explanation=upper,
        acceptance_allowed=True,
    )


class RulesService:
    """Read/update/save configuration without GUI, database, or global mutable defaults."""

    def __init__(self, rules: PricingRules):
        self.update(rules)

    def current(self) -> PricingRules:
        return PricingRules.model_validate(self._rules.model_dump())

    def update(self, rules: PricingRules | dict) -> PricingRules:
        payload = rules.model_dump() if isinstance(rules, PricingRules) else rules
        validated = PricingRules.model_validate(payload)
        self._rules = validated
        return self.current()

    @classmethod
    def load(cls, path: Path):
        with path.open("rb") as stream:
            data = stream.read(1048577)
        if len(data) > 1048576:
            raise ValueError("RULES_FILE_TOO_LARGE")
        return cls(PricingRules.model_validate_json(data))

    def save(self, path: Path):
        # Atomic replacement; validation completed before touching the destination.
        payload = self.current().model_dump(mode="json")
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".rules-", suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
