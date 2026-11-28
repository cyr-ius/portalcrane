"""
Portalcrane - Password policy

Rules every local password must follow (built-in admin and local users),
checked on each password change, user creation and password reset:

- at least MIN_LENGTH characters;
- at least one lowercase letter, one uppercase letter, one digit and one
  non-alphanumeric character;
- at most MAX_BYTES bytes in UTF-8 (bcrypt ignores what follows).

The frontend shows the same rules while the user types
(frontend/src/app/core/helpers/password-policy.ts): keep both in sync.
The backend check is the authoritative one.
"""

MIN_LENGTH = 12
MAX_BYTES = 72


def password_policy_errors(password: str) -> list[str]:
    """Return the rules *password* breaks, as English sentences (empty when valid)."""
    errors: list[str] = []
    if len(password) < MIN_LENGTH:
        errors.append(f"at least {MIN_LENGTH} characters")
    if len(password.encode("utf-8")) > MAX_BYTES:
        errors.append(f"at most {MAX_BYTES} bytes")
    if not any(c.islower() for c in password):
        errors.append("a lowercase letter")
    if not any(c.isupper() for c in password):
        errors.append("an uppercase letter")
    if not any(c.isdigit() for c in password):
        errors.append("a digit")
    if all(c.isalnum() for c in password):
        errors.append("a non-alphanumeric character")
    return errors


def check_password_policy(password: str) -> str:
    """Return *password* when it follows the policy, else raise ValueError.

    Meant for Pydantic field validators: the message lists the broken rules.
    """
    errors = password_policy_errors(password)
    if errors:
        raise ValueError("Password must contain " + ", ".join(errors))
    return password
