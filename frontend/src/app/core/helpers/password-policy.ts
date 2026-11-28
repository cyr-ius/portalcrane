/**
 * Portalcrane - Password policy
 *
 * Same rules as the backend (backend/app/core/password_policy.py): keep both in
 * sync. These checks only guide the user while typing; the backend validates
 * every password again and is the authoritative check.
 */
import { PathKind, SchemaPath, SchemaPathRules, validate } from '@angular/forms/signals';

/** Minimum number of characters. */
export const PASSWORD_MIN_LENGTH = 12;

/** Maximum size in UTF-8 bytes (bcrypt ignores what follows). */
export const PASSWORD_MAX_BYTES = 72;

/** One rule of the policy, with the translation key of its label. */
export interface PasswordRule {
  readonly id: 'length' | 'maxBytes' | 'lowercase' | 'uppercase' | 'digit' | 'symbol';
  readonly labelKey: string;
  readonly test: (password: string) => boolean;
}

const utf8 = new TextEncoder();

/** Rules shown to the user, in display order. */
export const PASSWORD_RULES: readonly PasswordRule[] = [
  {
    id: 'length',
    labelKey: 'PASSWORD_POLICY.MIN_LENGTH',
    test: p => [...p].length >= PASSWORD_MIN_LENGTH,
  },
  { id: 'lowercase', labelKey: 'PASSWORD_POLICY.LOWERCASE', test: p => /\p{Ll}/u.test(p) },
  { id: 'uppercase', labelKey: 'PASSWORD_POLICY.UPPERCASE', test: p => /\p{Lu}/u.test(p) },
  // Unicode decimal digit category, like Python's str.isdigit() on the backend
  { id: 'digit', labelKey: 'PASSWORD_POLICY.DIGIT', test: p => /\p{Nd}/u.test(p) }, // codespell:ignore
  {
    id: 'symbol',
    labelKey: 'PASSWORD_POLICY.SYMBOL',
    test: p => /[^\p{L}\p{N}]/u.test(p),
  },
  {
    id: 'maxBytes',
    labelKey: 'PASSWORD_POLICY.MAX_BYTES',
    test: p => utf8.encode(p).length <= PASSWORD_MAX_BYTES,
  },
];

/** True when *password* follows every rule of the policy. */
export function isPasswordValid(password: string): boolean {
  return PASSWORD_RULES.every(rule => rule.test(password));
}

/**
 * Signal Forms validator: *path* must follow the password policy.
 * With `optional`, an empty value is accepted (e.g. "leave empty to keep").
 */
export function passwordPolicy<TPathKind extends PathKind = PathKind.Root>(
  path: SchemaPath<string, SchemaPathRules.Supported, TPathKind>,
  message: string,
  options: { optional?: boolean } = {}
): void {
  validate(path, ({ value }) => {
    const password = value();
    if ((options.optional && password === '') || isPasswordValid(password)) {
      return undefined;
    }
    return { kind: 'passwordPolicy', message };
  });
}

/** Signal Forms validator: *confirmation* must equal the value of *password*. */
export function passwordConfirmation<TPathKind extends PathKind = PathKind.Root>(
  confirmation: SchemaPath<string, SchemaPathRules.Supported, TPathKind>,
  password: SchemaPath<string, SchemaPathRules.Supported, TPathKind>,
  message: string
): void {
  validate(confirmation, ({ value, valueOf }) =>
    value() === valueOf(password) ? undefined : { kind: 'passwordMismatch', message }
  );
}
