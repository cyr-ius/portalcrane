import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import {
  ActivatedRouteSnapshot,
  provideRouter,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';

import { AuthService } from '../services/auth.service';
import { authGuard, passwordChangeGuard } from './auth.guard';

describe('auth guards', () => {
  const isAuthenticated = signal(false);
  const mustChangePassword = signal(false);

  beforeEach(() => {
    isAuthenticated.set(false);
    mustChangePassword.set(false);
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: { isAuthenticated, mustChangePassword } },
      ],
    });
  });

  function run(guard: typeof authGuard): boolean | UrlTree {
    return TestBed.runInInjectionContext(() =>
      guard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot)
    ) as boolean | UrlTree;
  }

  function url(result: boolean | UrlTree): string {
    expect(result).toBeInstanceOf(UrlTree);
    return TestBed.inject(Router).serializeUrl(result as UrlTree);
  }

  describe('authGuard', () => {
    it('sends an anonymous user to the login page', () => {
      expect(url(run(authGuard))).toBe('/auth');
    });

    it('sends a user whose password must change to the password change page', () => {
      isAuthenticated.set(true);
      mustChangePassword.set(true);
      expect(url(run(authGuard))).toBe('/password-change');
    });

    it('lets an authenticated user through', () => {
      isAuthenticated.set(true);
      expect(run(authGuard)).toBe(true);
    });
  });

  describe('passwordChangeGuard', () => {
    it('sends an anonymous user to the login page', () => {
      mustChangePassword.set(true);
      expect(url(run(passwordChangeGuard))).toBe('/auth');
    });

    it('opens the page while the password must change', () => {
      isAuthenticated.set(true);
      mustChangePassword.set(true);
      expect(run(passwordChangeGuard)).toBe(true);
    });

    it('sends a user with nothing to change to the home page', () => {
      isAuthenticated.set(true);
      expect(url(run(passwordChangeGuard))).toBe('/');
    });
  });
});
