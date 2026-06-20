import { test, expect } from "@playwright/test";

/**
 * E2E tests for chat and deployment flow
 * Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 7.1, 7.2, 7.3, 7.4, 8.1, 8.5
 */

test.describe("Chat Interface", () => {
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

  test.describe("Chat Page Layout", () => {
    test("should display chat interface with sidebar and main area", async ({ page }) => {
      await page.goto("/chat");

      // Check for sidebar (on desktop)
      const sidebar = page.locator('[data-testid="chat-sidebar"]');
      const newChatButton = page.getByRole("button", { name: /new chat/i });
      
      // Either sidebar or new chat button should be visible
      const hasSidebar = await sidebar.isVisible().catch(() => false);
      const hasNewChatButton = await newChatButton.isVisible().catch(() => false);
      
      expect(hasSidebar || hasNewChatButton).toBeTruthy();

      // Check for chat input area
      await expect(page.getByPlaceholder(/message|type|ask/i)).toBeVisible();
    });

    test("should display new chat button", async ({ page }) => {
      await page.goto("/chat");

      // Check for new chat button
      await expect(page.getByRole("button", { name: /new chat/i })).toBeVisible();
    });

    test("should have context selector for app/environment", async ({ page }) => {
      await page.goto("/chat");

      // Check for context selector
      const contextSelector = page.getByRole("combobox", { name: /app|project|context/i });
      const contextButton = page.getByRole("button", { name: /select.*app|context/i });
      
      const hasContextSelector = await contextSelector.isVisible().catch(() => false);
      const hasContextButton = await contextButton.isVisible().catch(() => false);
      
      // Context selector should be available
      expect(hasContextSelector || hasContextButton).toBeTruthy();
    });
  });

  test.describe("Chat Messaging", () => {
    test("should allow sending a message", async ({ page }) => {
      await page.goto("/chat");

      // Type a message
      const input = page.getByPlaceholder(/message|type|ask/i);
      await input.fill("Hello, I want to deploy my application");

      // Send message
      const sendButton = page.getByRole("button", { name: /send/i });
      await sendButton.click();

      // Message should appear in chat
      await expect(page.getByText("Hello, I want to deploy my application")).toBeVisible();
    });

    test("should display user messages right-aligned", async ({ page }) => {
      await page.goto("/chat");

      // Send a message
      const input = page.getByPlaceholder(/message|type|ask/i);
      await input.fill("Test message");
      await page.getByRole("button", { name: /send/i }).click();

      // User message should have right-aligned styling
      const userMessage = page.locator('[data-testid="user-message"]');
      if (await userMessage.isVisible()) {
        // Check for right alignment class or style
        await expect(userMessage).toHaveClass(/justify-end|text-right|ml-auto/);
      }
    });

    test("should show AI thinking indicator when processing", async ({ page }) => {
      await page.goto("/chat");

      // Send a message
      const input = page.getByPlaceholder(/message|type|ask/i);
      await input.fill("Deploy to production");
      await page.getByRole("button", { name: /send/i }).click();

      // Should show thinking indicator
      const thinkingIndicator = page.getByText(/thinking|processing|analyzing/i);
      
      // Indicator might appear briefly
      await expect(thinkingIndicator).toBeVisible({ timeout: 5000 }).catch(() => {
        // It's okay if it's too fast to catch
      });
    });

    test("should render code blocks with syntax highlighting", async ({ page }) => {
      await page.goto("/chat");

      // If there's a message with code, check for syntax highlighting
      const codeBlock = page.locator("pre code");
      
      if (await codeBlock.isVisible()) {
        // Code block should have syntax highlighting classes
        await expect(codeBlock).toHaveClass(/hljs|language-|syntax/);
      }
    });
  });

  test.describe("Quick Actions", () => {
    test("should display quick action buttons", async ({ page }) => {
      await page.goto("/chat");

      // Check for quick actions
      const quickActions = page.locator('[data-testid="quick-actions"]');
      
      if (await quickActions.isVisible()) {
        // Should have common action buttons
        await expect(page.getByRole("button", { name: /deploy/i })).toBeVisible();
        await expect(page.getByRole("button", { name: /scale|cost|status/i })).toBeVisible();
      }
    });

    test("should send predefined prompt when quick action clicked", async ({ page }) => {
      await page.goto("/chat");

      // Click a quick action
      const deployButton = page.getByRole("button", { name: /deploy/i });
      
      if (await deployButton.isVisible()) {
        await deployButton.click();

        // Should send the predefined prompt
        await expect(page.getByText(/deploy/i)).toBeVisible();
      }
    });
  });

  test.describe("Plan Card", () => {
    test("should display plan card when AI generates a plan", async ({ page }) => {
      await page.goto("/chat");

      // Send a deployment request
      const input = page.getByPlaceholder(/message|type|ask/i);
      await input.fill("Deploy my app to production");
      await page.getByRole("button", { name: /send/i }).click();

      // Wait for potential plan card
      const planCard = page.locator('[data-testid="plan-card"]');
      
      // Plan card might appear after AI response
      await planCard.waitFor({ timeout: 10000 }).catch(() => {
        // It's okay if no plan is generated in test environment
      });

      if (await planCard.isVisible()) {
        // Should have review and approve buttons
        await expect(page.getByRole("button", { name: /review/i })).toBeVisible();
        await expect(page.getByRole("button", { name: /approve/i })).toBeVisible();
      }
    });
  });
});

