import { Page, Locator } from '@playwright/test';
import { BasePage } from './base.page';

/**
 * POM for the guest home's portfolio (static/portfolio.js) and the
 * standalone case-study pages it links to (/work/<slug>).
 *
 * HTML landmarks:
 *   .owner-banner                   — the hero
 *   [data-testid=home-tab-<id>]     — top-level home tabs
 *   [data-testid=work-card]         — one Work card (data-work-id)
 *   [data-testid=case-study]        — the <article> of a case-study page
 */
export class PortfolioPage extends BasePage {
  readonly hero:        Locator;
  readonly homeTabs:    Locator;
  readonly workSection: Locator;
  readonly workCards:   Locator;
  readonly caseStudy:   Locator;

  constructor(page: Page) {
    super(page);
    this.hero        = page.locator('.owner-banner');
    this.homeTabs    = page.getByRole('tablist', { name: 'Explore this site' }).getByRole('tab');
    this.workSection = page.getByTestId('work-section');
    this.workCards   = page.getByTestId('work-card');
    this.caseStudy   = page.getByTestId('case-study');
  }

  /** Opens the guest home on one tab (`#home/<tab>`) and waits for it to paint. */
  async openHomeTab(tab: string): Promise<void> {
    await this.navigate(`/#home/${tab}`);
    await this.page.getByTestId(`home-tab-${tab}`).waitFor({ state: 'visible', timeout: this.TIMEOUT_LONG });
  }

  /** Opens the product's own address, /app, and waits for the home tabs. */
  async openApp(): Promise<void> {
    await this.navigate('/app');
    await this.homeTabs.first().waitFor({ state: 'visible', timeout: this.TIMEOUT_LONG });
  }

  homeTab(id: string): Locator {
    return this.page.getByTestId(`home-tab-${id}`);
  }

  homePanel(id: string): Locator {
    return this.page.locator(`#home-panel-${id}`);
  }

  workCard(id: string): Locator {
    return this.workCards.and(this.page.locator(`[data-work-id="${id}"]`));
  }

  /** Field of a Work card: problem, contribution, case-study, source. */
  workField(card: Locator, field: 'problem' | 'contribution' | 'case-study' | 'source'): Locator {
    return card.getByTestId(`work-${field}`);
  }

  async openCaseStudyFrom(card: Locator): Promise<void> {
    await this.workField(card, 'case-study').click();
    await this.caseStudy.waitFor({ state: 'visible', timeout: this.TIMEOUT_LONG });
  }

  async openCaseStudy(slug: string): Promise<void> {
    await this.navigate(`/work/${slug}`);
    await this.caseStudy.waitFor({ state: 'visible', timeout: this.TIMEOUT_LONG });
  }

  caseStudyHeading(): Locator {
    return this.caseStudy.getByRole('heading', { level: 1 });
  }

  caseStudySection(name: string): Locator {
    return this.caseStudy.getByRole('heading', { level: 2, name });
  }

  caseStudyLinks(): Locator {
    return this.caseStudy.getByRole('link');
  }

  currentPath(): string {
    return new URL(this.page.url()).pathname;
  }
}
