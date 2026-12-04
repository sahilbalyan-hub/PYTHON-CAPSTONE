"""Storage, backup, and Windows privilege utilities for the Website Blocker.

This module relies strictly on Python's standard library and handles reading,
backing up, writing, and restoring the hosts file safely.
"""

from __future__ import annotations

import ctypes
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable

DEFAULT_WINDOWS_HOSTS_PATH = Path(r"C:\Windows\System32\drivers\etc\hosts")
DEFAULT_BACKUP_FILENAME = "hosts.bak"


class HostsStorageError(Exception):
    """Base exception for hosts-file storage operations."""


class HostsFileNotFoundError(HostsStorageError, FileNotFoundError):
    """Raised when the target hosts file does not exist."""


class BackupFileNotFoundError(HostsStorageError, FileNotFoundError):
    """Raised when attempting to restore from a missing hosts.bak file."""


class HostsPermissionError(HostsStorageError, PermissionError):
    """Raised when the process lacks permissions to modify the hosts or backup file."""


def is_admin() -> bool:
    """Return True if the current process has administrator/root privileges."""
    if os.name == "nt":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except OSError:
            return False
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid() == 0) if geteuid is not None else False


def admin_explanation() -> str:
    """Return a clear explanation of when Windows administrator privileges are needed."""
    return (
        "Administrator privileges are required to modify the Windows hosts file "
        f"({DEFAULT_WINDOWS_HOSTS_PATH}) or create backups inside System32.\n\n"
        "You can still view currently blocked sites, test validation, or switch to "
        "Sample Hosts mode without administrator rights. To block sites system-wide, "
        "right-click PowerShell/Terminal or the app shortcut and choose 'Run as administrator'."
    )


class HostsStorage:
    """Manages safe reading, writing, and backup/restore of a hosts file."""

    def __init__(
        self,
        hosts_path: str | Path = DEFAULT_WINDOWS_HOSTS_PATH,
        backup_path: str | Path | None = None,
    ) -> None:
        self.hosts_path = Path(hosts_path)
        self.backup_path = (
            Path(backup_path)
            if backup_path is not None
            else self.hosts_path.with_name(DEFAULT_BACKUP_FILENAME)
        )

    def read_text(self) -> str:
        """Read and return the full text of the hosts file."""
        if not self.hosts_path.exists():
            raise HostsFileNotFoundError(
                f"Hosts file not found at: {self.hosts_path}"
            )
        try:
            raw = self.hosts_path.read_bytes()
        except FileNotFoundError as exc:
            raise HostsFileNotFoundError(
                f"Hosts file not found at: {self.hosts_path}"
            ) from exc
        except PermissionError as exc:
            raise HostsPermissionError(
                f"Permission denied reading hosts file '{self.hosts_path}'. {admin_explanation()}"
            ) from exc
        except OSError as exc:
            raise HostsStorageError(
                f"Failed to read hosts file '{self.hosts_path}': {exc}"
            ) from exc

        for encoding in ("utf-8-sig", "utf-8", "cp1252"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    def read_lines(self) -> list[str]:
        """Read the hosts file as a list of lines without trailing newline characters."""
        content = self.read_text()
        return content.splitlines()

    def create_backup(self, overwrite: bool = False) -> Path:
        """Create a hosts.bak backup using shutil.copy2 before modifying the hosts file.

        By default (overwrite=False), an existing backup is preserved so that
        the original pre-blocker hosts file remains available for restoration.
        """
        if not self.hosts_path.exists():
            raise HostsFileNotFoundError(
                f"Cannot create backup because hosts file does not exist: {self.hosts_path}"
            )

        if self.backup_path.exists() and not overwrite:
            return self.backup_path

        try:
            self.backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.hosts_path, self.backup_path)
        except FileNotFoundError as exc:
            raise HostsFileNotFoundError(
                f"Cannot create backup; file not found: {exc}"
            ) from exc
        except PermissionError as exc:
            raise HostsPermissionError(
                f"Permission denied creating backup at '{self.backup_path}'. "
                f"{admin_explanation()}"
            ) from exc
        except OSError as exc:
            raise HostsStorageError(
                f"Failed to create backup at '{self.backup_path}': {exc}"
            ) from exc

        return self.backup_path

    def write_lines(
        self,
        lines: Iterable[str],
        create_backup_first: bool = True,
    ) -> None:
        """Write lines back to the hosts file, creating a backup beforehand if enabled."""
        if not self.hosts_path.exists():
            raise HostsFileNotFoundError(
                f"Cannot write because hosts file does not exist: {self.hosts_path}"
            )

        if create_backup_first:
            self.create_backup(overwrite=False)

        line_list = list(lines)
        payload = "\n".join(line_list) + ("\n" if line_list else "")

        try:
            with self.hosts_path.open("w", encoding="utf-8") as handle:
                handle.write(payload)
        except FileNotFoundError as exc:
            raise HostsFileNotFoundError(
                f"Hosts file not found during write: {self.hosts_path}"
            ) from exc
        except PermissionError as exc:
            raise HostsPermissionError(
                f"Permission denied writing to '{self.hosts_path}'. {admin_explanation()}"
            ) from exc
        except OSError as exc:
            raise HostsStorageError(
                f"Failed to write hosts file '{self.hosts_path}': {exc}"
            ) from exc

    def restore_backup(self) -> Path:
        """Restore the hosts file from hosts.bak using shutil.copy2."""
        if not self.backup_path.exists():
            raise BackupFileNotFoundError(
                f"Backup file not found at: {self.backup_path}"
            )

        try:
            shutil.copy2(self.backup_path, self.hosts_path)
        except FileNotFoundError as exc:
            raise BackupFileNotFoundError(
                f"Backup restore failed; file not found: {exc}"
            ) from exc
        except PermissionError as exc:
            raise HostsPermissionError(
                f"Permission denied restoring '{self.hosts_path}' from '{self.backup_path}'. "
                f"{admin_explanation()}"
            ) from exc
        except OSError as exc:
            raise HostsStorageError(
                f"Failed to restore backup '{self.backup_path}': {exc}"
            ) from exc

        return self.hosts_path

    def has_backup(self) -> bool:
        """Return True if the backup file currently exists."""
        return self.backup_path.exists()

    def get_backup_info(self) -> dict[str, object]:
        """Return metadata about the backup file for UI status displays."""
        if not self.backup_path.exists():
            return {
                "exists": False,
                "path": str(self.backup_path),
                "size_bytes": 0,
                "modified_at": None,
            }
        try:
            stat = self.backup_path.stat()
            modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            return {
                "exists": True,
                "path": str(self.backup_path),
                "size_bytes": stat.st_size,
                "modified_at": modified,
            }
        except OSError:
            return {
                "exists": True,
                "path": str(self.backup_path),
                "size_bytes": 0,
                "modified_at": None,
            }
