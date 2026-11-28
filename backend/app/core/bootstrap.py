"""
Portalcrane - Startup bootstrap
First-launch initialization of the built-in admin credentials and the JWT
signing secret.

Admin password: it is never generated at startup nor written to the logs. The
operator sets it with the CLI (``portalcrane-admin reset-password``, see
app/cli.py), which generates a secure password, persists its bcrypt hash under
DATA_DIR and prints the password on its own output. Until then the built-in
admin account cannot log in. The password is not configurable through the
environment.

Secret key: when SECRET_KEY is left empty, a random value is generated
and persisted under DATA_DIR so JWTs survive restarts. In the container the
entrypoint generates and exports the same file before any process starts (the
embedded registry needs it too); this Python-side resolution is the fallback
for direct/dev runs.

The default user is "admin"; deployments no longer need to define ADMIN_USERNAME,
ADMIN_PASSWORD or SECRET_KEY.
"""

import logging
import os
import secrets
import string
from pathlib import Path

from ..config import DATA_DIR, Settings
from .password_policy import password_policy_errors
from .security import (
    ADMIN_HASH_FILE,
    ADMIN_MUST_CHANGE_FILE,
    hash_password,
    set_admin_password_hash,
)

logger = logging.getLogger(__name__)


# Persisted JWT signing secret (shared with the container entrypoint).
_SECRET_KEY_FILE = Path(f"{DATA_DIR}/secret_key")

# Length of the generated one-time admin password.
_GENERATED_PASSWORD_LENGTH = 24

# Symbols of generated passwords: none needs quoting in a shell or a URL.
_GENERATED_PASSWORD_SYMBOLS = "-_.+=%"


def _generate_password(length: int = _GENERATED_PASSWORD_LENGTH) -> str:
    """Return a cryptographically secure password that follows the password policy."""
    alphabet = string.ascii_letters + string.digits + _GENERATED_PASSWORD_SYMBOLS
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if not password_policy_errors(password):
            return password


def _write_secret_file(path: Path, content: str) -> bool:
    """Persist *content* to *path* with owner-only permissions.

    Returns True on success, False when the filesystem rejects the write
    (e.g. a read-only volume) — the caller decides how to degrade.
    """
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Created with mode 0600 (never readable by others, even briefly), then
        # renamed over *path*: a concurrent reader (a login in another worker)
        # sees the old or the new content, never a partial file.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(content)
        os.replace(tmp, path)
        return True
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        logger.error("Could not persist %s: %s", path, exc)
        return False


def ensure_secret_key(settings: Settings) -> None:
    """Resolve the JWT signing secret, generating & persisting one on first run.

    Precedence:
      1. SECRET_KEY set in the environment → used as-is.
      2. A persisted secret exists under DATA_DIR → reused.
      3. Neither → generate, persist, and continue.

    In the container the entrypoint already writes the persisted file and
    exports SECRET_KEY, so case 1 normally applies; this covers direct runs.
    """
    if settings.secret_key:
        return

    try:
        if _SECRET_KEY_FILE.exists():
            stored = _SECRET_KEY_FILE.read_text().strip()
            if stored:
                settings.secret_key = stored
                logger.info("SECRET_KEY loaded from %s.", _SECRET_KEY_FILE)
                return
    except OSError as exc:
        logger.warning("Could not read persisted SECRET_KEY: %s", exc)

    key = secrets.token_hex(32)
    settings.secret_key = key
    if _write_secret_file(_SECRET_KEY_FILE, key):
        logger.warning("Generated a new SECRET_KEY and stored it in %s.", _SECRET_KEY_FILE)
    else:
        logger.error(
            "Generated a transient SECRET_KEY — it could not be persisted, so "
            "all sessions will be invalidated on the next restart."
        )


def ensure_admin_credentials(settings: Settings) -> None:
    """Check at startup that the built-in admin account has a password.

    The hash itself is read from ADMIN_HASH_FILE at each login (see
    core/security.py). When it is missing, log how to set the password with
    the CLI: no password is generated here, so none is ever written to the
    logs.
    """
    try:
        if ADMIN_HASH_FILE.read_text().strip():
            logger.info("Admin password hash found in %s.", ADMIN_HASH_FILE)
            return
    except OSError:
        pass
    logger.warning(
        "No password is set for the built-in admin account %r: it cannot log in. "
        "Set one with `portalcrane-admin reset-password` "
        "(in the container: docker exec -u portalcrane <container> portalcrane-admin "
        "reset-password).",
        settings.admin_username,
    )


def reset_admin_password() -> str | None:
    """Generate a new password for the built-in admin account and persist it.

    The admin must change it at its next login. Returns the plain-text
    password, to be shown once to the operator by the CLI, or None when its
    hash could not be written under DATA_DIR.
    """
    password = _generate_password()
    if not set_admin_password(password, must_change=True):
        return None
    return password


def set_admin_password(password: str, *, must_change: bool) -> bool:
    """Change the built-in admin password (password change endpoints and CLI).

    Hashes *password* and persists it under DATA_DIR: every worker reads it at
    the next login, and it survives restarts. The in-memory copy only serves
    this process when the file cannot be read.

    *must_change* is True when the password was not chosen by the admin itself
    (CLI reset, change by another administrator): the admin must then change
    it before doing anything else. The flag is written before the hash, so the
    new password is never usable without it.

    Returns True on success, False when the hash or the flag could not be
    persisted (e.g. a read-only volume) — the caller should surface this as an
    error rather than silently accept a change that will be lost on the next
    restart.
    """
    if must_change and not _write_secret_file(ADMIN_MUST_CHANGE_FILE, "1"):
        return False
    hashed = hash_password(password)
    set_admin_password_hash(hashed)
    if not _write_secret_file(ADMIN_HASH_FILE, hashed):
        return False
    if not must_change:
        try:
            ADMIN_MUST_CHANGE_FILE.unlink(missing_ok=True)
        except OSError as exc:
            logger.error("Could not remove %s: %s", ADMIN_MUST_CHANGE_FILE, exc)
            return False
    return True
