"""Validate and safely provision LiveSync CLI settings without logging secrets."""
import json
from pathlib import Path

from .private_files import write_private_file

MAX_SETTINGS_BYTES = 131072


class SettingsImportError(Exception):
    pass


def validate_settings_json(raw):
    if not isinstance(raw, (bytes, bytearray)) or not 0 < len(raw) <= MAX_SETTINGS_BYTES:
        raise SettingsImportError("Invalid settings file size")
    try:
        obj = json.loads(raw)
    except (UnicodeDecodeError, ValueError):
        raise SettingsImportError("Invalid JSON settings") from None
    if not isinstance(obj, dict) or not obj:
        raise SettingsImportError("Expected a non-empty settings JSON object")
    return obj


def import_settings_json(raw, base, *, replace=False):
    validate_settings_json(raw)
    target = Path(base) / "settings/livesync-operativo.json"
    try:
        write_private_file(target, raw, replace=replace)
    except (FileExistsError, ValueError):
        raise SettingsImportError("Settings already exist or credential path is unsafe") from None
    return "Settings file stored securely. Verify compatibility and CouchDB before enabling LiveSync."
