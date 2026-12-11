import { test, expect } from '@playwright/test';

test('Research AI Full E2E Flow', async ({ page }) => {
  // 1. Open application
  await page.goto('/');

  // Should redirect to login
  await expect(page).toHaveURL(/.*\/login/);

  // 2. Register user
  await page.click('text=Sign up');
  
  const uniqueId = Date.now();
  const testEmail = `e2e_user_${uniqueId}@example.com`;
  
  await page.fill('input[type="text"]', 'E2E User');
  await page.fill('input[type="email"]', testEmail);
  await page.fill('input[type="password"]', 'SecurePass123!');
  await page.click('button[type="submit"]');

  // Should automatically log in and go to dashboard
  await expect(page).toHaveURL('/');
  
  // 5. Open dashboard (already there)
  await expect(page.locator('text=New Research')).toBeVisible();

  // 6. Create research project
  await page.click('text=New Research');
  await expect(page).toHaveURL(/.*\/research\/new/);

  // 8. Enter real research question
  const query = "What are the latest advancements in quantum error correction as of 2024?";
  await page.fill('textarea[placeholder*="topic"]', query);
  
  // 10. Start research
  await page.click('button:has-text("Start")');

  // Wait for redirect to details page
  await expect(page).toHaveURL(/.*\/research\/[^/]+/);
  
  // 11. Observe live SSE events & 12. Verify research status transitions
  await expect(page.locator('text=Extracting data from sources...').or(page.locator('text=Verifying claims'))).toBeVisible({ timeout: 15000 });
  
  // Wait for Awaiting Human Review
  await expect(page.locator('text=Awaiting human review')).toBeVisible({ timeout: 60000 });

  // 13. Open sources
  await page.click('text=Sources Extracted');
  await expect(page.locator('text=Source Document')).toBeVisible();
  await page.keyboard.press('Escape'); // Close modal

  // 14. Open evidence (via claims)
  await page.click('text=Fact Claims');
  await expect(page.locator('text=Evidence passages')).toBeVisible();
  await page.keyboard.press('Escape');

  // 18 & 19. Reach human approval
  await page.click('button:has-text("Approve Report")');

  // 20. Generate final report (wait for completed status)
  await expect(page.locator('text=Completed').first()).toBeVisible({ timeout: 30000 });

  // 21. Open report (already visible on left)
  await expect(page.locator('text=Final Synthesis Report')).toBeVisible();
  
  // 25. Return to dashboard
  await page.goto('/');
  await expect(page.locator(`text=${query}`).first()).toBeVisible();
});
