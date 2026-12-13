"""Explicit field mapping for permitted feeds. Product data never supplies network URLs."""

import csv
import io
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal
from xml.etree import ElementTree

from pydantic import Field, ValidationError, model_validator

from ..admission import AdmissionRegistry
from ..models import Identifier, Model, Offer, Query
from ..providers import CapabilityResult, Page
from .transport import Endpoint, SafeTransport, TransportError


class FeedError(Exception):
    pass


class FeedMapping(Model):
    source_id: Identifier
    permission_revision: Identifier
    parser_version: Identifier
    format: Literal["xml", "yml", "csv", "json"]
    fields: dict[str, str]
    constants: dict[str, str | int | None] = Field(default_factory=dict)
    values: dict[str, dict[str, str]] = Field(default_factory=dict)
    # XML: explicit relative path to records; JSON: dot-separated path to array.
    records_path: str = "offers.offer"
    # Actual observation time of a manually supplied file; never the time of re-import.
    observed_at: datetime | None = None
    delimiter: str = ","
    max_bytes: int = Field(default=1048576, strict=True, ge=1, le=16777216)
    max_records: int = Field(default=10000, strict=True, ge=1, le=100000)

    @model_validator(mode="after")
    def trusted_metadata(self):
        protected = {
            "schema_version",
            "source_id",
            "permission_revision",
            "parser_version",
            "method",
            "provenance",
            "fetched_at",
        }
        allowed = set(Offer.model_fields) - protected
        if (
            set(self.fields) - (allowed | {"fetched_at"})
            or (set(self.constants) | set(self.values)) - allowed
        ):
            raise ValueError("PROTECTED_OR_UNKNOWN_FIELD_MAPPING")
        if set(self.constants).intersection(self.fields):
            raise ValueError("FIELD_CONSTANT_CONFLICT")
        if len(self.delimiter) != 1:
            raise ValueError("INVALID_CSV_DELIMITER")
        return self


def _lookup(record, path: str):
    if isinstance(record, ElementTree.Element):
        if path.startswith("@"):
            return record.get(path[1:])
        if path.startswith("param:"):
            matches = [x.text for x in record.findall("param") if x.get("name") == path[6:]]
            return matches[0] if len(matches) == 1 else None
        return record.findtext(path.replace(".", "/"))
    value = record
    for key in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def parse_price(value):
    if not isinstance(value, str):
        return value
    text = value.replace("\u00a0", " ").replace("\u202f", " ").strip()
    match = re.fullmatch(r"([0-9][0-9 ]*)(?:[,.]([0-9]{1,2}))?\s*(?:₽|руб\.?|RUB)?", text, re.I)
    if not match:
        raise ValueError("INVALID_PRICE")
    return Decimal(match[1].replace(" ", "") + "." + (match[2] or "0"))


def normalize_record(record, mapping: FeedMapping, method: str, at: datetime) -> Offer:
    marker = _lookup(record, "provenance")
    if marker == "synthetic":
        raise ValueError("SYNTHETIC_PROHIBITED")
    value = {key: _lookup(record, path) for key, path in mapping.fields.items()}
    value = {key: None if item == "" else item for key, item in value.items()}
    value.update(mapping.constants)
    for key, translations in mapping.values.items():
        if value.get(key) is not None:
            value[key] = translations.get(str(value[key]), value[key])
    for key in ("storage_gb", "ram_gb"):
        if isinstance(value.get(key), str):
            value[key] = int(value[key]) if value[key].isdigit() else value[key]
    if "price" in value:
        value["price"] = parse_price(value["price"])
    for key in ("external_id", "origin_offer_id"):
        if isinstance(value.get(key), int) and not isinstance(value[key], bool):
            value[key] = str(value[key])
    observation = value.pop("fetched_at", None) or mapping.observed_at
    if method == "manual_import" and observation is None:
        raise ValueError("OBSERVATION_TIME_REQUIRED")
    return Offer.model_validate(
        {
            **value,
            "source_id": mapping.source_id,
            "permission_revision": mapping.permission_revision,
            "parser_version": mapping.parser_version,
            "method": method,
            "provenance": "real",
            "fetched_at": observation if method == "manual_import" else at,
        }
    )


