/**
 * Network mocks for the "Ask about my experience" chatbot
 * (api/routers/profile_chat.py). The real endpoint calls a hosted LLM that
 * CI has no key for, so E2E fixes the backend's answers here and tests the
 * UI around them; the backend itself is covered by
 * tests/backend/api/test_profile_chat.py and the retrieval eval.
 */
import type { Page } from '@playwright/test';
import { fulfillJson } from './route-helpers';

export interface ProfileAnswer {
  answer: string;
  sources: string[];
  prompt_version: string;
}

export function mockProfileAnswer(overrides: Partial<ProfileAnswer> = {}): ProfileAnswer {
  return { answer: 'Rabin works with Playwright, pytest and Selenium.', sources: ['Automation and testing skills'], prompt_version: 'test', ...overrides };
}

/** Status says enabled/disabled; each question gets `reply` (a body, or an HTTP status). Returns the questions sent. */
export async function mockProfileChat(
  page: Page,
  { enabled = true, reply = mockProfileAnswer() }: { enabled?: boolean; reply?: ProfileAnswer | number } = {},
): Promise<string[]> {
  const asked: string[] = [];
  await page.route((url) => url.pathname === '/api/profile-chat/status', (route) => fulfillJson(route, 200, { enabled }));
  await page.route((url) => url.pathname === '/api/profile-chat', async (route) => {
    asked.push((route.request().postDataJSON() as { question: string }).question);
    if (typeof reply === 'number') await fulfillJson(route, reply, { detail: 'error' });
    else await fulfillJson(route, 200, reply);
  });
  return asked;
}
