/**
 * Form validation utilities
 * Used for client-side and server-side validation
 * Requirements: 1.3, 1.4, 2.1, 2.2, 14.3
 */

export interface ValidationResult {
  isValid: boolean;
  error?: string;
}

/**
 * Validate username format
 * Rules: 3-50 characters, alphanumeric with underscores and hyphens
 * Error messages do not expose sensitive information
 */
export function validateUsername(username: string): ValidationResult {
  if (!username || username.length === 0) {
    return { isValid: false, error: 'Username is required' };
  }

  if (username.length < 3) {
    return { isValid: false, error: 'Username must be at least 3 characters' };
  }

  if (username.length > 50) {
    return { isValid: false, error: 'Username must be at most 50 characters' };
  }

  // Only allow alphanumeric, underscore, and hyphen
  if (!/^[a-zA-Z0-9_-]+$/.test(username)) {
    return { isValid: false, error: 'Username can only contain letters, numbers, underscores, and hyphens' };
  }

  return { isValid: true };
}

/**
 * Validate email format
 * Uses a standard email regex pattern
 * Error messages do not expose sensitive information
 */
export function validateEmail(email: string): ValidationResult {
  if (!email || email.length === 0) {
    return { isValid: false, error: 'Email is required' };
  }

  // Standard email regex pattern
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  
  if (!emailRegex.test(email)) {
    return { isValid: false, error: 'Please enter a valid email address' };
  }

  return { isValid: true };
}

/**
 * Validate password strength
 * Rules: minimum 8 characters
 * Error messages do not expose sensitive information
 */
export function validatePassword(password: string): ValidationResult {
  if (!password || password.length === 0) {
    return { isValid: false, error: 'Password is required' };
  }

  if (password.length < 8) {
    return { isValid: false, error: 'Password must be at least 8 characters' };
  }

  return { isValid: true };
}

/**
 * Calculate password strength score
 * Returns a score from 0-5 based on complexity
 */
export function calculatePasswordStrengthScore(password: string): number {
  if (!password) return 0;

  let score = 0;

  // Length check
  if (password.length >= 8) score++;
  
  // Uppercase check
  if (/[A-Z]/.test(password)) score++;
  
  // Lowercase check
  if (/[a-z]/.test(password)) score++;
  
  // Number check
  if (/[0-9]/.test(password)) score++;
  
  // Special character check
  if (/[^A-Za-z0-9]/.test(password)) score++;

  return score;
}

/**
 * Check if a username matches the valid pattern
 * Used for property testing
 */
export function isValidUsernamePattern(username: string): boolean {
  return /^[a-zA-Z0-9_-]{3,50}$/.test(username);
}

/**
 * Check if an email matches a valid pattern
 * Used for property testing
 */
export function isValidEmailPattern(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

/**
 * Check if a password meets minimum requirements
 * Used for property testing
 */
export function isValidPasswordLength(password: string): boolean {
  return password.length >= 8;
}

/**
 * Validate all registration fields
 */
export function validateRegistrationForm(data: {
  username: string;
  email: string;
  password: string;
  confirmPassword?: string;
}): ValidationResult {
  const usernameResult = validateUsername(data.username);
  if (!usernameResult.isValid) return usernameResult;

  const emailResult = validateEmail(data.email);
  if (!emailResult.isValid) return emailResult;

  const passwordResult = validatePassword(data.password);
  if (!passwordResult.isValid) return passwordResult;

  if (data.confirmPassword !== undefined && data.password !== data.confirmPassword) {
    return { isValid: false, error: 'Passwords do not match' };
  }

  return { isValid: true };
}

/**
 * Validate login fields
 */
export function validateLoginForm(data: {
  email: string;
  password: string;
}): ValidationResult {
  const emailResult = validateEmail(data.email);
  if (!emailResult.isValid) return emailResult;

  const passwordResult = validatePassword(data.password);
  if (!passwordResult.isValid) return passwordResult;

  return { isValid: true };
}
