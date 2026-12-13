"""Offline-by-default CLI: explicit real-file import; no fixture or demo source."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from .adapters.feeds import FeedError, FeedMapping, import_file
from .admission import AdmissionRegistry, GrantFile
from .engine import MarketPriceEngine
from .models import DiagnosticResult, Model, Query
from .pricing import PricingRules, RulesService


def read_model(path: Path, model: type[Model]):
    with path.open("rb") as stream:
        data = stream.read(1048577)
    if len(data) > 1048576:
        raise ValueError("CONFIGURATION_TOO_LARGE")
    return model.model_validate_json(data)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Independent market engine; no built-in price data"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate-rules")
    validate.add_argument("--rules", type=Path, required=True)
    schema = commands.add_parser("schema")
    schema.add_argument(
        "name", choices=("offer", "snapshot", "rules", "query", "diagnostics", "mapping", "grants")
    )
    estimate = commands.add_parser("import")
    for name in ("feed", "mapping", "grants", "query", "rules"):
        estimate.add_argument("--" + name, type=Path, required=True)
    estimate.add_argument("--diagnostics", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "schema":
            from .models import MarketSnapshot, Offer

            models = {
                "offer": Offer,
                "snapshot": MarketSnapshot,
                "rules": PricingRules,
                "query": Query,
                "diagnostics": DiagnosticResult,
                "mapping": FeedMapping,
                "grants": GrantFile,
            }
            print(json.dumps(models[args.name].model_json_schema(), indent=2))
            return 0
        rules = read_model(args.rules, PricingRules)
        if args.command == "validate-rules":
            print(
                json.dumps(
                    {
                        "valid": True,
                        "version": rules.version,
                        "status": rules.status,
                        "warnings": rules.warnings(),
                    }
                )
            )
            return 0
        mapping = read_model(args.mapping, FeedMapping)
        registry = AdmissionRegistry(read_model(args.grants, GrantFile).grants)
        query = read_model(args.query, Query)
        diagnostics = read_model(args.diagnostics, DiagnosticResult) if args.diagnostics else None
        at = datetime.now(UTC)
        page = import_file(args.feed, mapping, registry, at=at)
        engine = MarketPriceEngine(registry, RulesService(rules))
        snapshot = engine.analyze(
            query, list(page.offers), at=at, complete=page.complete, failures=page.errors
        )
        result = {
            "market": snapshot.model_dump(mode="json"),
            "rejected_import_records": page.rejected_records,
            "quote": engine.quote(snapshot, diagnostics, at=at).model_dump(mode="json"),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if snapshot.market_price is not None else 2
    except (ValidationError, ValueError, OSError, FeedError):
        # No input values, filenames, URLs, response content or exception messages.
        print(json.dumps({"status": "ERROR", "reason": "INVALID_INPUT_OR_PERMISSION"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
