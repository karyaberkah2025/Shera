from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class FileReadCapability:
    """Opaque, host-minted authority to read text below one project root."""
    _root: Path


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
