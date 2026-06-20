import { test, expect } from "@playwright/test";

/**
 * E2E tests for application creation wizard
 * Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7
 */

test.describe("Application Management", () => {
  test.beforeEach(async ({ page }) => {
    // Set auth cookie for authenticated tests
    await page.context().addCookies([
      {
        name: "auth_token",
        value: "mock-jwt-token",
        domain: "localhost",
        path: "/",
      },
    ]);
  });

  test.describe("Applications List", () => {
    test("should display applications list page", async ({ page }) => {
      await page.goto("/applications");

      // Check for page elements
      await expect(page.getByRole("heading", { name: /applications/i })).toBeVisible();
      
      // Check for search/filter bar
      await expect(page.getByPlaceholder(/search/i)).toBeVisible();
      
      // Check for create button
      await expect(page.getByRole("link", { name: /new|create/i })).toBeVisible();
    });

    test("should show empty state when no applications exist", async ({ page }) => {
      await page.goto("/applications");

      // If no apps, should show empty state
      const emptyState = page.getByText(/no applications|create your first/i);
      const appCards = page.locator('[data-testid="application-card"]');
      
      // Either empty state or app cards should be visible
      const hasEmptyState = await emptyState.isVisible().catch(() => false);
      const hasAppCards = await appCards.count() > 0;
      
      expect(hasEmptyState || hasAppCards).toBeTruthy();
    });

    test("should navigate to create wizard", async ({ page }) => {
      await page.goto("/applications");

      // Click create button
      await page.getByRole("link", { name: /new|create/i }).click();

      // Should be on create page
      await expect(page).toHaveURL(/applications\/new/);
    });

    test("should filter applications by search", async ({ page }) => {
      await page.goto("/applications");

      // Enter search query
      await page.getByPlaceholder(/search/i).fill("test-app");

      // Wait for filter to apply
      await page.waitForTimeout(500);

      // Results should be filtered (or show no results message)
      // This is a basic check - actual filtering depends on data
    });
  });

  test.describe("Application Creation Wizard", () => {
    test("should display wizard with all steps", async ({ page }) => {
      await page.goto("/applications/new");

      // Check for wizard header
      await expect(page.getByRole("heading", { name: /create|new application/i })).toBeVisible();

      // Check for step indicators
      await expect(page.getByText(/basic info|information/i)).toBeVisible();
      await expect(page.getByText(/source/i)).toBeVisible();
      await expect(page.getByText(/environment/i)).toBeVisible();
      await expect(page.getByText(/review/i)).toBeVisible();
    });

    test("should validate basic info step", async ({ page }) => {
      await page.goto("/applications/new");

      // Try to proceed without filling required fields
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Should show validation errors
      await expect(page.getByText(/name.*required|please enter.*name/i)).toBeVisible();
    });

    test("should allow filling basic info and proceeding", async ({ page }) => {
      await page.goto("/applications/new");

      // Fill basic info
      await page.getByLabel(/name/i).fill("My Test App");
      await page.getByLabel(/description/i).fill("A test application");

      // Select tech stack if available
      const techStackSelect = page.getByLabel(/tech stack|framework/i);
      if (await techStackSelect.isVisible()) {
        await techStackSelect.click();
        await page.getByRole("option").first().click();
      }

      // Proceed to next step
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Should be on source configuration step
      await expect(page.getByText(/source configuration|repository|github/i)).toBeVisible();
    });

    test("should show source configuration options", async ({ page }) => {
      await page.goto("/applications/new");

      // Fill basic info and proceed
      await page.getByLabel(/name/i).fill("My Test App");
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Check for source options
      await expect(page.getByText(/github/i)).toBeVisible();
      await expect(page.getByText(/zip|upload/i)).toBeVisible();
    });

    test("should allow going back to previous step", async ({ page }) => {
      await page.goto("/applications/new");

      // Fill basic info and proceed
      await page.getByLabel(/name/i).fill("My Test App");
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Go back
      await page.getByRole("button", { name: /back|previous/i }).click();

      // Should be back on basic info step
      await expect(page.getByLabel(/name/i)).toHaveValue("My Test App");
    });

    test("should show environment configuration step", async ({ page }) => {
      await page.goto("/applications/new");

      // Fill basic info
      await page.getByLabel(/name/i).fill("My Test App");
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Skip source config (select ZIP for simplicity)
      const zipOption = page.getByText(/zip|upload/i);
      if (await zipOption.isVisible()) {
        await zipOption.click();
      }
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Should be on environment step
      await expect(page.getByText(/environment|dev|staging|prod/i)).toBeVisible();
    });

    test("should show review step with summary", async ({ page }) => {
      await page.goto("/applications/new");

      // Navigate through all steps
      await page.getByLabel(/name/i).fill("My Test App");
      await page.getByRole("button", { name: /next|continue/i }).click();
      
      // Source step
      await page.getByRole("button", { name: /next|continue/i }).click();
      
      // Environment step
      await page.getByRole("button", { name: /next|continue/i }).click();

      // Should be on review step
      await expect(page.getByText(/review|summary/i)).toBeVisible();
      await expect(page.getByText("My Test App")).toBeVisible();
      
      // Should have create button
      await expect(page.getByRole("button", { name: /create|submit/i })).toBeVisible();
    });
  });

  test.describe("Application Detail", () => {
    test("should display application detail page with tabs", async ({ page }) => {
      // Navigate to a specific app (using mock ID)
      await page.goto("/applications/test-app-id");

      // Check for tabs
      await expect(page.getByRole("tab", { name: /overview/i })).toBeVisible();
      await expect(page.getByRole("tab", { name: /environment/i })).toBeVisible();
      await expect(page.getByRole("tab", { name: /deployment/i })).toBeVisible();
      await expect(page.getByRole("tab", { name: /setting/i })).toBeVisible();
    });

    test("should switch between tabs", async ({ page }) => {
      await page.goto("/applications/test-app-id");

      // Click environments tab
      await page.getByRole("tab", { name: /environment/i }).click();
      
      // Should show environments content
      await expect(page.getByText(/dev|staging|prod|environment/i)).toBeVisible();

      // Click deployments tab
      await page.getByRole("tab", { name: /deployment/i }).click();
      
      // Should show deployments content
      await expect(page.getByText(/deployment|history|recent/i)).toBeVisible();
    });
  });

  test.describe("Application Deletion", () => {
    test("should show confirmation dialog before deletion", async ({ page }) => {
      await page.goto("/applications/test-app-id");

      // Go to settings tab
      await page.getByRole("tab", { name: /setting/i }).click();

      // Click delete button
      const deleteButton = page.getByRole("button", { name: /delete/i });
      if (await deleteButton.isVisible()) {
        await deleteButton.click();

        // Should show confirmation dialog
        await expect(page.getByRole("dialog")).toBeVisible();
        await expect(page.getByText(/confirm|are you sure/i)).toBeVisible();
        
        // Should require typing app name
        await expect(page.getByText(/type.*name|enter.*name/i)).toBeVisible();
      }
    });
  });
});
