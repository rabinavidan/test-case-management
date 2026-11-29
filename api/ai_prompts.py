"""Prompt templates for the AI Test Generation and AI Failure Triage
features, extracted from api/main.py's generate_testcases and triage_run
endpoints so the eval harness (evals/) can run the exact same prompts
against other models (e.g. a local Ollama model) without importing FastAPI
route code or drifting out of sync with what production actually sends.
"""
import hashlib
import json


def prompt_version(text: str) -> str:
    """Short content hash of a prompt — the same algorithm as
    evals/prompt_versions.py (tests/backend/unit/test_ai_prompts.py holds them
    equal), recorded on every AI generation so a human review can be traced
    to the exact prompt text that produced the draft."""
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def _reviewer_feedback_block(rejections: list[dict] | None) -> str:
    """Course milestone M9's in-product feedback loop: drafts a human
    rejected earlier for this suite, with their reason, so the model stops
    repeating them. Empty (prompt text unchanged) when there are none."""
    if not rejections:
        return ""
    lines = "\n".join(f"- {r.get('title', '')}: {r.get('reason', '')}" for r in rejections)
    return (
        "\nReviewers rejected these earlier drafts for this suite. Do not produce them again, "
        f"and avoid the problems they named:\n{lines}"
    )

# One worked example (few-shot). The eval baseline for small models showed
# the main failure is the *shape* of the answer — 20% of runs returned no
# parseable JSON — which a concrete input/output pair fixes better than a
# schema description alone. The example feature (a shopping cart) is
# deliberately outside evals/datasets/test_generation.json and avoids its
# required keywords, so it teaches format without leaking answers.
TESTCASE_GENERATION_FEW_SHOT_EXAMPLE = (
    "Example.\n"
    "Input:\nSuite: Checkout\nFeature description: Shoppers can change the quantity of an item "
    "in their cart; stock is limited to 5 per item.\nGenerate exactly 2 test cases.\n"
    "Output:\n"
    '{"test_cases": ['
    '{"title": "Raising quantity updates the line total", '
    '"description": "Changing quantity recalculates the price of that cart line.", '
    '"steps": "1. Add an item priced 10 to the cart\\n2. Set its quantity to 3", '
    '"expected_result": "The line total shows 30 and the cart total updates", "priority": "high"}, '
    '{"title": "Quantity above stock is capped at 5", '
    '"description": "The cart never holds more units than are in stock.", '
    '"steps": "1. Add an item with 5 in stock\\n2. Set its quantity to 8", '
    '"expected_result": "Quantity is set to 5 and a stock-limit message is shown", "priority": "medium"}'
    "]}"
)

TESTCASE_GENERATION_SYSTEM_PROMPT = (
    "You are a senior QA engineer. Generate detailed, actionable test cases for the given feature. "
    "Each test case must be concise, unambiguous, and cover a distinct scenario. "
    "Respond with ONLY a JSON object matching exactly this schema, no prose or code fences:\n"
    '{"test_cases": [{"title": str, "description": str, "steps": str, '
    '"expected_result": str, "priority": "low"|"medium"|"high"|"critical"}]}\n\n'
    + TESTCASE_GENERATION_FEW_SHOT_EXAMPLE
)


def build_testcase_generation_user_prompt(
    suite_name: str, feature_description: str, count: int, rejections: list[dict] | None = None,
) -> str:
    return (
        f"Suite: {suite_name}\n"
        f"Feature description: {feature_description}\n"
        f"Generate exactly {count} test cases."
        f"{_reviewer_feedback_block(rejections)}"
    )


# ─── Retrieval-grounded variant (course milestone M5) ─────────────────────────
# See api/retrieval.py: when generation runs "grounded", the nearest existing
# test cases in the suite (by embedding similarity) are retrieved and passed
# here as context, so the model can avoid re-covering scenarios that already
# exist and match the suite's established title/style conventions. The plain
# prompt above is kept unchanged as the no-retrieval fallback (used when the
# suite has no existing cases yet, or the caller doesn't opt in).

TESTCASE_GENERATION_GROUNDED_SYSTEM_PROMPT = (
    "You are a senior QA engineer. Generate detailed, actionable test cases for the given feature. "
    "Each test case must be concise, unambiguous, and cover a distinct scenario. "
    "You will also be shown existing test cases already in this suite - do NOT repeat a scenario one "
    "of them already covers (a title or scenario that's effectively the same, even if reworded); "
    "generate only new, distinct scenarios, and match the existing cases' naming and structure style. "
    "Respond with a JSON object matching exactly this schema:\n"
    '{"test_cases": [{"title": str, "description": str, "steps": str, '
    '"expected_result": str, "priority": "low"|"medium"|"high"|"critical"}]}'
)


def build_grounded_testcase_generation_user_prompt(
    suite_name: str, feature_description: str, count: int, similar_cases: list[dict],
    rejections: list[dict] | None = None,
) -> str:
    existing_block = "\n".join(
        f"- {case.get('title', '')}: {case.get('description', '') or '(no description)'}"
        for case in similar_cases
    ) if similar_cases else "(none yet)"
    return (
        f"Suite: {suite_name}\n"
        f"Feature description: {feature_description}\n"
        f"Existing test cases already in this suite (do not duplicate these):\n{existing_block}\n"
        f"Generate exactly {count} NEW test cases not already covered above."
        f"{_reviewer_feedback_block(rejections)}"
    )


def parse_testcase_generation_response(raw: str) -> list[dict]:
    """Strips markdown code fences if present and parses the JSON payload.
    Shared by the live API endpoint and the eval harness so both interpret
    a model's response identically."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    parsed = json.loads(raw)
    return parsed.get("test_cases", [])


TRIAGE_SYSTEM_PROMPT = (
    "You are a senior QA engineer triaging a failed test run. Given the failed/skipped "
    "test cases below — each with its steps, expected result, and any notes the executor "
    "left — write a concise plain-English summary (3-5 sentences) of the likely root "
    "cause(s) tying these failures together, and suggest what to check first. Synthesize "
    "a diagnosis; do not just repeat the list back."
)


def format_triage_problem_line(
    title: str,
    status: str,
    steps: str | None,
    expected_result: str | None,
    notes: str | None,
) -> str:
    return (
        f"- [{status.upper()}] {title}\n"
        f"  Steps: {steps if steps else 'not recorded'}\n"
        f"  Expected result: {expected_result if expected_result else 'not recorded'}\n"
        f"  Executor notes: {notes or 'none'}"
    )


def build_triage_user_prompt(run_name: str, problem_lines: list[str]) -> str:
    return f"Run: {run_name}\n\nFailed/skipped results:\n" + "\n".join(problem_lines)
