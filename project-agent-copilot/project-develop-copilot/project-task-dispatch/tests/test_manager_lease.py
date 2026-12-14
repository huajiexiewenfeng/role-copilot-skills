from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import manager_lease


NOW = datetime(2026, 8, 24, 4, 30, tzinfo=timezone.utc)


class ManagerLeaseTest(unittest.TestCase):
    def test_acquire_persists_utf8_lease_and_contention_skips(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lease = manager_lease.acquire_lease(
                temporary, "D-001", "automation:a", ttl_seconds=60, now=NOW
            )
            self.assertIsNotNone(lease)
            self.assertEqual(lease["schemaVersion"], "pdc-manager-lease-1.0")
            self.assertEqual(lease["ownerId"], "automation:a")
            self.assertTrue(lease["token"])
            self.assertIsNone(
                manager_lease.acquire_lease(
                    temporary, "D-001", "automation:b", ttl_seconds=60, now=NOW
                )
            )
            raw = (Path(temporary) / "manager-lease.json").read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(json.loads(raw)["token"], lease["token"])

    def test_renew_extends_and_release_requires_owner_token(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lease = manager_lease.acquire_lease(
                temporary, "D-001", "automation:a", ttl_seconds=60, now=NOW
            )
            renewed = manager_lease.renew_lease(
                temporary,
                "D-001",
                "automation:a",
                lease["token"],
                ttl_seconds=120,
                now=NOW + timedelta(seconds=10),
            )
            self.assertEqual(renewed["token"], lease["token"])
            self.assertGreater(renewed["expiresAt"], lease["expiresAt"])
            with self.assertRaises(manager_lease.LeaseOwnershipError):
                manager_lease.release_lease(
                    temporary, "D-001", "automation:a", "wrong-token"
                )
            self.assertTrue(
                manager_lease.release_lease(
                    temporary, "D-001", "automation:a", lease["token"]
                )
            )
            self.assertFalse((Path(temporary) / "manager-lease.json").exists())

    def test_expired_lease_can_be_taken_over_but_not_renewed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            original = manager_lease.acquire_lease(
                temporary, "D-001", "automation:a", ttl_seconds=10, now=NOW
            )
            with self.assertRaises(manager_lease.LeaseOwnershipError):
                manager_lease.renew_lease(
                    temporary,
                    "D-001",
                    "automation:a",
                    original["token"],
                    ttl_seconds=60,
                    now=NOW + timedelta(seconds=11),
                )
            replacement = manager_lease.acquire_lease(
                temporary,
                "D-001",
                "automation:b",
                ttl_seconds=60,
                now=NOW + timedelta(seconds=11),
            )
            self.assertEqual(replacement["ownerId"], "automation:b")
            self.assertNotEqual(replacement["token"], original["token"])

    def test_stale_mutex_is_recovered(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            mutex = Path(temporary) / ".manager-lease.lock"
            mutex.write_text("stale", encoding="utf-8")
            stale = NOW.timestamp() - 120
            os.utime(mutex, (stale, stale))
            lease = manager_lease.acquire_lease(
                temporary,
                "D-001",
                "automation:a",
                ttl_seconds=60,
                now=NOW,
                mutex_stale_after_seconds=30,
            )
            self.assertIsNotNone(lease)
            self.assertFalse(mutex.exists())


if __name__ == "__main__":
    unittest.main()
