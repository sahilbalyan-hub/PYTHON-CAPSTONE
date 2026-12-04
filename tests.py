"""Automated unit tests for the Windows Website Blocker application.

All tests run exclusively against temporary directories and files—never the real
Windows hosts file.
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analytics import compute_analytics
from blocker import (
    DomainNotBlockedError,
    DuplicateDomainError,
    InvalidDomainError,
    WebsiteBlocker,
    clean_domain,
    is_valid_domain,
    validate_domain,
)
from storage import (
    BackupFileNotFoundError,
    HostsFileNotFoundError,
    HostsPermissionError,
    HostsStorage,
)

SAMPLE_INITIAL_HOSTS = (
    "# System header comment\n"
    "127.0.0.1 localhost\n"
    "::1 localhost\n"
    "192.168.1.50 intranet.corp\n"
)


class TestDomainValidationAndCleaning(unittest.TestCase):
    """Tests for input cleaning, URL stripping, and domain validation."""

    def test_01_clean_domain_strips_spaces_and_lowercases(self) -> None:
        self.assertEqual(clean_domain("   YouTube.COM   "), "youtube.com")

    def test_02_clean_domain_strips_https_http_www_and_paths(self) -> None:
        self.assertEqual(
            clean_domain("https://www.reddit.com/r/Python/comments/123"),
            "reddit.com",
        )
        self.assertEqual(
            clean_domain("http://www.Example.org/login?next=/home#top"),
            "example.org",
        )

    def test_03_valid_domains_accepted(self) -> None:
        for domain in ("youtube.com", "news.ycombinator.com", "my-site.co.uk", "xn--bcher-kva.example"):
            with self.subTest(domain=domain):
                self.assertTrue(is_valid_domain(domain))
                self.assertEqual(validate_domain(domain), domain)

    def test_04_reject_empty_whitespace_and_www_only(self) -> None:
        for bad in ("", "   ", "www.", "https://", "http://www."):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidDomainError):
                    validate_domain(bad)

    def test_05_reject_ip_addresses(self) -> None:
        for ip_input in ("127.0.0.1", "8.8.8.8", "http://192.168.0.1/admin", "::1"):
            with self.subTest(ip_input=ip_input):
                with self.assertRaises(InvalidDomainError):
                    validate_domain(ip_input)

    def test_06_reject_localhost_variants(self) -> None:
        for local_host in ("localhost", "LOCALHOST", "http://localhost/app", "sub.localhost", "localhost.localdomain"):
            with self.subTest(local_host=local_host):
                with self.assertRaises(InvalidDomainError):
                    validate_domain(local_host)

    def test_07_reject_malformed_domains_and_emails(self) -> None:
        for invalid in (
            "notadomain",
            "bad domain.com",
            "user@example.com",
            "example..com",
            "-badstart.com",
            "example.123",
            "ftp://example.com",
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(InvalidDomainError):
                    validate_domain(invalid)


class TestWebsiteBlockingOperations(unittest.TestCase):
    """Tests for blocking, duplicate prevention, unblocking, listing, and clearing."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.hosts_path = Path(self.temp_dir.name) / "hosts"
        self.backup_path = Path(self.temp_dir.name) / "hosts.bak"
        self.hosts_path.write_text(SAMPLE_INITIAL_HOSTS, encoding="utf-8")
        self.storage = HostsStorage(hosts_path=self.hosts_path, backup_path=self.backup_path)
        self.blocker = WebsiteBlocker(self.storage)

    def test_08_block_website_adds_root_and_www_to_127(self) -> None:
        added = self.blocker.block_website("https://www.youtube.com/watch?v=abc")
        self.assertEqual(added, ["youtube.com", "www.youtube.com"])

        content = self.hosts_path.read_text(encoding="utf-8")
        self.assertIn("127.0.0.1 youtube.com # WebsiteBlocker", content)
        self.assertIn("127.0.0.1 www.youtube.com # WebsiteBlocker", content)

    def test_09_duplicate_prevention(self) -> None:
        self.blocker.block_website("twitter.com")
        with self.assertRaises(DuplicateDomainError):
            self.blocker.block_website("https://www.twitter.com/home")

    def test_10_view_blocked_websites_sorted_alphabetically(self) -> None:
        self.blocker.block_website("youtube.com")
        self.blocker.block_website("facebook.com")
        self.blocker.block_website("reddit.com")
        self.assertEqual(
            self.blocker.get_blocked_websites(),
            ["facebook.com", "reddit.com", "youtube.com"],
        )

    def test_11_unblock_website_removes_both_root_and_www(self) -> None:
        self.blocker.block_website("reddit.com")
        self.blocker.block_website("youtube.com")

        removed = self.blocker.unblock_website("www.reddit.com")
        self.assertEqual(removed, ["reddit.com", "www.reddit.com"])
        self.assertEqual(self.blocker.get_blocked_websites(), ["youtube.com"])

        content = self.hosts_path.read_text(encoding="utf-8")
        self.assertNotIn("reddit.com", content)
        self.assertIn("127.0.0.1 youtube.com", content)

    def test_12_unblock_not_blocked_raises_error(self) -> None:
        with self.assertRaises(DomainNotBlockedError):
            self.blocker.unblock_website("example.com")

    def test_13_unblock_all_clears_blocker_entries_and_preserves_system_entries(self) -> None:
        self.blocker.block_website("youtube.com")
        self.blocker.block_website("instagram.com")

        removed_entries = self.blocker.unblock_all()
        self.assertEqual(removed_entries, 4)
        self.assertEqual(self.blocker.get_blocked_websites(), [])

        content = self.hosts_path.read_text(encoding="utf-8")
        self.assertIn("# System header comment", content)
        self.assertIn("127.0.0.1 localhost", content)
        self.assertIn("::1 localhost", content)
        self.assertIn("192.168.1.50 intranet.corp", content)

    def test_14_localhost_preserved_even_if_combined_on_same_line(self) -> None:
        self.hosts_path.write_text(
            "127.0.0.1 localhost youtube.com\n127.0.0.1 www.youtube.com # WebsiteBlocker\n",
            encoding="utf-8",
        )
        self.blocker.unblock_website("youtube.com")
        content = self.hosts_path.read_text(encoding="utf-8")
        self.assertIn("127.0.0.1 localhost", content)
        self.assertNotIn("youtube.com", content)


