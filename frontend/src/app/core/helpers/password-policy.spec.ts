import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { form } from '@angular/forms/signals';

import {
  isPasswordValid,
  PASSWORD_RULES,
  passwordConfirmation,
  passwordPolicy,
} from './password-policy';

const VALID = 'Correct-Horse-9';

/** Ids of the rules *password* breaks. */
function brokenRules(password: string): string[] {
  return PASSWORD_RULES.filter(rule => !rule.test(password)).map(rule => rule.id);
}

describe('password policy', () => {
  it('accepts a password that follows every rule', () => {
    expect(brokenRules(VALID)).toEqual([]);
    expect(isPasswordValid(VALID)).toBe(true);
  });

  it.each([
    ['Short-Pass9', 'length'],
    ['correct-horse-9', 'uppercase'],
    ['CORRECT-HORSE-9', 'lowercase'],
    ['Correct-Horse-X', 'digit'],
    ['CorrectHorse99', 'symbol'],
  ])('rejects %s (%s)', (password, rule) => {
    expect(brokenRules(password)).toEqual([rule]);
    expect(isPasswordValid(password)).toBe(false);
  });

  it('counts characters, not UTF-16 code units, for the minimum length', () => {
    // The emoji is one character but two UTF-16 code units
    expect(brokenRules('Abcdef-1234😀')).toEqual([]); // 12 characters
    expect(brokenRules('Abcdef-123😀')).toEqual(['length']); // 11 characters, 12 code units
  });

  it('limits the size to 72 UTF-8 bytes, like bcrypt on the backend', () => {
    const base = 'Aa1-';
    expect(isPasswordValid(base + 'x'.repeat(72 - base.length))).toBe(true);
    expect(brokenRules(base + 'x'.repeat(73 - base.length))).toEqual(['maxBytes']);
    // 'é' takes 2 bytes: 34 of them make 68 bytes, 72 with the prefix
    expect(isPasswordValid(base + 'é'.repeat(34))).toBe(true);
    expect(brokenRules(base + 'é'.repeat(35))).toEqual(['maxBytes']);
  });

  it('follows the Unicode categories of the backend', () => {
    expect(isPasswordValid('Ébène-clé-٣٣')).toBe(true);
  });
});

describe('Signal Forms validators', () => {
  interface Model {
    password: string;
    confirmation: string;
  }

  function createForm(initial: Model, optional = false) {
    const model = signal(initial);
    const f = TestBed.runInInjectionContext(() =>
      form(model, p => {
        passwordPolicy(p.password, 'invalid', { optional });
        passwordConfirmation(p.confirmation, p.password, 'mismatch');
      })
    );
    return { model, f };
  }

  const kinds = (errors: readonly { kind: string }[]) => errors.map(error => error.kind);

  it('reports a password outside the policy', () => {
    const { f } = createForm({ password: 'weak', confirmation: 'weak' });
    expect(kinds(f.password().errors())).toEqual(['passwordPolicy']);
    expect(f.password().errors()[0].message).toBe('invalid');
  });

  it('accepts a valid password and a matching confirmation', () => {
    const { f } = createForm({ password: VALID, confirmation: VALID });
    expect(f.password().errors()).toEqual([]);
    expect(f.confirmation().errors()).toEqual([]);
  });

  it('reports a confirmation that differs, and follows the password', () => {
    const { model, f } = createForm({ password: VALID, confirmation: 'other' });
    expect(kinds(f.confirmation().errors())).toEqual(['passwordMismatch']);
    model.set({ password: 'other', confirmation: 'other' });
    expect(f.confirmation().errors()).toEqual([]);
  });

  it('accepts an empty password only when optional', () => {
    expect(createForm({ password: '', confirmation: '' }, true).f.password().errors()).toEqual([]);
    expect(kinds(createForm({ password: '', confirmation: '' }).f.password().errors())).toEqual([
      'passwordPolicy',
    ]);
  });
});
