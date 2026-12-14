import { test, expect } from '@playwright/test';
import { ProfileChatPage } from '../../pages/profile-chat.page';
import { mockProfileChat, mockProfileAnswer } from '../../mocks/profile-chat';

// The model's answers are mocked (no LLM key in CI); this covers the UI
// contract: hidden when disabled, ask, cite sources, fail gracefully.
test.describe('Guest home — Ask about my experience', () => {
  let chat: ProfileChatPage;

  test.beforeEach(({ page }) => {
    chat = new ProfileChatPage(page);
  });

  test('is hidden when the backend reports the chatbot disabled', async ({ page }) => {
    await mockProfileChat(page, { enabled: false });
    await chat.openHome();
    await expect(chat.launcher).toHaveCount(0);
  });

  test('opens a labelled dialog with suggested questions', async ({ page }) => {
    await mockProfileChat(page);
    await chat.openHome();
    await expect(chat.launcher).toHaveAttribute('aria-expanded', 'false');
    await chat.open();
    await expect(chat.launcher).toHaveAttribute('aria-expanded', 'true');
    await expect(chat.panel).toContainText('AI-generated');
    await expect(chat.suggestions).toHaveCount(4);
    await expect(chat.input).toBeFocused();
  });

  test('answers a typed question and cites its sources', async ({ page }) => {
    const asked = await mockProfileChat(page);
    await chat.openHome();
    await chat.open();
    await chat.ask('Does Rabin know Selenium?');
    await expect(chat.questions.last()).toHaveText('Does Rabin know Selenium?');
    await expect(chat.answers.last()).toContainText('Playwright, pytest and Selenium');
    await expect(chat.sources.last()).toContainText('Automation and testing skills');
    expect(asked).toEqual(['Does Rabin know Selenium?']);
    await expect(chat.suggestions).toHaveCount(0);
  });

  test('a suggestion sends its own text as the question', async ({ page }) => {
    const asked = await mockProfileChat(page);
    await chat.openHome();
    await chat.open();
    const text = await chat.pickSuggestion(1);
    await expect(chat.answers.last()).toBeVisible();
    expect(asked).toEqual([text]);
  });

  test('renders the answer as text, not HTML', async ({ page }) => {
    await mockProfileChat(page, { reply: mockProfileAnswer({ answer: '<img src=x onerror=alert(1)>', sources: [] }) });
    await chat.openHome();
    await chat.open();
    await chat.ask('Anything?');
    await expect(chat.answers.last()).toHaveText('<img src=x onerror=alert(1)>');
    await expect(chat.sources).toHaveCount(0);
  });

  test('shows a friendly message when the assistant fails', async ({ page }) => {
    await mockProfileChat(page, { reply: 502 });
    await chat.openHome();
    await chat.open();
    await chat.ask('Has Rabin led teams?');
    await expect(chat.error).toContainText('unavailable right now');
  });

  test('explains the rate limit', async ({ page }) => {
    await mockProfileChat(page, { reply: 429 });
    await chat.openHome();
    await chat.open();
    await chat.ask('Has Rabin led teams?');
    await expect(chat.error).toContainText('Too many questions');
  });

  test('closing returns focus to the launcher', async ({ page }) => {
    await mockProfileChat(page);
    await chat.openHome();
    await chat.open();
    await chat.close();
    await expect(chat.panel).toBeHidden();
    await expect(chat.launcher).toBeFocused();
  });
});
