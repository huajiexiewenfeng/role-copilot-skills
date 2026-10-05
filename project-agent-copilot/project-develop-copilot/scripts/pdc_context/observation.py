"""Bounded caller declarations. Validation performs no IO or semantic review."""
import hashlib
import json
import re
from datetime import datetime, timezone

from .pack import ID_PATTERN, SHA256_PATTERN, canonical_json

RECORD_SCHEMA = "pdc.observation-record.v0"
ANCHOR_SCHEMA = "pdc.observation-anchor.v0"
SNAPSHOT_SCHEMA = "pdc.observation-snapshot.v0"
EXPORT_SCHEMA = "pdc.observation-export.v0"
MAX_RECORD_BYTES = 65536
MAX_ANCHOR_BYTES = 65536
MAX_INPUT_BYTES = 1048576
MAX_EXPORT_RECORDS = 1024
MAX_EXPORT_BYTES = 8388608
COMMON = {"schema_version", "record_id", "kind", "event_time", "source", "supersedes", "payload"}
PAYLOAD_FIELDS = {
    "task": {"task_ref", "goal_version", "goal_text", "task_family", "applicability", "basis_anchor_ids", "predecessor_task_ref"},
    "roster": {"cohort_ref", "revision", "previous_roster_id", "rule_text", "window_start", "window_end", "registration", "entries"},
    "attempt": {"task_ref", "goal_version", "retry_of_attempt_ref", "basis_anchor_ids"},
    "outcome": {"task_ref", "task_attempt_ref", "goal_version", "artifact_anchor_ids", "assertion", "maturity", "basis_anchor_ids", "resolves"},
    "intervention": {"task_ref", "task_attempt_ref", "category", "basis_anchor_ids"},
    "coverage": {"task_ref", "domain", "window_start", "window_end", "completeness", "basis_anchor_ids"},
}
LINK_FIELDS = {"record_id", "run_id", "roster_id", "association", "task_refs", "task_attempt_ref", "source", "event_time", "supersedes"}


class ObservationError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(condition, code="invalid_record"):
    if not condition:
        raise ObservationError(code)


def identifier(value):
    require(type(value) is str and ID_PATTERN.fullmatch(value) is not None, "invalid_id")


def text(value, maximum, code="invalid_record"):
    require(type(value) is str and 1 <= len(value) <= maximum and "\0" not in value, code)
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise ObservationError(code) from error


def exact(value, keys, code="invalid_record"):
    require(type(value) is dict and set(value) == set(keys), code)


def _tree(value, code):
    stack = [(value, 0)]; count = 0
    while stack:
        item, depth = stack.pop(); count += 1
        require(depth <= 12 and count <= 32768, code)
        if type(item) is dict:
            require(all(type(k) is str for k in item), code)
            stack.extend((v, depth + 1) for v in item.values())
            stack.extend((k, depth + 1) for k in item)
        elif type(item) is list:
            stack.extend((v, depth + 1) for v in item)
        elif type(item) is str:
            require("\0" not in item, code)
            try: item.encode("utf-8", errors="strict")
            except UnicodeError as error: raise ObservationError(code) from error
        else:
            require(item is None or type(item) in (bool, int), code)


def parse_json(raw, *, code="invalid_record", maximum=MAX_INPUT_BYTES):
    require(type(raw) is bytes and len(raw) <= maximum, code)
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, code); result[key] = value
        return result
    def invalid_number(_):
        raise ObservationError(code)
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=pairs,
                           parse_constant=invalid_number, parse_float=invalid_number)
        _tree(value, code)
        return value
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as error:
        if isinstance(error, ObservationError): raise
        raise ObservationError(code) from error


