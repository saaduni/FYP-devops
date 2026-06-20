import { test, expect } from "@playwright/test";

/**
 * E2E tests for authentication flow
 * Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3
 */

test.describe("Authentication Flow", () => {
  test.beforeEach(async ({ page }) => {
    // Clear any existing auth state
    await page.context().clearCookies();
  });

  test.describe("Login Page", () => {
    test("should display login form with all required elements", async ({ page }) => {
      await page.goto("/login");

      // Check for form elements
      await expect(page.getByRole("heading", { name: /sign in|log in/i })).toBeVisible();
      await expect(page.getByLabel(/email/i)).toBeVisible();
      await expect(page.getByLabel(/password/i)).toBeVisible();
      await expect(page.getByRole("button", { name: /sign in|log in/i })).toBeVisible();
      
      // Check for GitHub OAuth button
      await expect(page.getByRole("button", { name: /github/i })).toBeVisible();
      
      // Check for forgot password link
      await expect(page.getByRole("link", { name: /forgot password/i })).toBeVisible();
      
      // Check for register link
      await expect(page.getByRole("link", { name: /sign up|register|create account/i })).toBeVisible();
    });

    test("should show validation error for empty form submission", async ({ page }) => {
      await page.goto("/login");

      // Submit empty form
      await page.getByRole("button", { name: /sign in|log in/i }).click();

      // Should show validation errors
      await expect(page.getByText(/email.*required|please enter.*email/i)).toBeVisible();
    });

    test("should show error for invalid email format", async ({ page }) => {
      await page.goto("/login");

      // Enter invalid email
      await page.getByLabel(/email/i).fill("invalid-email");
      await page.getByLabel(/password/i).fill("password123");
      await page.getByRole("button", { name: /sign in|log in/i }).click();

      // Should show email format error
      await expect(page.getByText(/invalid email|valid email/i)).toBeVisible();
    });

    test("should show error for incorrect credentials", async ({ page }) => {
      await page.goto("/login");

      // Enter incorrect credentials
      await page.getByLabel(/email/i).fill("wrong@example.com");
      await page.getByLabel(/password/i).fill("wrongpassword");
      await page.getByRole("button", { name: /sign in|log in/i }).click();

      // Should show authentication error (without exposing sensitive details)
      await expect(page.getByText(/invalid|incorrect|failed/i)).toBeVisible();
    });

    test("should redirect to dashboard on successful login", async ({ page }) => {
      await page.goto("/login");

      // Enter valid credentials (mock/test credentials)
      await page.getByLabel(/email/i).fill("test@example.com");
      await page.getByLabel(/password/i).fill("TestPassword123!");
      await page.getByRole("button", { name: /sign in|log in/i }).click();

      // Should redirect to dashboard
      await expect(page).toHaveURL(/dashboard/);
    });

    test("should navigate to register page", async ({ page }) => {
      await page.goto("/login");

      // Click register link
      await page.getByRole("link", { name: /sign up|register|create account/i }).click();

      // Should be on register page
      await expect(page).toHaveURL(/register/);
    });
  });

  test.describe("Register Page", () => {
    test("should display registration form with all required elements", async ({ page }) => {
      await page.goto("/register");

      // Check for form elements
      await expect(page.getByRole("heading", { name: /sign up|register|create account/i })).toBeVisible();
      await expect(page.getByLabel(/username/i)).toBeVisible();
      await expect(page.getByLabel(/email/i)).toBeVisible();
      await expect(page.locator('input[type="password"]').first()).toBeVisible();
      await expect(page.getByRole("button", { name: /sign up|register|create account/i })).toBeVisible();
    });

    test("should show password strength indicator", async ({ page }) => {
      await page.goto("/register");

      // Enter weak password
      await page.locator('input[type="password"]').first().fill("weak");
      
      // Should show password strength indicator
      await expect(page.getByText(/weak|strength/i)).toBeVisible();

      // Enter strong password
      await page.locator('input[type="password"]').first().fill("StrongP@ssw0rd123!");
      
      // Should show improved strength
      await expect(page.getByText(/strong|good|excellent/i)).toBeVisible();
    });

    test("should validate username format", async ({ page }) => {
      await page.goto("/register");

      // Enter invalid username (too short)
      await page.getByLabel(/username/i).fill("ab");
      await page.getByLabel(/email/i).fill("test@example.com");
      await page.locator('input[type="password"]').first().fill("TestPassword123!");
      
      // Trigger validation
      await page.getByRole("button", { name: /sign up|register|create account/i }).click();

      // Should show username validation error
      await expect(page.getByText(/username.*3|at least 3/i)).toBeVisible();
    });

    test("should validate password confirmation match", async ({ page }) => {
      await page.goto("/register");

      // Fill form with mismatched passwords
      await page.getByLabel(/username/i).fill("testuser");
      await page.getByLabel(/email/i).fill("test@example.com");
      
      const passwordInputs = page.locator('input[type="password"]');
      await passwordInputs.first().fill("TestPassword123!");
      await passwordInputs.nth(1).fill("DifferentPassword!");
      
      await page.getByRole("button", { name: /sign up|register|create account/i }).click();

      // Should show password mismatch error
      await expect(page.getByText(/passwords.*match|do not match/i)).toBeVisible();
    });
  });

  test.describe("Protected Routes", () => {
    test("should redirect unauthenticated users to login", async ({ page }) => {
      // Try to access protected route
      await page.goto("/dashboard");

      // Should redirect to login
      await expect(page).toHaveURL(/login/);
    });

    test("should redirect authenticated users away from auth pages", async ({ page }) => {
      // Set auth cookie (mock authentication)
      await page.context().addCookies([
        {
          name: "auth_token",
          value: "mock-jwt-token",
          domain: "localhost",
          path: "/",
        },
      ]);

      // Try to access login page
      await page.goto("/login");

      // Should redirect to dashboard
      await expect(page).toHaveURL(/dashboard/);
    });
  });
});