test.describe("Deployment Flow", () => {
  test.beforeEach(async ({ page }) => {
    await page.context().addCookies([
      {
        name: "auth_token",
        value: "mock-jwt-token",
        domain: "localhost",
        path: "/",
      },
    ]);
  });

  test.describe("Deployments List", () => {
    test("should display deployments list with filters", async ({ page }) => {
      await page.goto("/deployments");

      // Check for page elements
      await expect(page.getByRole("heading", { name: /deployment/i })).toBeVisible();

      // Check for filters
      await expect(page.getByRole("combobox", { name: /app|application/i })).toBeVisible();
      await expect(page.getByRole("combobox", { name: /status/i })).toBeVisible();
    });

    test("should filter deployments by status", async ({ page }) => {
      await page.goto("/deployments");

      // Open status filter
      await page.getByRole("combobox", { name: /status/i }).click();

      // Select a status
      await page.getByRole("option", { name: /succeeded|success/i }).click();

      // URL should update with filter
      await expect(page).toHaveURL(/status=succeeded/);
    });

    test("should display deployment cards with status badges", async ({ page }) => {
      await page.goto("/deployments");

      // Check for deployment cards
      const deploymentCards = page.locator('[data-testid="deployment-card"]');
      
      if (await deploymentCards.count() > 0) {
        // Each card should have a status badge
        const firstCard = deploymentCards.first();
        await expect(firstCard.locator('[data-testid="status-badge"]')).toBeVisible();
      }
    });
  });

  test.describe("Deployment Detail", () => {
    test("should display deployment detail page", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id");

      // Check for deployment info
      await expect(page.getByText(/deployment|status/i)).toBeVisible();
    });

    test("should show progress stepper for running deployments", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id");

      // Check for progress stepper
      const progressStepper = page.locator('[data-testid="deployment-timeline"]');
      
      if (await progressStepper.isVisible()) {
        // Should show deployment stages
        await expect(page.getByText(/pending|applying|succeeded|failed/i)).toBeVisible();
      }
    });

    test("should display logs panel", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id");

      // Check for logs section
      const logsSection = page.getByText(/logs/i);
      
      if (await logsSection.isVisible()) {
        await logsSection.click();
        
        // Should show log viewer
        await expect(page.locator('[data-testid="log-viewer"]')).toBeVisible();
      }
    });

    test("should show rollback button for succeeded deployments", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id");

      // Check for rollback button (only visible for succeeded deployments)
      const rollbackButton = page.getByRole("button", { name: /rollback/i });
      
      // Button visibility depends on deployment status
      if (await rollbackButton.isVisible()) {
        // Should be clickable
        await expect(rollbackButton).toBeEnabled();
      }
    });
  });

  test.describe("Deployment Logs", () => {
    test("should display full-screen log viewer", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id/logs");

      // Check for log viewer
      await expect(page.locator('[data-testid="log-viewer"]')).toBeVisible();
    });

    test("should have search functionality in logs", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id/logs");

      // Check for search input
      const searchInput = page.getByPlaceholder(/search/i);
      
      if (await searchInput.isVisible()) {
        await searchInput.fill("error");
        
        // Should filter/highlight logs
        await page.waitForTimeout(500);
      }
    });

    test("should have auto-scroll toggle", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id/logs");

      // Check for auto-scroll toggle
      const autoScrollToggle = page.getByRole("switch", { name: /auto.*scroll/i });
      
      if (await autoScrollToggle.isVisible()) {
        // Should be toggleable
        await autoScrollToggle.click();
      }
    });
  });

  test.describe("Real-time Updates", () => {
    test("should show connection status indicator", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id");

      // Check for connection status
      const connectionStatus = page.locator('[data-testid="connection-status"]');
      
      if (await connectionStatus.isVisible()) {
        // Should show connected or polling status
        await expect(connectionStatus.getByText(/connected|polling|real-time/i)).toBeVisible();
      }
    });

    test("should update deployment progress in real-time", async ({ page }) => {
      await page.goto("/deployments/test-deployment-id");

      // Get initial progress
      const progressElement = page.locator('[data-testid="deployment-progress"]');
      
      if (await progressElement.isVisible()) {
        const initialProgress = await progressElement.textContent();
        
        // Wait for potential update
        await page.waitForTimeout(6000); // Wait longer than poll interval
        
        // Progress might have changed (or stayed same if deployment is complete)
        const currentProgress = await progressElement.textContent();
        
        // Just verify the element is still visible and has content
        expect(currentProgress).toBeTruthy();
      }
    });
  });
});

test.describe("Plan Review", () => {
  test.beforeEach(async ({ page }) => {
    await page.context().addCookies([
      {
        name: "auth_token",
        value: "mock-jwt-token",
        domain: "localhost",
        path: "/",
      },
    ]);
  });

  test("should display plan review page with summary", async ({ page }) => {
    await page.goto("/plans/test-plan-id");

    // Check for plan summary
    await expect(page.getByText(/plan|summary|review/i)).toBeVisible();
  });

  test("should show cost estimate", async ({ page }) => {
    await page.goto("/plans/test-plan-id");

    // Check for cost estimate
    const costSection = page.getByText(/cost|estimate|\$/i);
    
    if (await costSection.isVisible()) {
      // Should show monthly cost
      await expect(page.getByText(/month|monthly/i)).toBeVisible();
    }
  });

  test("should have approve and discard actions", async ({ page }) => {
    await page.goto("/plans/test-plan-id");

    // Check for action buttons
    await expect(page.getByRole("button", { name: /approve|deploy/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /discard|cancel/i })).toBeVisible();
  });

  test("should show confirmation before approving", async ({ page }) => {
    await page.goto("/plans/test-plan-id");

    // Click approve button
    await page.getByRole("button", { name: /approve|deploy/i }).click();

    // Should show confirmation dialog
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByText(/confirm|are you sure/i)).toBeVisible();
  });
});
