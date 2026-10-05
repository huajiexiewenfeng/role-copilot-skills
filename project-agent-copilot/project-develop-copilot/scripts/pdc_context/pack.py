import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

MAX_SELECTIONS = 64
DEFAULT_SOURCE_BYTES = 1024 * 1024
DEFAULT_PACK_BYTES = 64 * 1024
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
SELECTION_KEYS = {"source_path", "start_line", "end_line", "expected_sha256"}


class PackError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _identity(value: str) -> None:
    if not isinstance(value, str) or ID_PATTERN.fullmatch(value) is None:
        raise PackError("invalid_id")


def _positive_int(value: int) -> None:
    if type(value) is not int or value <= 0:
        raise PackError("invalid_budget")


def _source_path(root: Path, relative: str) -> Path:
    if (
        not isinstance(relative, str)
        or not relative
        or "\\" in relative
        or ":" in relative
        or any(part in ("", ".", "..") for part in relative.split("/"))
    ):
        raise PackError("invalid_path")
    try:
        relative.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise PackError("invalid_path") from error
    try:
        resolved = (root / relative).resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as error:
        raise PackError("source_unavailable") from error
    if not resolved.is_relative_to(root):
        raise PackError("outside_root")
    return resolved


def _read_source(path: Path, limit: int) -> bytes:
    try:
        initial = path.stat()
        if not stat.S_ISREG(initial.st_mode):
            raise PackError("not_regular_file")
        if initial.st_size > limit:
            raise PackError("source_too_large")
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise PackError("not_regular_file")
            # A large budget must not become a large allocation for a small file.
            raw = stream.read(min(limit, before.st_size) + 1)
            after = os.fstat(stream.fileno())
    except OSError as error:
        raise PackError("source_unavailable") from error
    if len(raw) > limit:
        raise PackError("source_too_large")
    before_stamp = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    after_stamp = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    if before_stamp != after_stamp or len(raw) != after.st_size:
        raise PackError("source_changed")
    return raw


def _entry(root: Path, selection: dict, source_limit: int, source_cache: dict[Path, bytes]) -> dict:
    if type(selection) is not dict or set(selection) != SELECTION_KEYS:
        raise PackError("invalid_selection")
    first, last = selection["start_line"], selection["end_line"]
    if type(first) is not int or type(last) is not int or first < 1 or last < first:
        raise PackError("invalid_range")
    expected = selection["expected_sha256"]
    if not isinstance(expected, str) or SHA256_PATTERN.fullmatch(expected) is None:
        raise PackError("invalid_source_digest")
    path = _source_path(root, selection["source_path"])
    if path not in source_cache:
        source_cache[path] = _read_source(path, source_limit)
    raw = source_cache[path]
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        raise PackError("source_changed")
    try:
        # Byte-based splitting preserves source line endings exactly.
        raw.decode("utf-8", errors="strict")
        lines = raw.splitlines(keepends=True)
        if last > len(lines):
            raise PackError("invalid_range")
        text = b"".join(lines[first - 1:last]).decode("utf-8", errors="strict")
    except UnicodeError as error:
        raise PackError("unsupported_encoding") from error
    return {
        "source_path": selection["source_path"],
        "source_sha256": actual,
        "start_line": first,
        "end_line": last,
        "text": text,
    }


def build_pack(
    root: Path,
    *,
    project_id: str,
    task_ref: str,
    selections: list[dict],
    max_source_bytes: int = DEFAULT_SOURCE_BYTES,
    max_pack_bytes: int = DEFAULT_PACK_BYTES,
) -> bytes:
    _identity(project_id)
    _identity(task_ref)
    _positive_int(max_source_bytes)
    if max_source_bytes >= sys.maxsize:
        raise PackError("invalid_budget")
    _positive_int(max_pack_bytes)
    if type(selections) is not list:
        raise PackError("invalid_selection")
    if len(selections) > MAX_SELECTIONS:
        raise PackError("too_many_selections")
    try:
        resolved_root = Path(root).resolve(strict=True)
        if not resolved_root.is_dir():
            raise PackError("invalid_project_root")
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        raise PackError("invalid_project_root") from error
    source_cache: dict[Path, bytes] = {}
    entries = [_entry(resolved_root, selection, max_source_bytes, source_cache) for selection in selections]
    payload = {
        "schema_version": "pdc.context-pack.v0",
        "project_id": project_id,
        "task_ref": task_ref,
        "capture_origin": "runtime_observed",
        "selection_origin": "caller_declared",
        "observed_scope": "selected_source_bytes_only",
        "entries": entries,
    }
    envelope = {
        "payload": payload,
        "payload_sha256": hashlib.sha256(canonical_json(payload)).hexdigest(),
    }
    emitted = canonical_json(envelope) + b"\n"
    if len(emitted) > max_pack_bytes:
        raise PackError("pack_budget_exceeded")
    return emitted
