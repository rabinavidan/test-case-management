import { Page, Locator } from '@playwright/test';
import { BasePage } from './base.page';

/**
 * POM for the guest home's "Ask about my experience" chat
 * (initProfileChat in static/portfolio.js).
 *
 * HTML landmarks:
 *   [data-testid=profile-chat-launcher]  — floating button, aria-expanded
 *   [data-testid=profile-chat-panel]     — the dialog
 *   [data-testid=profile-chat-answer]    — one answer bubble (sources inside)
 */
export class ProfileChatPage extends BasePage {
  readonly launcher:    Locator;
  readonly panel:       Locator;
  readonly input:       Locator;
  readonly suggestions: Locator;
  readonly questions:   Locator;
  readonly answers:     Locator;
  readonly sources:     Locator;
  readonly error:       Locator;
  readonly closeButton: Locator;

  constructor(page: Page) {
    super(page);
    this.launcher    = page.getByTestId('profile-chat-launcher');
    this.panel       = page.getByRole('dialog', { name: 'Ask about my experience' });
    this.input       = page.getByLabel('Your question');
    this.suggestions = page.getByTestId('profile-chat-suggestion');
    this.questions   = page.getByTestId('profile-chat-question');
    this.answers     = page.getByTestId('profile-chat-answer');
    this.sources     = page.getByTestId('profile-chat-sources');
    this.error       = page.getByTestId('profile-chat-error');
    this.closeButton = page.getByRole('button', { name: 'Close chat' });
  }

  /** Opens the guest home and waits until the home tabs have painted. */
  async openHome(): Promise<void> {
    await this.navigate('/#home/overview');
    await this.page.getByTestId('home-tab-overview').waitFor({ state: 'visible', timeout: this.TIMEOUT_LONG });
  }

  async open(): Promise<void> {
    await this.launcher.click();
    await this.panel.waitFor({ state: 'visible' });
  }

  async ask(question: string): Promise<void> {
    await this.input.fill(question);
    await this.input.press('Enter');
  }

  async pickSuggestion(index: number): Promise<string> {
    const suggestion = this.suggestions.nth(index);
    const text = (await suggestion.textContent())?.trim() ?? '';
    await suggestion.click();
    return text;
  }

  async close(): Promise<void> {
    await this.closeButton.click();
  }
}
