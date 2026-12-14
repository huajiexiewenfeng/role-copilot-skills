"""Atomic expiring single-writer lease for a PDC Manager runtime."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping


LEASE_SCHEMA_VERSION = "pdc-manager-lease-1.0"
LEASE_FILENAME = "manager-lease.json"
MUTEX_FILENAME = ".manager-lease.lock"


class ManagerLeaseError(RuntimeError):
    """Base error for invalid or unavailable Manager lease state."""


class LeaseMutexBusyError(ManagerLeaseError):
    """Another process currently owns the short atomic mutex."""


class LeaseOwnershipError(ManagerLeaseError):
    """The caller does not own the current live lease."""


def _utc_now(now: datetime | None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return value.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ManagerLeaseError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ManagerLeaseError(f"{field} must be an ISO-8601 timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ManagerLeaseError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def _validate_identity(dispatch_id: str, owner_id: str) -> None:
    if not isinstance(dispatch_id, str) or not dispatch_id.strip():
        raise ValueError("dispatch_id must be a non-empty string")
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise ValueError("owner_id must be a non-empty string")


def _validate_ttl(ttl_seconds: int) -> None:
    if type(ttl_seconds) is not int or ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be a positive integer")


def _read_lease(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ManagerLeaseError(f"cannot read valid {LEASE_FILENAME}") from error
    if not isinstance(value, dict) or value.get("schemaVersion") != LEASE_SCHEMA_VERSION:
        raise ManagerLeaseError(f"unsupported {LEASE_FILENAME} schema")
    for field in ("dispatchId", "ownerId", "token", "acquiredAt", "expiresAt"):
        if not isinstance(value.get(field), str) or not value[field]:
            raise ManagerLeaseError(f"{LEASE_FILENAME}.{field} must be a non-empty string")
    _parse_time(value["acquiredAt"], "acquiredAt")
    _parse_time(value["expiresAt"], "expiresAt")
    return value


def _atomic_write(path: Path, payload: Mapping[str, Any]) -> None:
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def _mutex(
    root: Path,
    *,
    now: datetime,
    stale_after_seconds: int,
) -> Iterator[None]:
    if type(stale_after_seconds) is not int or stale_after_seconds <= 0:
        raise ValueError("mutex_stale_after_seconds must be a positive integer")
    root.mkdir(parents=True, exist_ok=True)
    path = root / MUTEX_FILENAME
    mutex_token = secrets.token_urlsafe(24)
    descriptor: int | None = None
    for _ in range(2):
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(descriptor, mutex_token.encode("ascii"))
            os.close(descriptor)
            descriptor = None
            break
        except FileExistsError:
            try:
                age = now.timestamp() - path.stat().st_mtime
            except FileNotFoundError:
                continue
            if age <= stale_after_seconds:
                raise LeaseMutexBusyError("Manager lease mutex is held")
            try:
                path.unlink()
            except FileNotFoundError:
                pass
    else:
        raise LeaseMutexBusyError("Manager lease mutex is held")
    try:
        yield
    finally:
        if descriptor is not None:
            os.close(descriptor)
        try:
            if path.read_text(encoding="ascii") == mutex_token:
                path.unlink()
        except FileNotFoundError:
            pass


def _assert_owner(
    lease: Mapping[str, Any] | None,
    dispatch_id: str,
    owner_id: str,
    token: str,
    *,
    now: datetime | None = None,
) -> Mapping[str, Any]:
    if lease is None:
        raise LeaseOwnershipError("no Manager lease exists")
    if (
        lease["dispatchId"] != dispatch_id
        or lease["ownerId"] != owner_id
        or lease["token"] != token
    ):
        raise LeaseOwnershipError("Manager lease owner or token does not match")
    if now is not None and _parse_time(lease["expiresAt"], "expiresAt") <= now:
        raise LeaseOwnershipError("Manager lease has expired")
    return lease


def acquire_lease(
    dispatch_root: Path | str,
    dispatch_id: str,
    owner_id: str,
    *,
    ttl_seconds: int = 120,
    now: datetime | None = None,
    mutex_stale_after_seconds: int = 30,
) -> dict[str, Any] | None:
    """Acquire an absent/expired lease; return None when another owner is live."""
    _validate_identity(dispatch_id, owner_id)
    _validate_ttl(ttl_seconds)
    instant = _utc_now(now)
    root = Path(dispatch_root)
    try:
        with _mutex(root, now=instant, stale_after_seconds=mutex_stale_after_seconds):
            path = root / LEASE_FILENAME
            current = _read_lease(path)
            if current is not None and _parse_time(current["expiresAt"], "expiresAt") > instant:
                return None
            lease = {
                "schemaVersion": LEASE_SCHEMA_VERSION,
                "dispatchId": dispatch_id,
                "ownerId": owner_id,
                "token": secrets.token_urlsafe(32),
                "acquiredAt": _format_time(instant),
                "expiresAt": _format_time(instant + timedelta(seconds=ttl_seconds)),
            }
            _atomic_write(path, lease)
            return lease
    except LeaseMutexBusyError:
        return None


def renew_lease(
    dispatch_root: Path | str,
    dispatch_id: str,
    owner_id: str,
    token: str,
    *,
    ttl_seconds: int = 120,
    now: datetime | None = None,
    mutex_stale_after_seconds: int = 30,
) -> dict[str, Any]:
    """Renew a live lease owned by the exact dispatch/owner/token triple."""
    _validate_identity(dispatch_id, owner_id)
    _validate_ttl(ttl_seconds)
    instant = _utc_now(now)
    root = Path(dispatch_root)
    with _mutex(root, now=instant, stale_after_seconds=mutex_stale_after_seconds):
        path = root / LEASE_FILENAME
        current = dict(_assert_owner(_read_lease(path), dispatch_id, owner_id, token, now=instant))
        current["expiresAt"] = _format_time(instant + timedelta(seconds=ttl_seconds))
        _atomic_write(path, current)
        return current


def release_lease(
    dispatch_root: Path | str,
    dispatch_id: str,
    owner_id: str,
    token: str,
    *,
    mutex_stale_after_seconds: int = 30,
) -> bool:
    """Release only the exact lease owned by the caller."""
    _validate_identity(dispatch_id, owner_id)
    root = Path(dispatch_root)
    instant = _utc_now(None)
    with _mutex(root, now=instant, stale_after_seconds=mutex_stale_after_seconds):
        path = root / LEASE_FILENAME
        current = _read_lease(path)
        if current is None:
            return False
        _assert_owner(current, dispatch_id, owner_id, token)
        path.unlink()
        return True
