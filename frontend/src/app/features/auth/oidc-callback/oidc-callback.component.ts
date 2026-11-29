/**
 * Portalcrane - OidcCallbackComponent
 * Handles the browser redirect from the OIDC provider.
 * Validates the state parameter, exchanges the code (with its PKCE verifier and
 * nonce) via OidcService (the backend sets the HttpOnly auth cookie on that
 * response), loads the user profile, then navigates to the home page. The token
 * is never stored in JavaScript.
 */

import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';

import {
  OIDC_NONCE_KEY,
  OIDC_STATE_KEY,
  OIDC_VERIFIER_KEY,
} from '../../../core/constants/oidc.constants';
import { AuthService } from '../../../core/services/auth.service';
import { OidcService } from '../../../core/services/oidc.service';

@Component({
  selector: 'app-oidc-callback',
  imports: [TranslatePipe],
  templateUrl: './oidc-callback.component.html',
})
export class OidcCallbackComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly auth = inject(AuthService);
  private readonly oidc = inject(OidcService);
  private readonly translate = inject(TranslateService);

  readonly error = signal('');

  ngOnInit(): void {
    const params = this.route.snapshot.queryParamMap;
    const code = params.get('code');
    const errorParam = params.get('error');
    const errorDesc = params.get('error_description');
    const state = params.get('state');
    const expectedState = sessionStorage.getItem(OIDC_STATE_KEY);
    const codeVerifier = sessionStorage.getItem(OIDC_VERIFIER_KEY);
    const nonce = sessionStorage.getItem(OIDC_NONCE_KEY);

    // Provider returned an error
    if (errorParam) {
      this.error.set(errorDesc ?? errorParam);
      return;
    }

    // Missing authorization code
    if (!code) {
      this.error.set(this.translate.instant('AUTH.CB_NO_CODE'));
      return;
    }

    // CSRF state mismatch
    if (!state || !expectedState || state !== expectedState) {
      this.error.set(this.translate.instant('AUTH.CB_INVALID_STATE'));
      this.clearFlow();
      return;
    }

    this.clearFlow();

    // Missing PKCE verifier or nonce (e.g. flow started in another tab/session)
    if (!codeVerifier || !nonce) {
      this.error.set(this.translate.instant('AUTH.CB_INVALID_STATE'));
      return;
    }

    // Exchange the code for a session — the backend sets the HttpOnly cookie.
    this.oidc.exchangeCode(code, codeVerifier, nonce).subscribe({
      next: async () => {
        // Load the user profile (relies on the freshly set cookie) then enter.
        await this.auth.loadUserInfo();
        this.router.navigate(['/']);
      },
      error: (err: HttpErrorResponse) => {
        // A 422 carries a list of validation errors: only show a plain message.
        const detail: unknown = err.error?.detail;
        this.error.set(
          typeof detail === 'string' ? detail : this.translate.instant('AUTH.CB_FAILED')
        );
      },
    });
  }

  /** Forget the one-time values of the OIDC flow. */
  private clearFlow(): void {
    sessionStorage.removeItem(OIDC_STATE_KEY);
    sessionStorage.removeItem(OIDC_NONCE_KEY);
    sessionStorage.removeItem(OIDC_VERIFIER_KEY);
  }
}
