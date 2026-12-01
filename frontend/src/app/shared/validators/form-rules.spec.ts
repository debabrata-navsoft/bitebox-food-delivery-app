import { TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { form } from '@angular/forms/signals';
import { ContactFields, contactPayload, contactRules, emailRules } from './form-rules';

describe('emailRules', () => {
  const valid = (value: string, optional = false) =>
    TestBed.runInInjectionContext(() => {
      const f = form(signal({ email: value }), (p) => emailRules(p.email, { optional }));
      return f.email().valid();
    });

  it.each(['name@gmail.com', 'first.last@navsoft.in', 'a+tag@mail.example.co.uk'])('accepts %s', (email) => {
    expect(valid(email)).toBe(true);
  });

  it.each(['dsfdsfsdsdfd@in', 'name@gmail', 'name@gmail.c', 'name@.com', 'no-at-sign.com', 'two words@gmail.com'])(
    'rejects %s',
    (email) => {
      expect(valid(email)).toBe(false);
    },
  );

  it('allows an empty optional email', () => {
    expect(valid('', true)).toBe(true);
    expect(valid('', false)).toBe(false);
  });
});

describe('contactRules', () => {
  const valid = (contact: ContactFields) =>
    TestBed.runInInjectionContext(() => form(signal(contact), contactRules)().valid());

  it('takes a name and phone together, or neither', () => {
    expect(valid({ name: 'Asha Fernwood', phone: '+919000000531', relation: '' })).toBe(true);
    expect(valid({ name: '', phone: '', relation: '' })).toBe(true);
    expect(valid({ name: 'Asha Fernwood', phone: '', relation: '' })).toBe(false);
    expect(valid({ name: '', phone: '+919000000531', relation: '' })).toBe(false);
  });

  it('sends null for an empty contact', () => {
    expect(contactPayload({ name: ' ', phone: '', relation: 'x' })).toBeNull();
    expect(contactPayload({ name: ' Asha ', phone: '+919000000531', relation: ' ' })).toEqual({
      name: 'Asha',
      phone: '+919000000531',
      relation: null,
    });
  });
});
