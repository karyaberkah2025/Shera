from __future__ import annotations

import os
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path


MAX_WRITE_TEXT_BYTES = 1024 * 1024


@dataclass(frozen=True, slots=True)
class FileReadCapability:
    """Opaque, host-minted authority to read text below one project root."""
    _root: Path


@dataclass(frozen=True, slots=True)
class FileWriteCapability:
    """Opaque, broker-issued authority to atomically replace text files below one root."""
    _root: Path
    _issuer: object


class FilesystemReadBroker:
    """Fail-closed filesystem broker: only scoped UTF-8 read_text is exposed."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("filesystem capability root must be a directory")

    def mint(self) -> FileReadCapability:
        return FileReadCapability(self.root)

    def read_text(self, capability: FileReadCapability, path: str) -> str:
        if not isinstance(capability, FileReadCapability):
            raise PermissionError("invalid host FileReadCap")
        if capability._root != self.root:
            raise PermissionError("FileReadCap scope mismatch")
        if not isinstance(path, str) or not path:
            raise PermissionError("FileReadCap scope rejects an empty path")
        candidate = (self.root / path).resolve(strict=True)
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise PermissionError("FileReadCap scope escape rejected") from exc
        if not candidate.is_file():
            raise PermissionError("FileReadCap read_text requires a regular file")
        return candidate.read_text(encoding="utf-8")


class FilesystemWriteBroker:
    """Scoped UTF-8 writer using no-follow directory handles and atomic replacement.

    Parent directories must already exist. The broker never creates directories,
    follows symlinks, or exposes arbitrary filesystem operations.
    """

    def __init__(self, root: str | Path, max_bytes: int = MAX_WRITE_TEXT_BYTES) -> None:
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("filesystem capability root must be a directory")
        if type(max_bytes) is not int or max_bytes < 0:
            raise ValueError("max_bytes must be a non-negative integer")
        self.max_bytes = max_bytes
        self._issuer = object()

    def mint(self) -> FileWriteCapability:
        return FileWriteCapability(self.root, self._issuer)

    def _relative_parts(self, path: str) -> list[str]:
        if not isinstance(path, str) or not path or "\x00" in path:
            raise PermissionError("FileWriteCap rejects an empty or invalid path")
        if path.startswith("/") or "\\" in path or (len(path) >= 2 and path[1] == ":"):
            raise PermissionError("FileWriteCap requires a relative path")
        parts = path.split("/")
        if any(part in ("", ".", "..") or ":" in part for part in parts):
            raise PermissionError("FileWriteCap scope escape rejected")
        return parts

    def write_text(self, capability: FileWriteCapability, path: str, content: str) -> bool:
        if not isinstance(capability, FileWriteCapability):
            raise PermissionError("invalid host FileWriteCap")
        if capability._root != self.root or capability._issuer is not self._issuer:
            raise PermissionError("FileWriteCap scope or issuer mismatch")
        if not isinstance(content, str):
            raise PermissionError("FileWriteCap write_text requires Text")
        try:
            payload = content.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise PermissionError("FileWriteCap content must be valid UTF-8") from exc
        if len(payload) > self.max_bytes:
            raise PermissionError(
                f"FileWriteCap content exceeds the {self.max_bytes}-byte limit"
            )
        parts = self._relative_parts(path)

        nofollow = getattr(os, "O_NOFOLLOW", None)
        directory = getattr(os, "O_DIRECTORY", None)
        required_dirfd = (os.open, os.stat, os.unlink, os.rename)
        if (
            nofollow is None
            or directory is None
            or any(operation not in os.supports_dir_fd for operation in required_dirfd)
        ):
            raise PermissionError("platform lacks safe no-follow directory operations")

        root_fd = None
        parent_fd = None
        temp_fd = None
        temp_name = None
        try:
            root_fd = os.open(
                self.root,
                os.O_RDONLY | directory | nofollow | getattr(os, "O_CLOEXEC", 0),
            )
            parent_fd = os.dup(root_fd)
            for component in parts[:-1]:
                next_fd = os.open(
                    component,
                    os.O_RDONLY | directory | nofollow | getattr(os, "O_CLOEXEC", 0),
                    dir_fd=parent_fd,
                )
                os.close(parent_fd)
                parent_fd = next_fd

            target_name = parts[-1]
            try:
                existing = os.stat(target_name, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                existing = None
            if existing is not None:
                if stat.S_ISLNK(existing.st_mode):
                    raise PermissionError("FileWriteCap rejects a symlink target")
                if not stat.S_ISREG(existing.st_mode):
                    raise PermissionError("FileWriteCap may replace only a regular file")

            temp_name = ".shera-write-" + secrets.token_hex(16) + ".tmp"
            temp_fd = os.open(
                temp_name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | nofollow
                | getattr(os, "O_CLOEXEC", 0),
                0o600,
                dir_fd=parent_fd,
            )
            offset = 0
            while offset < len(payload):
                written = os.write(temp_fd, payload[offset:])
                if written <= 0:
                    raise OSError("short write while storing Text")
                offset += written
            os.fsync(temp_fd)
            completed_fd = temp_fd
            temp_fd = None
            os.close(completed_fd)

            os.replace(
                temp_name,
                target_name,
                src_dir_fd=parent_fd,
                dst_dir_fd=parent_fd,
            )
            temp_name = None
            return True
        except PermissionError:
            raise
        except Exception as exc:
            raise PermissionError(f"FileWriteCap write failed: {exc}") from exc
        finally:
            if temp_fd is not None:
                os.close(temp_fd)
            if temp_name is not None and parent_fd is not None:
                try:
                    os.unlink(temp_name, dir_fd=parent_fd)
                except FileNotFoundError:
                    pass
            if parent_fd is not None:
                os.close(parent_fd)
            if root_fd is not None:
                os.close(root_fd)
