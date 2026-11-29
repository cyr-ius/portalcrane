import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { OIDC_NONCE_KEY, OIDC_STATE_KEY, OIDC_VERIFIER_KEY } from '../constants/oidc.constants';
import { OidcPublicConfig } from '../models/auth.models';
import { OidcService } from './oidc.service';

// Kept before any test stubs crypto to simulate an insecure context.
const subtle = crypto.subtle;

/** Return the base64url encoding (without padding) of SHA-256(*value*). */
async function s256(value: string): Promise<string> {
  const digest = await subtle.digest('SHA-256', new TextEncoder().encode(value));
  return btoa(String.fromCharCode(...new Uint8Array(digest)))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
}

describe('OidcService', () => {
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

  /** Redirect to the provider and return the authorization request parameters. */
  async function redirect(): Promise<URLSearchParams> {
    expect(await TestBed.inject(OidcService).redirectToProvider(config)).toBe(true);
    return new URL(location.href).searchParams;
  }

  it.each([
    ['with crypto.subtle', false],
    ['outside a secure context', true],
  ])('sends an S256 code_challenge, the state and a nonce %s', async (_label, insecureContext) => {
    if (insecureContext) {
      vi.stubGlobal('crypto', { getRandomValues: crypto.getRandomValues.bind(crypto) });
    }
    const params = await redirect();

    const verifier = sessionStorage.getItem(OIDC_VERIFIER_KEY)!;
    expect(verifier).toMatch(/^[A-Za-z0-9_-]{43,128}$/);
    expect(params.get('code_challenge_method')).toBe('S256');
    expect(params.get('code_challenge')).toBe(await s256(verifier));
    expect(params.get('state')).toBe(sessionStorage.getItem(OIDC_STATE_KEY));
    expect(params.get('nonce')).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(params.get('nonce')).toBe(sessionStorage.getItem(OIDC_NONCE_KEY));
  });

  it('does not redirect without an authorization endpoint', async () => {
    const service = TestBed.inject(OidcService);

    expect(await service.redirectToProvider({ ...config, authorization_endpoint: '' })).toBe(false);
    expect(location.href).toBe('');
  });

  it('sends the code and its proofs in the body, never in the URL', () => {
    const httpTesting = TestBed.inject(HttpTestingController);

    TestBed.inject(OidcService).exchangeCode('the-code', 'the-verifier', 'the-nonce').subscribe();

    const request = httpTesting.expectOne('/api/oidc/callback');
    expect(request.request.method).toBe('POST');
    expect(request.request.urlWithParams).toBe('/api/oidc/callback');
    expect(request.request.body).toEqual({
      code: 'the-code',
      code_verifier: 'the-verifier',
      nonce: 'the-nonce',
    });
    httpTesting.verify();
  });
});
