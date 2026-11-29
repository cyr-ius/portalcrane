import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';

import { AuthService } from '../services/auth.service';
import { BackendAvailabilityService } from '../services/backend-availability.service';
import { SessionExpiredService } from '../services/session-expired.service';
import { authInterceptor, PASSWORD_CHANGE_REQUIRED } from './auth.interceptor';

describe('authInterceptor', () => {
  let http: HttpClient;
  let httpTesting: HttpTestingController;
  let navigate: ReturnType<typeof vi.spyOn>;
  const auth = { clearSession: vi.fn(), markPasswordChangeRequired: vi.fn() };
  const sessionExpired = { show: vi.fn() };
  const backendAvailability = { markBackendUnavailable: vi.fn() };

  beforeEach(() => {
    vi.clearAllMocks();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
        { provide: AuthService, useValue: auth },
        { provide: SessionExpiredService, useValue: sessionExpired },
        { provide: BackendAvailabilityService, useValue: backendAvailability },
      ],
    });
    http = TestBed.inject(HttpClient);
    httpTesting = TestBed.inject(HttpTestingController);
    navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
  });

  afterEach(() => httpTesting.verify());

  /** Send GET *url*, answer it with *status* and *body*, and swallow the error. */
  async function failWith(url: string, status: number, body: string | object): Promise<void> {
    const response = firstValueFrom(http.get(url)).catch(() => undefined);
    httpTesting.expectOne(url).flush(body, { status, statusText: 'Error' });
    await response;
  }

  it('sends the session cookie with API calls only', () => {
    http.get('/api/registry').subscribe();
    http.get('/i18n/en.json').subscribe();
    expect(httpTesting.expectOne('/api/registry').request.withCredentials).toBe(true);
    expect(httpTesting.expectOne('/i18n/en.json').request.withCredentials).toBe(false);
  });

  it('clears the session and shows the expired modal on a 401', async () => {
    await failWith('/api/registry', 401, { detail: 'Not authenticated' });
    expect(auth.clearSession).toHaveBeenCalledOnce();
    expect(sessionExpired.show).toHaveBeenCalledOnce();
  });

  it('ignores a 401 on the auth endpoints', async () => {
    await failWith('/api/auth/me', 401, { detail: 'Not authenticated' });
    expect(auth.clearSession).not.toHaveBeenCalled();
    expect(sessionExpired.show).not.toHaveBeenCalled();
  });

  it('opens the password change page when the API requires it', async () => {
    await failWith('/api/registry', 403, { detail: PASSWORD_CHANGE_REQUIRED });
    expect(auth.markPasswordChangeRequired).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledWith(['/password-change']);
  });

  it('leaves any other 403 to the caller', async () => {
    await failWith('/api/registry', 403, { detail: 'Forbidden' });
    expect(auth.markPasswordChangeRequired).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('marks the backend unavailable on a gateway error without a backend body', async () => {
    await failWith('/api/registry', 502, 'Bad Gateway');
    expect(backendAvailability.markBackendUnavailable).toHaveBeenCalledOnce();
  });

  it('keeps the backend available when it reports an upstream failure', async () => {
    await failWith('/api/registry', 503, { detail: 'Docker Hub unreachable' });
    expect(backendAvailability.markBackendUnavailable).not.toHaveBeenCalled();
  });

  it('never marks the backend unavailable from the health check', async () => {
    await failWith('/api/health', 502, 'Bad Gateway');
    expect(backendAvailability.markBackendUnavailable).not.toHaveBeenCalled();
  });
});
