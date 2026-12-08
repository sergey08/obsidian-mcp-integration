"""Write private credential files without exposing their content."""
import os
from pathlib import Path
import tempfile


def write_private_file(target: Path, raw: bytes, *, replace: bool = False):
    """Atomically publish a complete file, never follow a target symlink."""
    folder = target.parent
    if folder.is_symlink() or target.is_symlink():
        raise ValueError("Symlinked credential paths are not allowed")
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
    if target.exists() and (not target.is_file() or not replace):
        raise FileExistsError("Credential already exists")
    fd, temporary = tempfile.mkstemp(prefix=".credential-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        if target.is_symlink():
            raise ValueError("Symlinked credential paths are not allowed")
        if replace:
            os.replace(temporary, target)
        else:
            # Atomic no-overwrite publication, including concurrent imports.
            os.link(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
