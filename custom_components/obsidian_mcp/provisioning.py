"""Preflight configuration and commit credential changes without leaking secrets."""

import os
from pathlib import Path
import tempfile
from threading import Lock

from .couchdb_check import check_couchdb
from .private_files import write_private_file
from .runtime import Storage
from .settings_import import SettingsImportError, validate_settings_json
from .tunnel_key import validate_runtime_key

_LOCK = Lock()
SETTINGS_FILE = "settings/livesync-operativo.json"
KEY_FILE = "tunnel/api-key"
_AUTH_FIELDS = {"couchDB_USER", "couchDB_PASSWORD"}


def _existing(target):
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError("Unsafe credential path")
    if target.exists():
        if not target.is_file():
            raise ValueError("Unsafe credential file")
        return target.read_bytes()
    return None


def provision_and_check(base, values, settings="", tunnel_key="", replace_settings=False):
    """Validate all inputs before publishing; retain old files on a failed write.

    An existing LiveSync database can only receive credential changes here.
    Changing its target, encryption or other replication parameters requires
    a separate migration to avoid reusing incompatible local replication state.
    """
    base = Path(base)
    with _LOCK:
        changes = {}
        original = {}
        if settings:
            raw = settings.encode()
            candidate = validate_settings_json(raw)
            target = base / SETTINGS_FILE
            previous = _existing(target)
            if previous is not None:
                if not replace_settings:
                    raise SettingsImportError("Confirm replacement of the existing LiveSync settings")
                old = validate_settings_json(previous)
                if ({k: v for k, v in old.items() if k not in _AUTH_FIELDS}
                        != {k: v for k, v in candidate.items() if k not in _AUTH_FIELDS}):
                    raise SettingsImportError(
                        "Changing LiveSync database or replication settings requires a separate migration"
                    )
            changes["settings"] = (target, raw)
            original["settings"] = previous
        elif replace_settings:
            raise SettingsImportError("Enter new LiveSync settings before confirming replacement")
        if tunnel_key:
            raw = validate_runtime_key(tunnel_key)
            target = base / KEY_FILE
            previous = _existing(target)
            if raw != previous:
                changes["key"] = (target, raw)
                original["key"] = previous

        if not changes:
            return Storage.check(base, values)
        if base.is_symlink():
            raise ValueError("Unsafe credential directory")
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".provision-", dir=base) as temporary:
            staged = {}
            for name, (_, raw) in changes.items():
                target = Path(temporary) / name
                write_private_file(target, raw)
                staged[name] = target
            storage = Storage.check(base, values, staged)
            if "settings" in staged and original["settings"] is not None:
                check_couchdb(staged["settings"])
            committed = []
            try:
                for name, (target, raw) in changes.items():
                    write_private_file(target, raw, replace=original[name] is not None)
                    committed.append(name)
            except (OSError, ValueError):
                for name in reversed(committed):
                    target, _ = changes[name]
                    previous = original[name]
                    if previous is None:
                        target.unlink(missing_ok=True)
                    else:
                        write_private_file(target, previous, replace=True)
                raise
            return storage
