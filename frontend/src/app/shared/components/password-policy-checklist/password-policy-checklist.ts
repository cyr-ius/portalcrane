/**
 * Portalcrane - Password policy checklist
 * Shows each rule of the password policy while the user types, ticked when it
 * is met, and (when a confirmation is given) whether both passwords match.
 * Display only: the form validators and the backend enforce the policy.
 */
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';

import {
  PASSWORD_MAX_BYTES,
  PASSWORD_MIN_LENGTH,
  PASSWORD_RULES,
} from '../../../core/helpers/password-policy';

@Component({
  selector: 'app-password-policy-checklist',
  imports: [TranslatePipe],
  templateUrl: './password-policy-checklist.html',
  styleUrl: './password-policy-checklist.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PasswordPolicyChecklist {
  /** Password being typed. */
  readonly password = input.required<string>();
  /** Confirmation being typed; null when the form has no confirmation field. */
  readonly confirmation = input<string | null>(null);
  /** Id of the list, for aria-describedby on the password field. */
  readonly listId = input('password-policy');

  protected readonly params = { min: PASSWORD_MIN_LENGTH, max: PASSWORD_MAX_BYTES };

  /** Rules with their state; the byte limit is only shown once exceeded. */
  protected readonly rules = computed(() => {
    const password = this.password();
    return PASSWORD_RULES.map(rule => ({ ...rule, met: rule.test(password) })).filter(
      rule => rule.id !== 'maxBytes' || !rule.met
    );
  });

  /** null until a confirmation is typed, then whether it matches. */
  protected readonly matches = computed(() => {
    const confirmation = this.confirmation();
    return confirmation ? confirmation === this.password() : null;
  });
}
