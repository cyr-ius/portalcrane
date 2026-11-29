import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

/**
 * Application pages: an authenticated user whose password must be changed is
 * sent to the password change page first. The API enforces the same rule.
 */
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  if (!auth.isAuthenticated()) {
    return router.createUrlTree(['/auth']);
  }
  if (auth.mustChangePassword()) {
    return router.createUrlTree(['/password-change']);
  }
  return true;
};

/** Password change page: only while the password must be changed. */
export const passwordChangeGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  if (!auth.isAuthenticated()) {
    return router.createUrlTree(['/auth']);
  }
  return auth.mustChangePassword() ? true : router.createUrlTree(['/']);
};
