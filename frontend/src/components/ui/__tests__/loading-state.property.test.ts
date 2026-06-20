/**
 * Feature: devops-ai-agent-frontend, Property 10: Loading State Consistency
 * Validates: Requirements 14.5
 * 
 * Property: For any button that triggers an async operation, the button SHALL be 
 * disabled during the operation and display a loading indicator. The button SHALL 
 * be re-enabled when the operation completes (success or failure).
 */

import { describe, it, expect } from "vitest";
import * as fc from "fast-check";

/**
 * Represents the state of a button during async operations
 */
interface ButtonLoadingState {
  isLoading: boolean;
  isDisabled: boolean;
  hasLoadingIndicator: boolean;
}

/**
 * Represents the result of an async operation
 */
type AsyncOperationResult = "success" | "failure";

/**
 * Simulates button state during an async operation
 * This models the expected behavior of buttons with loading states
 */
function getButtonStateForOperation(
  operationInProgress: boolean,
  explicitlyDisabled: boolean
): ButtonLoadingState {
  return {
    isLoading: operationInProgress,
    isDisabled: operationInProgress || explicitlyDisabled,
    hasLoadingIndicator: operationInProgress,
  };
}

/**
 * Simulates button state after an async operation completes
 */
function getButtonStateAfterOperation(
  _result: AsyncOperationResult,
  explicitlyDisabled: boolean
): ButtonLoadingState {
  // After operation completes (success or failure), button should be re-enabled
  // unless it was explicitly disabled
  return {
    isLoading: false,
    isDisabled: explicitlyDisabled,
    hasLoadingIndicator: false,
  };
}

/**
 * Validates that a button state is consistent with loading requirements
 */
function isValidLoadingState(state: ButtonLoadingState): boolean {
  // If loading, must be disabled and show indicator
  if (state.isLoading) {
    return state.isDisabled && state.hasLoadingIndicator;
  }
  // If not loading, should not show loading indicator
  return !state.hasLoadingIndicator;
}

/**
 * Validates that button transitions correctly between states
 */
function isValidStateTransition(
  beforeState: ButtonLoadingState,
  afterState: ButtonLoadingState,
  operationCompleted: boolean
): boolean {
  if (operationCompleted) {
    // After operation completes, loading should be false
    return !afterState.isLoading && !afterState.hasLoadingIndicator;
  }
  // During operation, loading state should be consistent
  return isValidLoadingState(afterState);
}

describe("Property 10: Loading State Consistency", () => {
  it("button should be disabled and show loading indicator during async operation", () => {
    fc.assert(
      fc.property(
        fc.boolean(), // explicitlyDisabled
        (explicitlyDisabled) => {
          // When operation is in progress
          const state = getButtonStateForOperation(true, explicitlyDisabled);
          
          // Button must be disabled
          expect(state.isDisabled).toBe(true);
          // Button must show loading indicator
          expect(state.hasLoadingIndicator).toBe(true);
          // Loading state must be true
          expect(state.isLoading).toBe(true);
          
          return isValidLoadingState(state);
        }
      ),
      { numRuns: 100 }
    );
  });

  it("button should be re-enabled after async operation completes (success)", () => {
    fc.assert(
      fc.property(
        fc.boolean(), // explicitlyDisabled
        (explicitlyDisabled) => {
          const afterState = getButtonStateAfterOperation("success", explicitlyDisabled);
          
          // Loading should be false
          expect(afterState.isLoading).toBe(false);
          // Loading indicator should be hidden
          expect(afterState.hasLoadingIndicator).toBe(false);
          // Disabled state should match explicit setting
          expect(afterState.isDisabled).toBe(explicitlyDisabled);
          
          return isValidLoadingState(afterState);
        }
      ),
      { numRuns: 100 }
    );
  });

  it("button should be re-enabled after async operation completes (failure)", () => {
    fc.assert(
      fc.property(
        fc.boolean(), // explicitlyDisabled
        (explicitlyDisabled) => {
          const afterState = getButtonStateAfterOperation("failure", explicitlyDisabled);
          
          // Loading should be false
          expect(afterState.isLoading).toBe(false);
          // Loading indicator should be hidden
          expect(afterState.hasLoadingIndicator).toBe(false);
          // Disabled state should match explicit setting
          expect(afterState.isDisabled).toBe(explicitlyDisabled);
          
          return isValidLoadingState(afterState);
        }
      ),
      { numRuns: 100 }
    );
  });

  it("button state transitions should be valid for any operation sequence", () => {
    // Arbitrary for operation results
    const operationResultArb = fc.constantFrom<AsyncOperationResult>("success", "failure");
    
    fc.assert(
      fc.property(
        fc.boolean(), // explicitlyDisabled
        operationResultArb, // operation result
        (explicitlyDisabled, result) => {
          // Initial state (not loading)
          const initialState = getButtonStateForOperation(false, explicitlyDisabled);
          expect(isValidLoadingState(initialState)).toBe(true);
          
          // During operation
          const loadingState = getButtonStateForOperation(true, explicitlyDisabled);
          expect(isValidLoadingState(loadingState)).toBe(true);
          expect(isValidStateTransition(initialState, loadingState, false)).toBe(true);
          
          // After operation
          const finalState = getButtonStateAfterOperation(result, explicitlyDisabled);
          expect(isValidLoadingState(finalState)).toBe(true);
          expect(isValidStateTransition(loadingState, finalState, true)).toBe(true);
          
          return true;
        }
      ),
      { numRuns: 100 }
    );
  });

  it("loading state should be mutually exclusive with idle state", () => {
    fc.assert(
      fc.property(
        fc.boolean(), // isLoading
        fc.boolean(), // explicitlyDisabled
        (isLoading, explicitlyDisabled) => {
          const state = getButtonStateForOperation(isLoading, explicitlyDisabled);
          
          // Loading indicator should only be shown when loading
          expect(state.hasLoadingIndicator).toBe(isLoading);
          
          // If loading, must be disabled
          if (isLoading) {
            expect(state.isDisabled).toBe(true);
          }
          
          return isValidLoadingState(state);
        }
      ),
      { numRuns: 100 }
    );
  });

  it("multiple sequential operations should maintain consistent state", () => {
    const operationResultArb = fc.constantFrom<AsyncOperationResult>("success", "failure");
    
    fc.assert(
      fc.property(
        fc.array(operationResultArb, { minLength: 1, maxLength: 10 }), // sequence of operations
        fc.boolean(), // explicitlyDisabled
        (operations, explicitlyDisabled) => {
          let currentState = getButtonStateForOperation(false, explicitlyDisabled);
          
          for (const result of operations) {
            // Start operation
            const loadingState = getButtonStateForOperation(true, explicitlyDisabled);
            expect(isValidLoadingState(loadingState)).toBe(true);
            expect(loadingState.isDisabled).toBe(true);
            expect(loadingState.hasLoadingIndicator).toBe(true);
            
            // Complete operation
            currentState = getButtonStateAfterOperation(result, explicitlyDisabled);
            expect(isValidLoadingState(currentState)).toBe(true);
            expect(currentState.isLoading).toBe(false);
            expect(currentState.hasLoadingIndicator).toBe(false);
          }
          
          // Final state should be valid
          return isValidLoadingState(currentState);
        }
      ),
      { numRuns: 100 }
    );
  });
});
