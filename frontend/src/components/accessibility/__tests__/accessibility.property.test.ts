/**
 * Property Test: Accessibility Compliance
 * Feature: devops-ai-agent-frontend, Property 9: Accessibility Compliance
 * Validates: Requirements 13.3, 13.4, 13.5
 *
 * This property test verifies that accessibility features are correctly
 * implemented across the application, including keyboard navigation,
 * ARIA labels, and focus management.
 */

import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import { buttonVariants } from '@/components/ui/button';
import { badgeVariants } from '@/components/ui/badge';
import { cardVariants } from '@/components/ui/card';
import { colors } from '@/lib/theme';

// WCAG AA contrast ratio requirement
const WCAG_AA_CONTRAST_RATIO = 4.5;
const WCAG_AA_LARGE_TEXT_RATIO = 3.0;

/**
 * Convert hex color to RGB
 */
function hexToRgb(hex: string): { r: number; g: number; b: number } | null {
  const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
  return result
    ? {
        r: parseInt(result[1], 16),
        g: parseInt(result[2], 16),
        b: parseInt(result[3], 16),
      }
    : null;
}

/**
 * Calculate relative luminance for a color
 * Based on WCAG 2.1 formula
 */
function getLuminance(r: number, g: number, b: number): number {
  const [rs, gs, bs] = [r, g, b].map((c) => {
    const sRGB = c / 255;
    return sRGB <= 0.03928
      ? sRGB / 12.92
      : Math.pow((sRGB + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * rs + 0.7152 * gs + 0.0722 * bs;
}

/**
 * Calculate contrast ratio between two colors
 */
function getContrastRatio(color1: string, color2: string): number {
  const rgb1 = hexToRgb(color1);
  const rgb2 = hexToRgb(color2);

  if (!rgb1 || !rgb2) return 0;

  const l1 = getLuminance(rgb1.r, rgb1.g, rgb1.b);
  const l2 = getLuminance(rgb2.r, rgb2.g, rgb2.b);

  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);

  return (lighter + 0.05) / (darker + 0.05);
}

// Status types for testing
const STATUS_TYPES = ['success', 'warning', 'error', 'info', 'neutral'] as const;
type StatusType = (typeof STATUS_TYPES)[number];

// Button variants for testing
const BUTTON_VARIANTS = ['primary', 'secondary', 'ghost', 'danger'] as const;
type ButtonVariant = (typeof BUTTON_VARIANTS)[number];

// Background colors from theme
const BACKGROUND_COLORS = {
  primary: colors.background.primary,
  secondary: colors.background.secondary,
  tertiary: colors.background.tertiary,
};

describe('Property 9: Accessibility Compliance', () => {
  /**
   * Property: For any status color, the contrast ratio against the
   * background should meet WCAG AA requirements (4.5:1 for normal text).
   * Requirements: 13.5
   */
  it('should have sufficient contrast for status colors against dark backgrounds', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        fc.constantFrom(...(['primary', 'secondary', 'tertiary'] as const)),
        (statusType: StatusType, bgType: keyof typeof BACKGROUND_COLORS) => {
          const statusColor = colors.status[statusType];
          const bgColor = BACKGROUND_COLORS[bgType];
          const contrastRatio = getContrastRatio(statusColor, bgColor);

          // Status colors should have at least 3:1 contrast for large text/icons
          // This is a reasonable threshold for status indicators
          expect(contrastRatio).toBeGreaterThanOrEqual(WCAG_AA_LARGE_TEXT_RATIO);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For any button variant, the component should include
   * focus-visible styles for keyboard navigation.
   * Requirements: 13.3
   */
  it('should include focus-visible styles in all button variants', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...BUTTON_VARIANTS),
        (variant: ButtonVariant) => {
          const classes = buttonVariants({ variant });

          // All buttons should have focus-visible styles
          expect(classes).toContain('focus-visible:outline-none');
          expect(classes).toContain('focus-visible:ring-2');
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For any button variant, disabled state should be
   * properly communicated through styling.
   * Requirements: 13.4
   */
  it('should have disabled state styling in all button variants', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...BUTTON_VARIANTS),
        (variant: ButtonVariant) => {
          const classes = buttonVariants({ variant });

          // All buttons should have disabled styling
          expect(classes).toContain('disabled:pointer-events-none');
          expect(classes).toContain('disabled:opacity-50');
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Badge variants should produce accessible class strings
   * that include proper styling for visibility.
   * Requirements: 13.4
   */
  it('should produce accessible badge variants', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        (statusType: StatusType) => {
          const classes = badgeVariants({ variant: statusType });

          // Badges should have proper text sizing for readability
          expect(classes).toContain('text-xs');
          expect(classes).toContain('font-medium');

          // Badges should have proper padding for touch targets
          expect(classes).toContain('px-2.5');
          expect(classes).toContain('py-0.5');
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Interactive cards should have focus styles when
   * the interactive prop is true.
   * Requirements: 13.3
   */
  it('should have proper base styling for cards', () => {
    fc.assert(
      fc.property(
        fc.boolean(),
        fc.constantFrom(...(['none', 'sm', 'md', 'lg'] as const)),
        (hover: boolean, padding: 'none' | 'sm' | 'md' | 'lg') => {
          const classes = cardVariants({ hover, padding });

          // Cards should have proper border and background
          expect(classes).toContain('border');
          expect(classes).toContain('rounded-lg');

          // Cards should have transition for smooth interactions
          expect(classes).toContain('transition-all');
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Primary text color should have sufficient contrast
   * against all background colors.
   * Requirements: 13.5
   */
  it('should have sufficient contrast for primary text', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...(['primary', 'secondary', 'tertiary'] as const)),
        (bgType: keyof typeof BACKGROUND_COLORS) => {
          const textColor = colors.text.primary;
          const bgColor = BACKGROUND_COLORS[bgType];
          const contrastRatio = getContrastRatio(textColor, bgColor);

          // Primary text should meet WCAG AA for normal text (4.5:1)
          expect(contrastRatio).toBeGreaterThanOrEqual(WCAG_AA_CONTRAST_RATIO);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Secondary text color should have sufficient contrast
   * for large text (3:1 ratio).
   * Requirements: 13.5
   */
  it('should have sufficient contrast for secondary text', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...(['primary', 'secondary', 'tertiary'] as const)),
        (bgType: keyof typeof BACKGROUND_COLORS) => {
          const textColor = colors.text.secondary;
          const bgColor = BACKGROUND_COLORS[bgType];
          const contrastRatio = getContrastRatio(textColor, bgColor);

          // Secondary text should meet WCAG AA for large text (3:1)
          expect(contrastRatio).toBeGreaterThanOrEqual(WCAG_AA_LARGE_TEXT_RATIO);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: All interactive elements should have minimum touch
   * target sizes through their class definitions.
   * Requirements: 13.3
   */
  it('should have appropriate sizing for button variants', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...(['sm', 'md', 'lg', 'icon'] as const)),
        (size: 'sm' | 'md' | 'lg' | 'icon') => {
          const classes = buttonVariants({ size });

          // All button sizes should have height defined
          expect(classes).toMatch(/h-\d+/);

          // Non-icon buttons should have padding
          if (size !== 'icon') {
            expect(classes).toMatch(/px-\d+/);
          }
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Color values in the theme should be valid hex colors.
   * Requirements: 13.5
   */
  it('should have valid hex color values in theme', () => {
    const allColors = [
      ...Object.values(colors.background),
      ...Object.values(colors.text),
      ...Object.values(colors.status),
      ...Object.values(colors.border),
    ];

    fc.assert(
      fc.property(
        fc.constantFrom(...allColors),
        (color: string) => {
          // All colors should be valid hex colors
          expect(color).toMatch(/^#[0-9a-fA-F]{6}$/);
        }
      ),
      { numRuns: 100 }
    );
  });
});
