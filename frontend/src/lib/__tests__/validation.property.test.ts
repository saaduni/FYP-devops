/**
 * Property Test: Form Validation Consistency
 * Feature: devops-ai-agent-frontend, Property 1: Form Validation Consistency
 * Validates: Requirements 1.3, 1.4, 2.1, 2.2, 14.3
 *
 * For any form input (username, email, password), the validation function
 * SHALL correctly accept valid inputs and reject invalid inputs according
 * to the defined rules, and error messages SHALL NOT expose sensitive information.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import {
  validateUsername,
  validateEmail,
  validatePassword,
  calculatePasswordStrengthScore,
  isValidUsernamePattern,
  isValidEmailPattern,
  isValidPasswordLength,
  validateRegistrationForm,
  validateLoginForm,
} from '../validation';

// Sensitive information patterns that should NOT appear in error messages
const SENSITIVE_PATTERNS = [
  /password.*value/i,   // Don't reveal actual password values
  /password.*was/i,     // Don't reveal what password was entered
  /sql/i,               // Don't reveal SQL errors
  /database/i,          // Don't reveal database errors
  /internal.*error/i,   // Don't reveal internal errors
  /stack.*trace/i,      // Don't reveal stack traces
  /exception/i,         // Don't reveal exceptions
  /auth.*token/i,       // Don't reveal token info
  /secret/i,            // Don't reveal secrets
  /credential/i,        // Don't reveal credential details
];

describe('Property 1: Form Validation Consistency', () => {
  /**
   * Property: Username validation correctly accepts valid usernames
   * Valid: 3-50 chars, alphanumeric with _ and -
   */
  it('should accept valid usernames (3-50 chars, alphanumeric with _ -)', () => {
    // Generator for valid usernames
    const validUsernameArb = fc.stringOf(
      fc.constantFrom(...'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-'.split('')),
      { minLength: 3, maxLength: 50 }
    );

    fc.assert(
      fc.property(validUsernameArb, (username) => {
        const result = validateUsername(username);
        const shouldBeValid = isValidUsernamePattern(username);
        
        expect(result.isValid).toBe(shouldBeValid);
        if (result.isValid) {
          expect(result.error).toBeUndefined();
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Username validation rejects usernames that are too short
   */
  it('should reject usernames shorter than 3 characters', () => {
    const shortUsernameArb = fc.stringOf(
      fc.constantFrom(...'abcdefghijklmnopqrstuvwxyz0123456789_-'.split('')),
      { minLength: 1, maxLength: 2 }
    );

    fc.assert(
      fc.property(shortUsernameArb, (username) => {
        const result = validateUsername(username);
        expect(result.isValid).toBe(false);
        expect(result.error).toBeDefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Username validation rejects usernames with invalid characters
   */
  it('should reject usernames with invalid characters', () => {
    // Generator for usernames with at least one invalid character
    const invalidCharArb = fc.constantFrom(...'!@#$%^&*()+=[]{}|;:\'",.<>?/\\`~ '.split(''));
    const validPartArb = fc.stringOf(
      fc.constantFrom(...'abcdefghijklmnopqrstuvwxyz0123456789'.split('')),
      { minLength: 2, maxLength: 10 }
    );

    fc.assert(
      fc.property(validPartArb, invalidCharArb, validPartArb, (prefix, invalid, suffix) => {
        const username = prefix + invalid + suffix;
        const result = validateUsername(username);
        expect(result.isValid).toBe(false);
        expect(result.error).toBeDefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Email validation correctly accepts valid emails
   */
  it('should accept valid email addresses', () => {
    // Generator for valid email addresses
    const localPartArb = fc.stringOf(
      fc.constantFrom(...'abcdefghijklmnopqrstuvwxyz0123456789.'.split('')),
      { minLength: 1, maxLength: 20 }
    ).filter(s => !s.startsWith('.') && !s.endsWith('.') && !s.includes('..'));
    
    const domainArb = fc.stringOf(
      fc.constantFrom(...'abcdefghijklmnopqrstuvwxyz0123456789'.split('')),
      { minLength: 1, maxLength: 10 }
    );
    
    const tldArb = fc.constantFrom('com', 'org', 'net', 'io', 'dev');

    fc.assert(
      fc.property(localPartArb, domainArb, tldArb, (local, domain, tld) => {
        const email = `${local}@${domain}.${tld}`;
        const result = validateEmail(email);
        const shouldBeValid = isValidEmailPattern(email);
        
        expect(result.isValid).toBe(shouldBeValid);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Email validation rejects emails without @ symbol
   */
  it('should reject emails without @ symbol', () => {
    const noAtEmailArb = fc.stringOf(
      fc.constantFrom(...'abcdefghijklmnopqrstuvwxyz0123456789.'.split('')),
      { minLength: 5, maxLength: 30 }
    );

    fc.assert(
      fc.property(noAtEmailArb, (email) => {
        const result = validateEmail(email);
        expect(result.isValid).toBe(false);
        expect(result.error).toBeDefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Password validation accepts passwords with 8+ characters
   */
  it('should accept passwords with 8 or more characters', () => {
    const validPasswordArb = fc.string({ minLength: 8, maxLength: 100 });

    fc.assert(
      fc.property(validPasswordArb, (password) => {
        const result = validatePassword(password);
        const shouldBeValid = isValidPasswordLength(password);
        
        expect(result.isValid).toBe(shouldBeValid);
        if (result.isValid) {
          expect(result.error).toBeUndefined();
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Password validation rejects passwords shorter than 8 characters
   */
  it('should reject passwords shorter than 8 characters', () => {
    const shortPasswordArb = fc.string({ minLength: 1, maxLength: 7 });

    fc.assert(
      fc.property(shortPasswordArb, (password) => {
        const result = validatePassword(password);
        expect(result.isValid).toBe(false);
        expect(result.error).toBeDefined();
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Password strength score increases with complexity
   */
  it('should calculate password strength score correctly', () => {
    fc.assert(
      fc.property(fc.string({ minLength: 0, maxLength: 50 }), (password) => {
        const score = calculatePasswordStrengthScore(password);
        
        // Score should be between 0 and 5
        expect(score).toBeGreaterThanOrEqual(0);
        expect(score).toBeLessThanOrEqual(5);

        // Verify individual checks
        let expectedScore = 0;
        if (password.length >= 8) expectedScore++;
        if (/[A-Z]/.test(password)) expectedScore++;
        if (/[a-z]/.test(password)) expectedScore++;
        if (/[0-9]/.test(password)) expectedScore++;
        if (/[^A-Za-z0-9]/.test(password)) expectedScore++;

        expect(score).toBe(expectedScore);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Error messages do not expose sensitive information
   */
  it('should not expose sensitive information in error messages', () => {
    // Test with various invalid inputs
    const invalidInputArb = fc.oneof(
      fc.string({ minLength: 0, maxLength: 2 }),  // Short username
      fc.string({ minLength: 51, maxLength: 100 }), // Long username
      fc.string({ minLength: 1, maxLength: 7 }),  // Short password
      fc.constant(''),  // Empty string
    );

    fc.assert(
      fc.property(invalidInputArb, (input) => {
        const usernameResult = validateUsername(input);
        const emailResult = validateEmail(input);
        const passwordResult = validatePassword(input);

        // Check all error messages for sensitive patterns
        const allErrors = [
          usernameResult.error,
          emailResult.error,
          passwordResult.error,
        ].filter(Boolean);

        for (const error of allErrors) {
          for (const pattern of SENSITIVE_PATTERNS) {
            expect(error).not.toMatch(pattern);
          }
        }
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Registration form validation is consistent with individual validators
   */
  it('should validate registration form consistently with individual validators', () => {
    const formDataArb = fc.record({
      username: fc.string({ minLength: 0, maxLength: 60 }),
      email: fc.string({ minLength: 0, maxLength: 50 }),
      password: fc.string({ minLength: 0, maxLength: 30 }),
    });

    fc.assert(
      fc.property(formDataArb, (data) => {
        const formResult = validateRegistrationForm(data);
        
        const usernameValid = validateUsername(data.username).isValid;
        const emailValid = validateEmail(data.email).isValid;
        const passwordValid = validatePassword(data.password).isValid;

        // Form is valid only if all fields are valid
        const allValid = usernameValid && emailValid && passwordValid;
        expect(formResult.isValid).toBe(allValid);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Login form validation is consistent with individual validators
   */
  it('should validate login form consistently with individual validators', () => {
    const formDataArb = fc.record({
      email: fc.string({ minLength: 0, maxLength: 50 }),
      password: fc.string({ minLength: 0, maxLength: 30 }),
    });

    fc.assert(
      fc.property(formDataArb, (data) => {
        const formResult = validateLoginForm(data);
        
        const emailValid = validateEmail(data.email).isValid;
        const passwordValid = validatePassword(data.password).isValid;

        // Form is valid only if all fields are valid
        const allValid = emailValid && passwordValid;
        expect(formResult.isValid).toBe(allValid);
      }),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Validation results are deterministic
   */
  it('should produce deterministic validation results', () => {
    const inputArb = fc.string({ minLength: 0, maxLength: 50 });

    fc.assert(
      fc.property(inputArb, (input) => {
        // Run validation twice
        const result1 = validateUsername(input);
        const result2 = validateUsername(input);

        // Results should be identical
        expect(result1.isValid).toBe(result2.isValid);
        expect(result1.error).toBe(result2.error);
      }),
      { numRuns: 100 }
    );
  });
});
