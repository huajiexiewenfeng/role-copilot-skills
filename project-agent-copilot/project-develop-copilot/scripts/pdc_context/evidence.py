import hashlib
import json
import sys

from .pack import ID_PATTERN, MAX_SELECTIONS, SHA256_PATTERN, canonical_json
from .records import EvidenceError, PackDescriptor

PAYLOAD_FIELDS = {
    "schema_version", "project_id", "task_ref", "capture_origin", "selection_origin",
    "observed_scope", "entries",
}
ENTRY_FIELDS = {"source_path", "source_sha256", "start_line", "end_line", "text"}


def _check_budget(value: int) -> None:
    if type(value) is not int or not 1 <= value < sys.maxsize:
        raise EvidenceError("invalid_budget")


def _valid_id(value) -> bool:
    return type(value) is str and ID_PATTERN.fullmatch(value) is not None


def _valid_digest(value) -> bool:
    return type(value) is str and SHA256_PATTERN.fullmatch(value) is not None


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError("invalid_pack")
        result[key] = value
    return result


def _validate_entry(entry) -> None:
    if type(entry) is not dict or set(entry) != ENTRY_FIELDS:
        raise EvidenceError("invalid_pack")
    path = entry["source_path"]
    first, last = entry["start_line"], entry["end_line"]
    text = entry["text"]
    if (
        type(path) is not str or not path or "\\" in path or ":" in path
        or any(part in ("", ".", "..") for part in path.split("/"))
        or type(first) is not int or type(last) is not int or first < 1 or last < first
        or not _valid_digest(entry["source_sha256"]) or type(text) is not str
    ):
        raise EvidenceError("invalid_pack")
    # This checks the supplied range's shape, never the current source file.
    if len(text.encode("utf-8").splitlines(keepends=True)) != last - first + 1:
        raise EvidenceError("invalid_pack")
    path.encode("utf-8")


def validate_context_pack(emitted: bytes, *, max_bytes: int = 65536) -> PackDescriptor:
    _check_budget(max_bytes)
    if type(emitted) is not bytes:
        raise EvidenceError("invalid_pack")
    if len(emitted) > max_bytes:
        raise EvidenceError("evidence_too_large")
    try:
        envelope = json.loads(emitted.decode("utf-8"), object_pairs_hook=_unique_object)
        if type(envelope) is not dict or set(envelope) != {"payload", "payload_sha256"}:
            raise EvidenceError("invalid_pack")
        payload = envelope["payload"]
        if type(payload) is not dict or set(payload) != PAYLOAD_FIELDS:
            raise EvidenceError("invalid_pack")
        if (
            payload["schema_version"] != "pdc.context-pack.v0"
            or payload["capture_origin"] != "runtime_observed"
            or payload["selection_origin"] != "caller_declared"
            or payload["observed_scope"] != "selected_source_bytes_only"
            or not _valid_id(payload["project_id"]) or not _valid_id(payload["task_ref"])
            or type(payload["entries"]) is not list or len(payload["entries"]) > MAX_SELECTIONS
            or not _valid_digest(envelope["payload_sha256"])
        ):
            raise EvidenceError("invalid_pack")
        for entry in payload["entries"]:
            _validate_entry(entry)
        payload_sha256 = hashlib.sha256(canonical_json(payload)).hexdigest()
        if payload_sha256 != envelope["payload_sha256"]:
            raise EvidenceError("pack_digest_mismatch")
        if canonical_json(envelope) + b"\n" != emitted:
            raise EvidenceError("invalid_pack")
    except EvidenceError:
        raise
    except (UnicodeError, ValueError, RecursionError) as error:
        raise EvidenceError("invalid_pack") from error
    return PackDescriptor(
        project_id=payload["project_id"], task_ref=payload["task_ref"],
        content_sha256=hashlib.sha256(emitted).hexdigest(), content_bytes=len(emitted),
        payload_sha256=payload_sha256,
    )
