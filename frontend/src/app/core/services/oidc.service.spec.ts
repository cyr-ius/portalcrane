import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { OIDC_STATE_KEY, OIDC_VERIFIER_KEY } from '../constants/oidc.constants';
import { OidcPublicConfig } from '../models/auth.models';
import { OidcService } from './oidc.service';

/** Return the base64url encoding (without padding) of SHA-256(*value*). */
async function s256(value: string): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value));
  return btoa(String.fromCharCode(...new Uint8Array(digest)))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
}

describe('OidcService.redirectToProvider', () => {
  const config = {
    authorization_endpoint: 'https://idp.example.test/authorize',
    response_type: 'code',
    client_id: 'portalcrane',
    redirect_uri: 'https://portalcrane.example.test/auth/callback',
    scope: 'openid profile',
  } as OidcPublicConfig;
  let location: { href: string };

  beforeEach(() => {
    sessionStorage.clear();
    location = { href: '' };
    vi.stubGlobal('location', location);
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
  });

  afterEach(() => vi.unstubAllGlobals());

  it('sends an S256 code_challenge derived from the stored code_verifier', async () => {
    const redirected = await TestBed.inject(OidcService).redirectToProvider(config);

    expect(redirected).toBe(true);
    const verifier = sessionStorage.getItem(OIDC_VERIFIER_KEY);
    expect(verifier).toMatch(/^[A-Za-z0-9_-]{43,128}$/);
    const params = new URL(location.href).searchParams;
    expect(params.get('code_challenge_method')).toBe('S256');
    expect(params.get('code_challenge')).toBe(await s256(verifier!));
    expect(params.get('code_challenge')).not.toBe(verifier);
    expect(params.get('state')).toBe(sessionStorage.getItem(OIDC_STATE_KEY));
  });

  it('does not redirect without an authorization endpoint', async () => {
    const service = TestBed.inject(OidcService);

    expect(await service.redirectToProvider({ ...config, authorization_endpoint: '' })).toBe(false);
    expect(location.href).toBe('');
  });
});
