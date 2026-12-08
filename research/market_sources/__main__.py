"""Run from the repository root: python -m research.market_sources --help."""

import argparse
import json
from pathlib import Path

from .audit import collection_decision, run_audit
from .report import build_report, write_json, write_registry, write_report

HERE = Path(__file__).parent


def load(name):
    return json.loads((HERE / "config" / name).read_text(encoding="utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="MVP-02 permission audit, not a production collector"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sources", help="Offline source decisions")
    audit = commands.add_parser(
        "audit", help="Real, bounded requests for public access policies only"
    )
    audit.add_argument("--source", action="append", help="Source ID; repeat to select several")
    audit.add_argument("--out", type=Path, required=True, help="New JSON file, never overwritten")
    collect = commands.add_parser(
        "collect", help="Check admission; no unverified live adapter exists"
    )
    collect.add_argument("--source", required=True)
    report = commands.add_parser(
        "report", help="Render measured audit results and unmeasured variants"
    )
    report.add_argument("--audit", type=Path, required=True)
    report.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    sources = load("sources.json")
    if args.command == "sources":
        print(json.dumps(sources, ensure_ascii=False, indent=2))
        return 0
    if args.command == "collect":
        selected = next((x for x in sources if x["id"] == args.source), None)
        if selected is None:
            parser.error("Unknown source ID")
        status, reason = collection_decision(selected)
        print(json.dumps({"source": args.source, "status": status, "reason": reason}))
        return 2
    if args.command == "audit":
        if args.out.exists():
            parser.error("Output already exists; choose a new run path")
        if args.source:
            unknown = set(args.source) - {x["id"] for x in sources}
            if unknown:
                parser.error("Unknown source ID")
            sources = [x for x in sources if x["id"] in args.source]
        result = run_audit(sources)
        write_json(args.out, result)
        # Exit 0 means the audit was recorded, NOT a working price source.
        print(json.dumps({"audit_saved": str(args.out), "market_collection": "NOT_RUN"}))
        return 0
    if args.out.exists():
        parser.error("Report directory already exists; choose a new run path")
    result = build_report(json.loads(args.audit.read_text(encoding="utf-8")), load("variants.json"))
    write_report(args.out, result)
    source_ids = {x["source"] for x in result["sources"]}
    write_registry(
        args.out / "sources.csv",
        [x for x in sources if x["id"] in source_ids],
        result["audit_completed_at"],
    )
    print(json.dumps({"status": result["status"], "configurations": len(result["configurations"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