class TestBackupAndErrorHandling(unittest.TestCase):
    """Tests for hosts.bak creation, restore, FileNotFoundError, PermissionError, and analytics."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.hosts_path = Path(self.temp_dir.name) / "hosts"
        self.backup_path = Path(self.temp_dir.name) / "hosts.bak"
        self.hosts_path.write_text(SAMPLE_INITIAL_HOSTS, encoding="utf-8")
        self.storage = HostsStorage(hosts_path=self.hosts_path, backup_path=self.backup_path)
        self.blocker = WebsiteBlocker(self.storage)

    def test_15_automatic_backup_created_before_modifying_and_restorable(self) -> None:
        self.assertFalse(self.backup_path.exists())
        self.blocker.block_website("netflix.com")

        self.assertTrue(self.backup_path.exists())
        self.assertEqual(self.backup_path.read_text(encoding="utf-8"), SAMPLE_INITIAL_HOSTS)

        # Blocking another site should keep the original pre-blocker backup intact
        self.blocker.block_website("twitch.tv")
        self.assertEqual(self.backup_path.read_text(encoding="utf-8"), SAMPLE_INITIAL_HOSTS)

        # Restoring should revert hosts file back to original content
        self.storage.restore_backup()
        self.assertEqual(self.hosts_path.read_text(encoding="utf-8"), SAMPLE_INITIAL_HOSTS)

    def test_16_backup_uses_shutil_copy2(self) -> None:
        with patch("storage.shutil.copy2", wraps=shutil.copy2) as mock_copy2:
            self.blocker.block_website("example.com")
            mock_copy2.assert_called_once_with(self.hosts_path, self.backup_path)

    def test_17_file_not_found_errors(self) -> None:
        missing_storage = HostsStorage(
            hosts_path=Path(self.temp_dir.name) / "does_not_exist",
            backup_path=Path(self.temp_dir.name) / "missing.bak",
        )
        missing_blocker = WebsiteBlocker(missing_storage)

        with self.assertRaises(HostsFileNotFoundError):
            missing_blocker.get_blocked_websites()

        with self.assertRaises(HostsFileNotFoundError):
            missing_blocker.block_website("example.com")

        with self.assertRaises(BackupFileNotFoundError):
            missing_storage.restore_backup()

    def test_18_permission_error_handled_gracefully(self) -> None:
        with patch.object(Path, "open", side_effect=PermissionError("Access denied")):
            with self.assertRaises(HostsPermissionError):
                self.blocker.block_website("example.com")

        with patch("storage.shutil.copy2", side_effect=PermissionError("Access denied")):
            fresh_backup = Path(self.temp_dir.name) / "locked.bak"
            locked_storage = HostsStorage(hosts_path=self.hosts_path, backup_path=fresh_backup)
            with self.assertRaises(HostsPermissionError):
                locked_storage.create_backup()

    def test_19_analytics_snapshot_metrics(self) -> None:
        self.blocker.block_website("alpha.com")
        self.blocker.block_website("zeta.com")

        snapshot = compute_analytics(self.blocker)
        self.assertEqual(snapshot.total_blocked_domains, 2)
        self.assertEqual(snapshot.total_redirect_entries, 4)
        self.assertEqual(snapshot.system_entries, 3)
        self.assertEqual(len(snapshot.domain_entry_counts), 2)
        self.assertEqual(snapshot.most_recent_websites[0][0], "zeta.com")


if __name__ == "__main__":
    unittest.main(verbosity=2)
