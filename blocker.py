"""Core website-blocking logic and domain validation using the Python standard library."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from storage import HostsStorage

REDIRECT_IP = "127.0.0.1"
MARKER_TAG = "WebsiteBlocker"
BLOCKER_MARKER = f"# {MARKER_TAG}"

_RESERVED_HOSTS = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "local",
        "broadcasthost",
        "ip6-localhost",
        "ip6-loopback",
    }
)

_LABEL_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_TLD_PATTERN = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})$")


class BlockerError(Exception):
    """Base exception for website-blocker domain and operation errors."""


class InvalidDomainError(BlockerError, ValueError):
    """Raised when user input is empty, localhost, an IP address, or an invalid domain."""


class DuplicateDomainError(BlockerError):
    """Raised when attempting to block a domain that is already blocked."""


class DomainNotBlockedError(BlockerError):
    """Raised when attempting to unblock a domain that is not currently blocked."""


@dataclass(frozen=True)
class BlockedWebsiteRecord:
    """Structured metadata for a single blocked website domain."""

    domain: str
    entries: tuple[str, ...]
    entry_count: int
    blocked_at: str
    order_index: int


def clean_domain(raw_input: str) -> str:
    """Clean user input by removing schemes, www., paths, queries, and extra spaces.

    Examples:
        "  HTTPS://www.YouTube.com/watch?v=123  " -> "youtube.com"
        "http://reddit.com/r/python" -> "reddit.com"
    """
    if not isinstance(raw_input, str):
        return ""

    cleaned = raw_input.strip().lower()
    if not cleaned:
        return ""

    # Remove standard HTTP/HTTPS protocols if present.
    for prefix in ("https://", "http://"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break

    # Strip path, query string, or fragment.
    for separator in ("/", "?", "#"):
        if separator in cleaned:
            cleaned = cleaned.split(separator, 1)[0]

    cleaned = cleaned.strip()

    # Remove a single trailing dot (FQDN form), but preserve double dots to fail validation.
    if cleaned.endswith(".") and not cleaned.endswith(".."):
        cleaned = cleaned[:-1]

    # Remove leading www. so root and www variants normalize to the same root domain.
    if cleaned.startswith("www."):
        cleaned = cleaned[4:]

    return cleaned.strip()


def is_valid_domain(domain: str) -> bool:
    """Return True if *domain* is a valid, blockable hostname (not IP, empty, or localhost)."""
    if not domain or len(domain) > 253:
        return False

    if any(ch.isspace() for ch in domain):
        return False

    # Reject schemes, credentials, ports, backslashes, or bracketed addresses.
    if any(ch in domain for ch in (":", "@", "\\", "/", "[", "]")):
        return False

    if domain in _RESERVED_HOSTS or domain.endswith(".localhost"):
        return False

    # Reject IPv4 or IPv6 addresses.
    try:
        ipaddress.ip_address(domain)
        return False
    except ValueError:
        pass

    labels = domain.split(".")
    if len(labels) < 2:
        return False

    for label in labels:
        if not _LABEL_PATTERN.match(label):
            return False

    tld = labels[-1]
    if tld.isdigit() or not _TLD_PATTERN.match(tld):
        return False

    return True


def validate_domain(raw_input: str) -> str:
    """Clean and validate *raw_input*, returning the normalized root domain.

    Raises InvalidDomainError with a clear explanation if validation fails.
    """
    if not isinstance(raw_input, str) or not raw_input.strip():
        raise InvalidDomainError("Please enter a website domain (input cannot be empty).")

    raw_lower = raw_input.strip().lower()
    if "://" in raw_lower and not (
        raw_lower.startswith("http://") or raw_lower.startswith("https://")
    ):
        raise InvalidDomainError(
            "Unsupported URL scheme. Enter a domain like example.com or https://example.com."
        )

    cleaned = clean_domain(raw_input)
    if not cleaned:
        raise InvalidDomainError("Please enter a valid website domain (e.g., youtube.com).")

    if cleaned in _RESERVED_HOSTS or cleaned.endswith(".localhost"):
        raise InvalidDomainError(
            f"'{cleaned}' is a reserved local hostname and cannot be blocked."
        )

    try:
        ipaddress.ip_address(cleaned)
    except ValueError:
        pass
    else:
        raise InvalidDomainError(
            f"IP addresses ('{cleaned}') are not allowed. Enter a domain name instead."
        )

    if not is_valid_domain(cleaned):
        raise InvalidDomainError(
            f"'{raw_input.strip()}' is not a valid domain name (e.g., example.com)."
        )

    return cleaned


def _parse_hosts_line(line: str) -> tuple[str | None, list[str], bool, str]:
    """Parse one hosts-file line into (ip, hostnames, is_blocker_entry, blocked_at)."""
    code_part, sep, comment_part = line.partition("#")
    is_blocker = bool(sep) and MARKER_TAG in comment_part

    blocked_at = ""
    if is_blocker and "|" in comment_part:
        _, _, ts_part = comment_part.partition("|")
        blocked_at = ts_part.strip()

    tokens = code_part.split()
    if len(tokens) < 2:
        return None, [], is_blocker, blocked_at

    ip = tokens[0]
    hosts = [token.lower() for token in tokens[1:]]
    return ip, hosts, is_blocker, blocked_at


class WebsiteBlocker:
    """High-level manager for blocking, unblocking, and inspecting websites."""

    def __init__(self, storage: HostsStorage | None = None) -> None:
        self.storage = storage if storage is not None else HostsStorage()

    @classmethod
    def from_paths(
        cls,
        hosts_path: str | Path,
        backup_path: str | Path | None = None,
    ) -> WebsiteBlocker:
        """Convenience constructor accepting hosts and optional backup file paths."""
        return cls(HostsStorage(hosts_path=hosts_path, backup_path=backup_path))

    def block_website(self, raw_domain: str) -> list[str]:
        """Block both root and www versions of *raw_domain* by redirecting to 127.0.0.1.

        Returns the list of hostnames newly added to the hosts file.
        Raises InvalidDomainError or DuplicateDomainError on invalid/duplicate input.
        """
        domain = validate_domain(raw_domain)
        targets = [domain, f"www.{domain}"]

        lines = self.storage.read_lines()

        existing_redirected_hosts: set[str] = set()
        for line in lines:
            ip, hosts, is_blocker, _ = _parse_hosts_line(line)
            if ip in (REDIRECT_IP, "0.0.0.0") or is_blocker:
                existing_redirected_hosts.update(hosts)

        hosts_to_add = [h for h in targets if h not in existing_redirected_hosts]
        if not hosts_to_add:
            raise DuplicateDomainError(
                f"'{domain}' (and www.{domain}) is already blocked."
            )

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        new_lines = list(lines)
        for host in hosts_to_add:
            new_lines.append(f"{REDIRECT_IP} {host} {BLOCKER_MARKER} | {timestamp}")

        self.storage.write_lines(new_lines, create_backup_first=True)
        return hosts_to_add

    def unblock_website(self, raw_domain: str) -> list[str]:
        """Unblock both root and www versions of *raw_domain*.

        Preserves localhost and all unrelated hosts-file lines.
        Returns the list of hostnames removed.
        """
        domain = validate_domain(raw_domain)
        targets = {domain, f"www.{domain}"}

        lines = self.storage.read_lines()
        updated_lines: list[str] = []
        removed_hosts: list[str] = []

        for line in lines:
            ip, hosts, is_blocker, _ = _parse_hosts_line(line)
            if ip is None:
                updated_lines.append(line)
                continue

            matched = [h for h in hosts if h in targets]
            if not matched:
                updated_lines.append(line)
                continue

            # Only remove redirect entries (or blocker-managed lines); keep unrelated mappings.
            if not is_blocker and ip not in (REDIRECT_IP, "0.0.0.0", "::1"):
                updated_lines.append(line)
                continue

            remaining = [h for h in hosts if h not in targets or h in _RESERVED_HOSTS]
            removed_hosts.extend(h for h in matched if h not in _RESERVED_HOSTS)

            if remaining:
                # Preserve any non-target hosts (such as localhost) on the same line.
                _, sep, comment_part = line.partition("#")
                rebuilt = f"{ip} {' '.join(remaining)}"
                if sep:
                    rebuilt = f"{rebuilt} #{comment_part}"
                updated_lines.append(rebuilt)

        if not removed_hosts:
            raise DomainNotBlockedError(f"'{domain}' is not currently blocked.")

        self.storage.write_lines(updated_lines, create_backup_first=True)
        return removed_hosts

    def unblock_all(self) -> int:
        """Remove all blocker-created entries while preserving localhost and system entries.

        Returns the number of redirect entries removed.
        """
        lines = self.storage.read_lines()
        updated_lines: list[str] = []
        removed_count = 0

        for line in lines:
            ip, hosts, is_blocker, _ = _parse_hosts_line(line)
            if is_blocker and ip is not None:
                preserved_hosts = [h for h in hosts if h in _RESERVED_HOSTS]
                if preserved_hosts:
                    updated_lines.append(f"{ip} {' '.join(preserved_hosts)}")
                    removed_count += len(hosts) - len(preserved_hosts)
                else:
                    removed_count += max(1, len(hosts))
            else:
                updated_lines.append(line)

        if removed_count > 0:
            self.storage.write_lines(updated_lines, create_backup_first=True)

        return removed_count

    def get_blocked_records(self) -> list[BlockedWebsiteRecord]:
        """Return detailed records for all blocker-managed websites sorted alphabetically."""
        lines = self.storage.read_lines()
        grouped: dict[str, dict[str, object]] = {}

        for index, line in enumerate(lines):
            ip, hosts, is_blocker, blocked_at = _parse_hosts_line(line)
            if not is_blocker or ip is None:
                continue

            for host in hosts:
                if host in _RESERVED_HOSTS:
                    continue
                root = host[4:] if host.startswith("www.") else host
                if root not in grouped:
                    grouped[root] = {
                        "entries": [],
                        "blocked_at": blocked_at,
                        "order_index": index,
                    }
                entries = grouped[root]["entries"]
                if isinstance(entries, list) and host not in entries:
                    entries.append(host)
                if blocked_at:
                    grouped[root]["blocked_at"] = blocked_at
                grouped[root]["order_index"] = index

        records = [
            BlockedWebsiteRecord(
                domain=domain,
                entries=tuple(info["entries"]),  # type: ignore[arg-type]
                entry_count=len(info["entries"]),  # type: ignore[arg-type]
                blocked_at=str(info["blocked_at"]),
                order_index=int(info["order_index"]),  # type: ignore[arg-type]
            )
            for domain, info in grouped.items()
        ]
        records.sort(key=lambda record: record.domain)
        return records

    def get_blocked_websites(self) -> list[str]:
        """Return a sorted list of unique blocked root domains."""
        return [record.domain for record in self.get_blocked_records()]

    def get_hosts_summary(self) -> dict[str, object]:
        """Return counts and recent-block information for the dashboard and analytics."""
        lines = self.storage.read_lines()
        records = self.get_blocked_records()

        total_redirect_entries = 0
        system_entries = 0
        comment_lines = 0
        blank_lines = 0

        for line in lines:
            stripped = line.strip()
            if not stripped:
                blank_lines += 1
                continue
            if stripped.startswith("#"):
                comment_lines += 1
                continue
            ip, hosts, is_blocker, _ = _parse_hosts_line(line)
            if ip is None:
                continue
            if is_blocker:
                total_redirect_entries += len(hosts)
            else:
                system_entries += 1

        recent_records = sorted(
            records,
            key=lambda record: (record.blocked_at, record.order_index),
            reverse=True,
        )

        return {
            "total_blocked_domains": len(records),
            "total_redirect_entries": total_redirect_entries,
            "system_entries": system_entries,
            "comment_lines": comment_lines,
            "blank_lines": blank_lines,
            "total_lines": len(lines),
            "most_recent_domains": [record.domain for record in recent_records],
            "records": records,
        }
