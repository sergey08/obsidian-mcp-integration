"""Select only a preexisting Markdown vault in the mounted /share tree."""
from pathlib import Path

SHARED_ROOT = Path("/share")


def select_vault(configured_vault: str, default_vault: Path, shared_root: Path | None = None) -> Path:
    shared_root = SHARED_ROOT if shared_root is None else shared_root
    if not configured_vault or not configured_vault.strip():
        return default_vault
    root = shared_root.resolve(strict=True)
    vault = Path(configured_vault.strip())
    if ".." in vault.parts or "." in vault.parts:
        raise ValueError("Relative navigation segments are not allowed in vault_path")
    if not vault.is_absolute() or vault == shared_root or not vault.is_dir() or vault.is_symlink():
        raise ValueError("Vault must be an existing real subdirectory of /share")
    resolved = vault.resolve(strict=True)
    if resolved == root or not resolved.is_relative_to(root):
        raise ValueError("Vault path is outside /share")
    cursor = root
    for part in vault.relative_to(shared_root).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("Symlinked parent directories are not allowed")
    return resolved


def select_storage(options: dict, default_vault: Path, shared_root: Path | None = None) -> tuple[str, Path, bool]:
    shared_root = SHARED_ROOT if shared_root is None else shared_root
    """Resolve mode and folder; never start LiveSync while in local mode.

    Missing mode preserves 0.2.2 behavior. The original enable_livesync
    option remains authoritative for installations that already use it.
    """
    mode = str(options.get("storage_mode", "livesync")).strip()
    if mode not in ("livesync", "local"):
        raise ValueError("Invalid storage_mode")
    if mode == "local":
        path = str(options.get("vault_path", "")).strip()
        if not path:
            raise ValueError("Local mode requires vault_path inside /share")
        return mode, select_vault(path, default_vault, shared_root), False
    shared = str(options.get("livesync_shared_vault_path", "")).strip()
    if shared:
        if not options.get("enable_livesync", False):
            raise ValueError("Shared LiveSync vault requires enable_livesync")
        selected = select_vault(shared, default_vault, shared_root)
        if not any(selected.rglob("*.md")):
            raise ValueError("Shared LiveSync vault has no Markdown files; migrate first")
        return mode, selected, True
    return mode, default_vault, bool(options.get("enable_livesync", False))


def ensure_local_vault(configured_vault: str, shared_root: Path | None = None) -> Path:
    shared_root = SHARED_ROOT if shared_root is None else shared_root
    """Create the wizard's local vault folder if needed, then validate it.

    Only missing folders below the shared root are created, one component at
    a time, and symlinks are rejected exactly as in select_vault. An existing
    valid folder is reused untouched.
    """
    if not configured_vault or not configured_vault.strip():
        raise ValueError("Local mode requires vault_path inside /share")
    vault = Path(configured_vault.strip())
    if ".." in vault.parts or "." in vault.parts:
        raise ValueError("Relative navigation segments are not allowed in vault_path")
    if not vault.is_absolute() or vault == shared_root:
        raise ValueError("Vault must be an existing real subdirectory of /share")
    try:
        relative = vault.relative_to(shared_root)
    except ValueError:
        raise ValueError("Vault path is outside /share") from None
    if shared_root.is_symlink() or not shared_root.is_dir():
        raise ValueError("Vault must be an existing real subdirectory of /share")
    cursor = shared_root
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError("Symlinked parent directories are not allowed")
        if cursor.exists():
            if not cursor.is_dir():
                raise ValueError("Vault must be an existing real subdirectory of /share")
        else:
            cursor.mkdir(mode=0o755)
    return select_vault(configured_vault, vault, shared_root)
