/**
 * Portalcrane - Forced password change
 * Shown after login while the password was set by someone else (CLI reset,
 * account created or password reset by an administrator). The API refuses
 * every other call until the password is changed; the current password is
 * required, and the new one must follow the password policy.
 */
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { Router } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';

import { passwordConfirmation, passwordPolicy } from '../../../core/helpers/password-policy';
import { AuthService } from '../../../core/services/auth.service';
import { AppLogo } from '../../../shared/components/app-logo/app-logo';
import { PasswordPolicyChecklist } from '../../../shared/components/password-policy-checklist/password-policy-checklist';

/** Shape of the password change form model. */
interface PasswordChangeModel {
  currentPassword: string;
  newPassword: string;
  confirmPassword: string;
}

@Component({
  selector: 'app-password-change',
  imports: [AppLogo, FormField, PasswordPolicyChecklist, TranslatePipe],
  templateUrl: './password-change.html',
  styleUrl: './password-change.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PasswordChange {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly translate = inject(TranslateService);

  protected readonly username = computed(() => this.auth.currentUser()?.username ?? '');
  protected readonly saving = signal(false);
  protected readonly error = signal<string | null>(null);

  protected readonly model = signal<PasswordChangeModel>({
    currentPassword: '',
    newPassword: '',
    confirmPassword: '',
  });

  protected readonly passwordForm = form(this.model, p => {
    required(p.currentPassword);
    required(p.newPassword);
    passwordPolicy(p.newPassword, this.translate.instant('PASSWORD_POLICY.INVALID'));
    required(p.confirmPassword);
    passwordConfirmation(
      p.confirmPassword,
      p.newPassword,
      this.translate.instant('PASSWORD_POLICY.MISMATCH')
    );
  });

  /** Change the password, then open the application. */
  protected save(): void {
    submit(this.passwordForm, async f => {
      const { currentPassword, newPassword } = f().value();
      this.error.set(null);
      this.saving.set(true);
      try {
        await this.auth.changePassword(currentPassword, newPassword);
        await this.router.navigate(['/']);
      } catch (err: unknown) {
        const detail = (err as { error?: { detail?: unknown } })?.error?.detail;
        this.error.set(
          typeof detail === 'string' ? detail : this.translate.instant('ACCOUNT.PASSWORD_ERROR')
        );
      } finally {
        this.saving.set(false);
      }
    });
  }

  /** Leave without changing the password. */
  protected logout(): void {
    this.auth.logout();
  }
}
