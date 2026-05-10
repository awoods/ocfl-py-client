"""Spec-defined constants for OCFL 1.1."""

OCFL_SPEC_VERSION = "1.1"

OBJECT_NAMASTE_FILENAME = "0=ocfl_object_1.1"
OBJECT_NAMASTE_CONTENT = "ocfl_object_1.1\n"
ROOT_NAMASTE_FILENAME = "0=ocfl_1.1"
ROOT_NAMASTE_CONTENT = "ocfl_1.1\n"

INVENTORY_FILENAME = "inventory.json"
INVENTORY_TYPE = "https://ocfl.io/1.1/spec/#inventory"

DEFAULT_CONTENT_DIR = "content"
DEFAULT_DIGEST_ALGORITHM = "sha512"

# Algorithms supported for content-addressing (spec §3.4).
SUPPORTED_CONTENT_DIGESTS: frozenset[str] = frozenset({"sha512", "sha256"})

# Algorithms supported in fixity blocks (spec §3.4 controlled vocabulary).
FIXITY_DIGESTS: frozenset[str] = frozenset(
    {"md5", "sha1", "sha256", "sha512", "blake2b-512"}
)

STAGING_DIR_PREFIX = "_staging_"
TMP_INVENTORY_FILENAME = "tmp_inventory.json"
