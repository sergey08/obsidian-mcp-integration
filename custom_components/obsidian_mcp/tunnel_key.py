"""Private tunnel runtime key provisioning and rotation; never logs secrets."""
from pathlib import Path

from .private_files import write_private_file


class TunnelKeyError(Exception):
    pass


def validate_runtime_key(raw):
    if not isinstance(raw, (str, bytes)):
        raise TunnelKeyError("Invalid tunnel key")
    secret = raw.encode("utf-8") if isinstance(raw, str) else raw
    if not 12 <= len(secret) <= 8192 or any(ch in secret for ch in (b"\x00", b"\r", b"\n")):
        raise TunnelKeyError("Invalid tunnel key size or format")
    return secret


def store_runtime_key(raw, base, *, replace=False):
    secret = validate_runtime_key(raw)
    try:
        write_private_file(Path(base) / "tunnel/api-key", secret, replace=replace)
    except (FileExistsError, ValueError):
        raise TunnelKeyError("Runtime key already exists or credential path is unsafe") from None
    return "Tunnel runtime key stored privately. Add a verified official client executable and Tunnel ID before enabling the tunnel."
