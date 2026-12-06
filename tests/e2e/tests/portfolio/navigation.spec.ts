import { test, expect } from '../../fixtures/test';
import { PortfolioPage } from '../../pages/portfolio.page';

// The five-tab home (About, Work, Engineering, Live Demo, App), and /app as
// the product's own address. The App tab shows once a project exists, so the
// tests that need it create one.
test.describe('Guest home — five tabs, and the product at /app', () => {
  test('the home page has five tabs, in order', async ({ page, project }) => {
    expect(project.id).toBeGreaterThan(0);
    const portfolio = new PortfolioPage(page);
    await portfolio.openHomeTab('overview');
    // Each tab is an aria-hidden icon then its label.
    await expect(portfolio.homeTabs).toHaveCount(5);
    await expect(portfolio.homeTabs).toContainText(['About', 'Work', 'Engineering', 'Live Demo', 'App']);
  });

  test('/app opens straight on the App tab', async ({ page, project }) => {
    expect(project.id).toBeGreaterThan(0);
    const portfolio = new PortfolioPage(page);
    await portfolio.openApp();
    await expect(portfolio.homeTab('projects')).toHaveAttribute('aria-selected', 'true');
    await expect(portfolio.homePanel('projects')).toBeVisible();
    expect(portfolio.currentPath()).toBe('/app');
  });
});
