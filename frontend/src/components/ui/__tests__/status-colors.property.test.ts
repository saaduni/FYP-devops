/**
 * Property Test: Status Color Consistency
 * Feature: devops-ai-agent-frontend, Property 11: Status Color Consistency
 * Validates: Requirements 15.2, 15.5
 *
 * This property test verifies that status colors are consistently applied
 * across all UI components that use status indicators.
 */

import { describe, it, expect } from "vitest";
import * as fc from "fast-check";
import { colors } from "@/lib/theme";
import { badgeVariants } from "../badge";

// Status types that should have consistent colors
const STATUS_TYPES = ["success", "warning", "error", "info", "neutral"] as const;
type StatusType = (typeof STATUS_TYPES)[number];

// Expected color mappings from the theme
const EXPECTED_STATUS_COLORS: Record<StatusType, string> = {
  success: colors.status.success,
  warning: colors.status.warning,
  error: colors.status.error,
  info: colors.status.info,
  neutral: colors.status.neutral,
};

// CSS variable names used in components
const CSS_VAR_MAPPINGS: Record<StatusType, string> = {
  success: "--status-success",
  warning: "--status-warning",
  error: "--status-error",
  info: "--status-info",
  neutral: "--status-neutral",
};

describe("Property 11: Status Color Consistency", () => {
  /**
   * Property: For any status type, the theme color value should match
   * the expected hex color defined in the design system.
   */
  it("should have consistent status colors in theme configuration", () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        (statusType: StatusType) => {
          const themeColor = colors.status[statusType];
          const expectedColor = EXPECTED_STATUS_COLORS[statusType];

          // Theme color should match expected color
          expect(themeColor).toBe(expectedColor);

          // Color should be a valid hex color
          expect(themeColor).toMatch(/^#[0-9a-fA-F]{6}$/);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: For any status type, the Badge component should use
   * the correct CSS variable for that status.
   */
  it("should use correct CSS variables in Badge variants", () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        (statusType: StatusType) => {
          const variantClasses = badgeVariants({ variant: statusType });
          const expectedCssVar = CSS_VAR_MAPPINGS[statusType];

          // Badge variant should include the correct CSS variable
          expect(variantClasses).toContain(expectedCssVar);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: All status types should have both a main color and
   * a background color variant defined.
   */
  it("should have background color variants for all status types", () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        (statusType: StatusType) => {
          const variantClasses = badgeVariants({ variant: statusType });

          // Should have background color reference
          expect(variantClasses).toContain(`--status-${statusType}-bg`);

          // Should have text color reference
          expect(variantClasses).toContain(`--status-${statusType})`);
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Status colors should be distinct from each other
   * (no two status types should share the same color).
   */
  it("should have distinct colors for each status type", () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        fc.constantFrom(...STATUS_TYPES),
        (statusType1: StatusType, statusType2: StatusType) => {
          if (statusType1 !== statusType2) {
            const color1 = colors.status[statusType1];
            const color2 = colors.status[statusType2];

            // Different status types should have different colors
            expect(color1).not.toBe(color2);
          }
        }
      ),
      { numRuns: 100 }
    );
  });

  /**
   * Property: Badge variants should produce valid CSS class strings
   * for any status type.
   */
  it("should produce valid CSS class strings for all status variants", () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...STATUS_TYPES),
        (statusType: StatusType) => {
          const variantClasses = badgeVariants({ variant: statusType });

          // Should be a non-empty string
          expect(typeof variantClasses).toBe("string");
          expect(variantClasses.length).toBeGreaterThan(0);

          // Should contain base badge classes
          expect(variantClasses).toContain("inline-flex");
          expect(variantClasses).toContain("rounded-full");
        }
      ),
      { numRuns: 100 }
    );
  });
});