def parse_feed(data: bytes, mapping: FeedMapping, *, method: str, at: datetime) -> Page:
    if len(data) > mapping.max_bytes:
        raise FeedError("FEED_TOO_LARGE")
    try:
        text = data.decode("utf-8-sig", "strict")
        if "\x00" in text:
            raise FeedError("UNSUPPORTED_ENCODING")
        if mapping.format in ("xml", "yml"):
            if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.I):
                raise FeedError("XML_DTD_OR_ENTITY_PROHIBITED")
            pull = ElementTree.XMLPullParser(events=("start", "end"))
            depth, nodes = 0, 0
            root = None
            for offset in range(0, len(text), 65536):
                pull.feed(text[offset : offset + 65536])
                for event, element in pull.read_events():
                    if event == "start":
                        if root is None:
                            root = element
                        depth += 1
                        nodes += 1
                        if depth > 32 or nodes > mapping.max_records * 64:
                            raise FeedError("XML_COMPLEXITY_LIMIT")
                    else:
                        depth -= 1
            pull.close()
            if root is None:
                raise FeedError("EMPTY_XML")
            if root.get("provenance") == "synthetic":
                raise FeedError("SYNTHETIC_PROHIBITED")
            records = root.findall(mapping.records_path.replace(".", "/"))
        elif mapping.format == "json":

            def unique_object(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError("DUPLICATE_JSON_KEY")
                    result[key] = value
                return result

            raw = json.loads(
                text,
                parse_float=Decimal,
                parse_constant=lambda _: (_ for _ in ()).throw(ValueError()),
                object_pairs_hook=unique_object,
            )
            if isinstance(raw, dict) and raw.get("provenance") == "synthetic":
                raise FeedError("SYNTHETIC_PROHIBITED")
            records = _lookup(raw, mapping.records_path) if mapping.records_path else raw
            if not isinstance(records, list):
                raise FeedError("JSON_RECORDS_NOT_ARRAY")
        else:
            reader = csv.DictReader(io.StringIO(text), delimiter=mapping.delimiter, strict=True)
            if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
                raise FeedError("INVALID_CSV_HEADER")
            records = []
            for record in reader:
                if None in record or None in record.values():
                    raise FeedError("INVALID_CSV_ROW")
                records.append(record)
                if len(records) > mapping.max_records:
                    raise FeedError("RECORD_BUDGET_EXHAUSTED")
        if len(records) > mapping.max_records:
            raise FeedError("RECORD_BUDGET_EXHAUSTED")
        offers, rejected = [], 0
        for record in records:
            try:
                offers.append(normalize_record(record, mapping, method, at))
            except (ValidationError, ValueError, TypeError):
                rejected += 1
        # Malformed records make coverage partial, never a successful complete sample.
        return Page(
            offers=tuple(offers),
            complete=not rejected,
            rejected_records=rejected,
            errors=("INVALID_RECORDS",) if rejected else (),
        )
    except FeedError:
        raise
    except (ValueError, TypeError, SyntaxError, RecursionError, ElementTree.ParseError, csv.Error):
        raise FeedError("MALFORMED_FEED") from None


def import_file(
    path: Path,
    mapping: FeedMapping,
    registry: AdmissionRegistry,
    *,
    at: datetime,
) -> Page:
    reason = registry.reason(mapping.source_id, "manual_import", at, mapping.permission_revision)
    if reason:
        raise FeedError(reason)
    with path.open("rb") as stream:
        data = stream.read(mapping.max_bytes + 1)
    return parse_feed(data, mapping, method="manual_import", at=at)


class FeedProvider:
    """One fixed, complete feed per fetch. API pagination needs a documented adapter."""

    def __init__(
        self,
        mapping: FeedMapping,
        endpoint: Endpoint,
        registry: AdmissionRegistry,
        transport: SafeTransport | None = None,
    ):
        self.mapping = mapping.model_copy(deep=True)
        self.source_id = mapping.source_id
        self.endpoint = endpoint
        self.registry = registry
        self.transport = transport or SafeTransport()

    def healthcheck(self, at):
        reason = self.registry.reason(
            self.source_id, "automatic", at, self.mapping.permission_revision
        )
        return CapabilityResult(status="BLOCKED" if reason else "READY", reason=reason)

    def discover_variants(self, cursor=None):
        return CapabilityResult(status="UNSUPPORTED", reason="EXACT_QUERY_REQUIRED")

    def fetch_updates(self, since, cursor=None):
        return CapabilityResult(status="UNSUPPORTED", reason="FULL_FEED_ONLY")

    def normalize(self, raw, at):
        return normalize_record(raw, self.mapping, "automatic", at)

    def fetch_page(self, query: Query, cursor: str | None, at: datetime) -> Page:
        reason = self.healthcheck(at).reason
        if reason:
            return Page(complete=False, errors=(reason,))
        if cursor is not None:
            return Page(complete=False, errors=("UNSUPPORTED_CURSOR",))
        try:
            data = self.transport.get(self.endpoint)
            return parse_feed(data, self.mapping, method="automatic", at=at)
        except (TransportError, FeedError) as error:
            return Page(complete=False, errors=(str(error),))
