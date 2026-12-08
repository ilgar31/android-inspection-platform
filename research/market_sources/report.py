"""Null measurements for blocked sources, never invented prices or empty successes."""

import csv
import json
from pathlib import Path


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def build_report(audit: dict, variants: list[dict]) -> dict:
    source_results = audit["sources"]
    if any(x["offers_request_status"] != "NOT_REQUESTED" for x in source_results):
        raise ValueError("This report handles policy-only audits, not collected market data")
    return {
        "schema_version": "market-source-report/1",
        "audit_completed_at": audit["completed_at"],
        "scope": "All available Russian cities; city provenance retained; no market sample yet",
        "status": "BLOCKED",
        "eligible_source_count": sum(x["decision"] == "ENABLED" for x in source_results),
        "offer_requests_made": 0,
        "labelled_real_offers": 0,
        "precision": None,
        "median_relative_deviation": None,
        "seven_day_experiment": "NOT_RUN",
        "coverage": None,
        "sources": source_results,
        "configurations": [
            {
                **variant,
                "research_status": "BLOCKED_NO_ADMITTED_SOURCE",
                "received_count": None,
                "filtered_count": None,
                "minimum": None,
                "maximum": None,
                "median": None,
                "currency": "RUB",
                "oldest_snapshot_age_seconds": None,
                "independent_source_count": None,
                "matching_quality": None,
                "limitation": (
                    "No permitted market sample; query configuration is not an observed offer."
                ),
            }
            for variant in variants
        ],
    }


def write_report(folder: Path, report: dict):
    write_json(folder / "results.json", report)
    rows = report["configurations"]
    with (folder / "configurations.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        keys = [x for x in rows[0] if x != "aliases"]
        writer = csv.DictWriter(stream, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_registry(path: Path, sources: list[dict], checked_at: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        keys = [
            "source_id",
            "name",
            "segment",
            "url",
            "access_method",
            "permission_evidence",
            "free_access_evidence",
            "rate_limit",
            "retention_terms",
            "status",
            "last_verified_at",
            "notes",
        ]
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        for source in sources:
            writer.writerow(
                {
                    "source_id": source["id"],
                    "name": source["name"],
                    "segment": source["segment"],
                    "url": source["catalog_url"],
                    "access_method": "NOT_ADMITTED",
                    "permission_evidence": source["permission_evidence"],
                    "free_access_evidence": source["free_access_evidence"],
                    "rate_limit": source.get("rate_limit"),
                    "retention_terms": source["retention_terms"],
                    "status": source["decision"],
                    "last_verified_at": checked_at,
                    "notes": source["reason"],
                }
            )
