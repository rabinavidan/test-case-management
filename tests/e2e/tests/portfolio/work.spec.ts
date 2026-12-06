import { test, expect } from '@playwright/test';
import { PortfolioPage } from '../../pages/portfolio.page';

// The Work cards: three areas of contribution, each told as
// Problem -> Contribution -> Stack, with the code (or case study) behind it.
const CARDS = ['e2e-architecture', 'ci-quality-gates', 'ai-test-generation'];

test.describe('Guest home — Work', () => {
  let portfolio: PortfolioPage;

  test.beforeEach(async ({ page }) => {
    portfolio = new PortfolioPage(page);
    await portfolio.openHomeTab('repos');
  });

  test('shows the three Work cards in order', async () => {
    await expect(portfolio.workSection).toBeVisible();
    await expect(portfolio.workCards).toHaveCount(CARDS.length);
    for (const [i, id] of CARDS.entries()) {
      await expect(portfolio.workCards.nth(i)).toHaveAttribute('data-work-id', id);
    }
  });

  test('every card states a problem and a contribution, and links to the code behind it', async () => {
    for (const id of CARDS) {
      const card = portfolio.workCard(id);
      await expect(portfolio.workField(card, 'problem')).not.toBeEmpty();
      await expect(portfolio.workField(card, 'contribution')).not.toBeEmpty();
      const source = portfolio.workField(card, 'source');
      await expect(source).toHaveAttribute('href', /^https:\/\/github\.com\/rabinavidan\/test-case-management\//);
      await expect(source).toHaveAttribute('target', '_blank');
    }
  });

  test('the E2E card opens its case study', async () => {
    const card = portfolio.workCard('e2e-architecture');
    await portfolio.openCaseStudyFrom(card);
    expect(portfolio.currentPath()).toBe('/work/flaky-tests-were-bugs');
    await expect(portfolio.caseStudyHeading()).toBeVisible();
  });
});

test.describe('Case study — two flaky tests that were product bugs', () => {
  let portfolio: PortfolioPage;

  test.beforeEach(async ({ page }) => {
    portfolio = new PortfolioPage(page);
    await portfolio.openCaseStudy('flaky-tests-were-bugs');
  });

  test('tells each bug as symptom, root cause and fix, under its own heading', async () => {
    await expect(portfolio.caseStudyHeading()).toHaveText('Two flaky tests that were product bugs');
    for (const name of ['The rule', 'Bug 1: a card that changes size after it renders',
      'Bug 2: a timer from a step the user already left', 'What this shows', 'Evidence']) {
      await expect(portfolio.caseStudySection(name)).toBeVisible();
    }
  });

  test('links its evidence to the pull request that fixed both bugs', async () => {
    await expect(portfolio.caseStudyLinks().filter({ hasText: 'Pull request #351' }))
      .toHaveAttribute('href', 'https://github.com/rabinavidan/test-case-management/pull/351');
  });
});
