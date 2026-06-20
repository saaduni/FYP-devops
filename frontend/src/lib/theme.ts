/**
 * Vercel-inspired Dark Theme Configuration
 * Used for consistent styling across the application
 */

export const colors = {
  // Backgrounds
  background: {
    primary: '#000000',
    secondary: '#0a0a0a',
    tertiary: '#171717',
    hover: '#1a1a1a',
    active: '#262626',
  },

  // Borders
  border: {
    default: '#262626',
    subtle: '#1a1a1a',
    hover: '#404040',
  },

  // Text
  text: {
    primary: '#fafafa',
    secondary: '#a1a1aa',
    tertiary: '#71717a',
    inverse: '#000000',
  },

  // Status Colors
  status: {
    success: '#22c55e',
    warning: '#f59e0b',
    error: '#ef4444',
    info: '#3b82f6',
    neutral: '#71717a',
  },

  // Accent
  accent: {
    primary: '#ffffff',
    blue: '#0070f3',
    purple: '#7c3aed',
  },
} as const;

export const typography = {
  fontFamily: {
    sans: 'var(--font-geist-sans), ui-sans-serif, system-ui, sans-serif',
    mono: 'var(--font-geist-mono), ui-monospace, monospace',
  },
  fontSize: {
    xs: '0.75rem',    // 12px
    sm: '0.875rem',   // 14px
    base: '1rem',     // 16px
    lg: '1.125rem',   // 18px
    xl: '1.25rem',    // 20px
    '2xl': '1.5rem',  // 24px
    '3xl': '2rem',    // 32px
  },
} as const;

export const spacing = {
  sidebar: '240px',
  header: '64px',
  contentMaxWidth: '1200px',
} as const;

export type StatusType = keyof typeof colors.status;
export type BackgroundType = keyof typeof colors.background;
export type TextType = keyof typeof colors.text;