def digest(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def timestamp(value, *, nullable=False, code="invalid_record"):
    if nullable and value is None: return
    require(type(value) is str and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", value) is not None, code)
    try: datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error: raise ObservationError(code) from error


def source(value, code="invalid_record"):
    exact(value, {"kind", "ref"}, code)
    require(value["kind"] in ("agent_reported", "human_confirmed", "host_observed"), code)
    text(value["ref"], 512, code)


def ids(value):
    require(type(value) is list and len(value) <= 64)
    for item in value: identifier(item)
    require(len(set(value)) == len(value))


def choice(value, choices):
    require(type(value) is str and value in choices)


def validate_record(value):
    _tree(value, "invalid_record")
    exact(value, COMMON)
    require(value["schema_version"] == RECORD_SCHEMA)
    identifier(value["record_id"])
    kind = value["kind"]
    require(type(kind) is str and kind in PAYLOAD_FIELDS)
    timestamp(value["event_time"], nullable=True); source(value["source"])
    if value["supersedes"] is not None: identifier(value["supersedes"])
    payload = value["payload"]; exact(payload, PAYLOAD_FIELDS[kind])
    for key in ("task_ref", "goal_version", "task_family", "cohort_ref"):
        if key in payload: identifier(payload[key])
    for key in ("task_attempt_ref", "predecessor_task_ref", "previous_roster_id", "retry_of_attempt_ref"):
        if key in payload and payload[key] is not None: identifier(payload[key])
    for key in ("basis_anchor_ids", "artifact_anchor_ids", "resolves"):
        if key in payload: ids(payload[key])
    if kind == "task":
        require(value["record_id"] == payload["task_ref"] and value["supersedes"] is None)
        text(payload["goal_text"], 4096); choice(payload["applicability"], ("applicable", "not_applicable", "unknown"))
    elif kind == "roster":
        require(type(payload["revision"]) is int and 1 <= payload["revision"] <= 2147483647)
        text(payload["rule_text"], 4096); choice(payload["registration"], ("prospective", "retrospective"))
        require(type(payload["entries"]) is list and len(payload["entries"]) <= 64)
        refs = []
        for entry in payload["entries"]:
            exact(entry, {"task_ref", "inclusion", "reason_anchor_ids"}); identifier(entry["task_ref"])
            choice(entry["inclusion"], ("included", "cancelled", "not_applicable", "duplicate", "scope_changed", "unknown"))
            ids(entry["reason_anchor_ids"]); refs.append(entry["task_ref"])
        require(len(set(refs)) == len(refs))
    elif kind == "outcome":
        choice(payload["assertion"], ("success", "failure", "insufficient", "conflict", "unknown"))
        choice(payload["maturity"], ("due", "not_due", "unknown"))
    elif kind == "intervention":
        choice(payload["category"], ("project_correction", "clarification", "scope_change", "approval_or_takeover", "unclassified"))
    elif kind == "coverage":
        choice(payload["domain"], ("capture", "intervention", "outcome"))
        choice(payload["completeness"], ("complete", "partial", "unknown"))
        require(payload["completeness"] != "complete" or bool(payload["basis_anchor_ids"]))
    if kind in ("roster", "coverage"):
        timestamp(payload["window_start"]); timestamp(payload["window_end"])
        require(payload["window_start"] <= payload["window_end"])
    raw = canonical_json(value)
    require(len(raw) <= MAX_RECORD_BYTES, "record_too_large")
    return json.loads(raw)


def validate_anchor(anchor_id, metadata, body):
    identifier(anchor_id); _tree(metadata, "invalid_anchor")
    exact(metadata, {"kind", "source", "locator", "declared_sha256"}, "invalid_anchor")
    require(metadata["kind"] in ("goal", "artifact", "test_output", "human_feedback", "host_event", "other"), "invalid_anchor")
    source(metadata["source"], "invalid_anchor"); text(metadata["locator"], 512, "invalid_anchor")
    declared = metadata["declared_sha256"]
    require(declared is None or (type(declared) is str and SHA256_PATTERN.fullmatch(declared)), "invalid_anchor")
    require(body is None or type(body) is bytes, "invalid_anchor")
    if body is not None:
        require(len(body) <= MAX_ANCHOR_BYTES, "anchor_too_large")
        try: body.decode("utf-8", errors="strict")
        except UnicodeError as error: raise ObservationError("invalid_anchor") from error
        require(b"\0" not in body, "invalid_anchor")
        require(declared is None or declared == hashlib.sha256(body).hexdigest(), "invalid_anchor")
    return json.loads(canonical_json(metadata))


def validate_link(value):
    _tree(value, "invalid_record"); exact(value, LINK_FIELDS)
    for key in ("record_id", "run_id", "roster_id"): identifier(value[key])
    for key in ("task_attempt_ref", "supersedes"):
        if value[key] is not None: identifier(value[key])
    source(value["source"]); timestamp(value["event_time"], nullable=True); ids(value["task_refs"])
    choice(value["association"], ("exclusive", "shared", "unknown"))
    size = len(value["task_refs"])
    require((value["association"] == "exclusive" and size == 1) or
            (value["association"] == "shared" and size >= 2 and value["task_attempt_ref"] is None) or
            (value["association"] == "unknown" and size == 0 and value["task_attempt_ref"] is None))
    raw = canonical_json(value); require(len(raw) <= MAX_RECORD_BYTES, "record_too_large")
    return json.loads(raw)
