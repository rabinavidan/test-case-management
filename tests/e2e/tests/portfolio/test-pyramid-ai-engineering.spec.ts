import { test as guestTest, expect as guestExpect } from '@playwright/test';
import { test as authTest, expect as authExpect } from '../../fixtures/auth.fixture';

// Milestone 3 of the portfolio plan: Test Pyramid + Shift-Left + AI-First
// Quality Engineering. Test counts are real numbers measured directly from
// this repo's own suites (pytest --collect-only per layer, `playwright
// test --list` for the TS suite) - these
// assertions double as a guard against the displayed counts silently
// drifting from what's actually true.

guestTest.describe('Guest recruiter view — Test Pyramid & AI-First Engineering', () => {
  guestTest.beforeEach(async ({ page }) => {
    await page.goto('/#projects');
    await page.waitForLoadState('networkidle');
  });

  guestTest('the Live Demo AI-pipeline section renders animated right after the hero banner', async ({ page }) => {
    await page.getByTestId('home-tab-demo').click();
    const heroCard = page.locator('.owner-banner');
    const demoSection = page.getByTestId('ai-live-demo-section');
    await guestExpect(heroCard).toBeVisible();
    await guestExpect(demoSection).toBeVisible();

    // Placement: the demo section must sit right after the hero banner and
    // before the rest of the page (not buried further down).
    const heroFollowedByDemo = await page.evaluate(() => {
      const hero = document.querySelector('.owner-banner');
      const demo = document.querySelector('[data-testid="ai-live-demo-section"]');
      const tourBanner = document.querySelector('[data-testid="recruiter-tour-banner"]');
      if (!hero || !demo) return false;
      const heroBeforeDemo = !!(hero.compareDocumentPosition(demo) & Node.DOCUMENT_POSITION_FOLLOWING);
      const demoBeforeTour = !tourBanner || !!(demo.compareDocumentPosition(tourBanner) & Node.DOCUMENT_POSITION_FOLLOWING);
      return heroBeforeDemo && demoBeforeTour;
    });
    guestExpect(heroFollowedByDemo).toBe(true);

    // assertion-change-approved: the walkthrough is no longer called a Live Demo, and its label now reads as the owner asked
    await guestExpect(demoSection.getByRole('heading', { name: 'AI in the CI/CD Pipeline' })).toBeVisible();
    await guestExpect(demoSection.getByText('Illustrative walkthrough. No live AI calls.')).toBeVisible();
    await guestExpect(demoSection.getByText(/Live Demo/)).toHaveCount(0);
    // Exact: the replay's step label ("Step 2/7 · AI PR Steward") repeats the
    // running stage's title, so a substring match can find two elements.
    await guestExpect(demoSection.getByText('AI PR Steward', { exact: true })).toBeVisible();
    await guestExpect(demoSection.getByText('Playwright Healer', { exact: true })).toBeVisible();
    await guestExpect(demoSection.getByText('CI green → merged', { exact: true })).toBeVisible();
  });

  guestTest('the Test Pyramid section shows all four levels with real counts', async ({ page }) => {
    await page.getByTestId('home-tab-engineering').click();
    await page.getByTestId('home-subtab-strategy').click();
    const section = page.getByTestId('test-pyramid-section');
    await guestExpect(section).toBeVisible();

    await guestExpect(section.getByText('Unit', { exact: true })).toBeVisible();
    await guestExpect(section.getByText('Component', { exact: true })).toBeVisible();
    await guestExpect(section.getByText('API / Integration / Contract')).toBeVisible();
    await guestExpect(section.getByText('E2E', { exact: true })).toBeVisible();

    // assertion-change-approved: counts re-measured from the repository (see TEST_PYRAMID_LEVELS in static/app.js)
    await guestExpect(section.getByText('501 tests')).toBeVisible();
    await guestExpect(section.getByText('170 tests')).toBeVisible();
    await guestExpect(section.getByText('368 tests')).toBeVisible();
    await guestExpect(section.getByText('304 tests')).toBeVisible();
  });

  guestTest('the Shift-Left strategy statement is present', async ({ page }) => {
    await page.getByTestId('home-tab-engineering').click();
    await page.getByTestId('home-subtab-strategy').click();
    const section = page.getByTestId('test-pyramid-section');
    await guestExpect(section.getByText(/Shift-Left strategy/i)).toBeVisible();
    await guestExpect(section.getByText(/critical customer journeys/i)).toBeVisible();
  });

  guestTest('the AI-First Engineering section shows at least four repo-backed workflows', async ({ page }) => {
    await page.getByTestId('home-tab-engineering').click();
    await page.getByTestId('home-subtab-ai').click();
    const section = page.getByTestId('ai-first-engineering-section');
    await guestExpect(section).toBeVisible();
    await guestExpect(section.getByText('AI Test-Case Generation')).toBeVisible();
    await guestExpect(section.getByText('Test-Plan Gap Review')).toBeVisible();
    await guestExpect(section.getByText('Coverage-Gap Agent')).toBeVisible();
    await guestExpect(section.getByText('Flaky-Test Detection')).toBeVisible();
    await guestExpect(section.getByText('AI PR Steward')).toBeVisible();
    await guestExpect(section.getByText('Playwright Planning, Generation & Healing')).toBeVisible();
    await guestExpect(section.getByText('Agentic Failure Triage (Tool Use)')).toBeVisible();
    await guestExpect(section.getByText('Evals & Human-in-the-Loop')).toBeVisible();
  });

  guestTest('the AI roadmap lists M7–M10 and reliability guards R1–R2 as done', async ({ page }) => {
    await page.getByTestId('home-tab-engineering').click();
    await page.getByTestId('home-subtab-ai').click();
    const roadmap = page.getByTestId('ai-first-engineering-section').getByTestId('ai-roadmap');
    await guestExpect(roadmap).toBeVisible();
    for (const id of ['M7', 'M8', 'M9', 'M10', 'R1', 'R2']) {
      await guestExpect(roadmap.locator('li', { hasText: id })).toContainText('Done');
    }
    // Nothing left planned: every roadmap item carries the Done badge.
    await guestExpect(roadmap.getByText('Planned', { exact: true })).toHaveCount(0);
  });

  guestTest('the "See the pipeline" button opens a static AI-pipeline walkthrough modal', async ({ page }) => {
    await page.getByTestId('home-tab-engineering').click();
    await page.getByTestId('home-subtab-ai').click();
    const section = page.getByTestId('ai-first-engineering-section');
    const demoButton = section.getByTestId('ai-pipeline-demo-btn');
    await guestExpect(demoButton).toBeVisible();
    await guestExpect(demoButton).toHaveText(/See the pipeline/);

    await demoButton.click();

    const modalBox = page.getByTestId('modal-box');
    await guestExpect(modalBox).toBeVisible();
    await guestExpect(page.getByTestId('modal-title')).toHaveText(/AI Agents in This Repo/);

    const demo = page.getByTestId('ai-pipeline-demo');
    await guestExpect(demo).toBeVisible();
    await guestExpect(demo.getByText('Illustrative walkthrough. No live AI calls.')).toBeVisible();
    // Exact, as above: the step label repeats the running stage's title.
    await guestExpect(demo.getByText('AI PR Steward', { exact: true })).toBeVisible();
    await guestExpect(demo.getByText('Playwright Healer', { exact: true })).toBeVisible();
    await guestExpect(demo.getByText('CI green → merged', { exact: true })).toBeVisible();

    await page.getByTestId('modal-close-btn').click();
    await guestExpect(page.getByTestId('modal-overlay')).toHaveClass(/hidden/);
  });
});

authTest.describe('Signed-in view — M3 sections are guest-only', () => {
  authTest.beforeEach(async ({ page, authToken }) => {
    await page.addInitScript((token) => localStorage.setItem('tf_token', token), authToken);
    await page.goto('/#projects');
    await page.waitForLoadState('networkidle');
  });

  authTest('Test Pyramid and AI-First Engineering sections do not show for a signed-in user', async ({ page }) => {
    await authExpect(page.getByTestId('test-pyramid-section')).toHaveCount(0);
    await authExpect(page.getByTestId('ai-first-engineering-section')).toHaveCount(0);
    await authExpect(page.getByTestId('ai-pipeline-demo-btn')).toHaveCount(0);
    await authExpect(page.getByTestId('ai-live-demo-section')).toHaveCount(0);
  });
});
