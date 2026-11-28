"""
Portalcrane - administration CLI

Run in the container as the unprivileged user:

    docker exec -u portalcrane <container> portalcrane-admin reset-password

or, in a development checkout, from the backend directory:

    uv run python -m app.cli reset-password
"""

import argparse
import os
import sys

from .config import get_settings
from .core.bootstrap import reset_admin_password

PROG = "portalcrane-admin"

# Exit codes
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


def _reset_password() -> int:
    """Generate a new admin password, persist its hash and print it once."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        # A hash written by root would be unreadable by the backend, which
        # runs as the portalcrane user: the admin could no longer log in.
        print(
            f"{PROG}: do not run as root; use: docker exec -u portalcrane <container> "
            f"{PROG} reset-password",
            file=sys.stderr,
        )
        return EXIT_USAGE
    password = reset_admin_password()
    if password is None:
        print(f"{PROG}: could not write the admin password hash", file=sys.stderr)
        return EXIT_ERROR
    username = get_settings().admin_username
    print(f"New password for the built-in admin account {username!r}:")
    print(password)
    print("It is shown only once and applies at once, without a restart.")
    print("It must be changed at the first login.")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """Parse *argv* and run the requested administration command."""
    parser = argparse.ArgumentParser(prog=PROG, description="Portalcrane administration.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "reset-password",
        help="generate a new password for the built-in admin account and print it",
    )
    args = parser.parse_args(argv)
    if args.command == "reset-password":
        return _reset_password()
    parser.error(f"unknown command {args.command!r}")
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
