"""Exception hierarchy for the OCFL client.

Errors carry an optional `code` matching an OCFL 1.1 validation code (e.g.
``"E007"``) when the failure maps to a specific spec clause. The code is
informational — it is not part of the exception identity.
"""

from __future__ import annotations


class OcflError(Exception):
    """Base class for all library errors."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code

    def __str__(self) -> str:
        msg = super().__str__()
        return f"[{self.code}] {msg}" if self.code else msg


class PathError(OcflError):
    """A logical or content path violates spec path-safety rules."""


class InventoryError(OcflError):
    """An inventory document is malformed or fails a spec constraint."""


class StorageError(OcflError):
    """A storage root is missing, malformed, or a layout extension disagrees."""


class ObjectNotFoundError(OcflError):
    """No OCFL object exists at the resolved location for the given id."""


class ObjectExistsError(OcflError):
    """Tried to create an object whose storage path is already occupied."""


class VersionError(OcflError):
    """A version identifier is invalid or inconsistent with the object state."""
