"""Judge calibration (evals/judge_calibration.py, evals/calibrate_judge.py,
the verdict rubric in evals/llm_judge.py). No real model: scripted clients
and an OllamaClient on httpx.MockTransport."""
import json

import httpx
import pytest

from evals import calibrate_judge
from evals.judge_calibration import (
    build_labeled_items,
    cohen_kappa,
    confusion_matrix,
    false_fail_rate,
    false_pass_rate,
    gate,
    judge_flip_rate,
    majority,
    summarize,
)
from evals.llm_judge import (
    JUDGE_RUBRIC_SINGLE_TESTCASE,
    build_judge_prompt_for_single_testcase,
    parse_judge_verdict,
)
from evals.ollama_client import OllamaClient

DATASET = {"cases": [{
    "id": "c1", "source": "seed", "suite_name": "Auth", "feature_description": "Password reset",
    "accepted_titles": ["Reset link expires after 30 minutes", "  "],
    "rejected": [{"title": "Verify the page loads", "reason": "Too vague"}, {"title": "", "reason": "x"}],
}]}


# ── labeled items ───────────────────────────────────────────────────────────

def test_build_labeled_items_labels_and_skips_empty_titles():
    items = build_labeled_items(DATASET)
    assert [(i["title"], i["human_label"]) for i in items] == [
        ("Reset link expires after 30 minutes", "pass"), ("Verify the page loads", "fail")]
    assert items[1]["human_reason"] == "Too vague"
    assert all(i["source"] == "seed" and i["feature_description"] == "Password reset" for i in items)


def test_default_datasets_reach_the_trusted_size():
    items = [i for p in calibrate_judge.DEFAULT_DATASETS for i in build_labeled_items(json.loads(p.read_text()))]
    assert len(items) >= 30
    labels = [i["human_label"] for i in items]
    assert 0.35 <= labels.count("fail") / len(labels) <= 0.65, "roughly balanced"


# ── metrics ─────────────────────────────────────────────────────────────────

def test_kappa_perfect_agreement():
    assert cohen_kappa([(True, True), (False, False), (True, True), (False, False)]) == 1.0


def test_kappa_total_disagreement_is_negative():
    assert cohen_kappa([(True, False), (False, True)]) == -1.0


def test_kappa_chance_level_is_about_zero():
    pairs = [(True, True), (True, False), (False, True), (False, False)]
    assert cohen_kappa(pairs) == pytest.approx(0.0)


@pytest.mark.parametrize("pairs,expected", [
    ([(True, True), (True, True)], 1.0),     # one class only, all agree
    ([(True, True), (True, False)], 0.0),    # judge varies, humans one class
    ([], 0.0),
])
def test_kappa_single_class_edge_cases_do_not_divide_by_zero(pairs, expected):
    assert cohen_kappa(pairs) == expected


def test_false_pass_and_false_fail_rates_hand_computed():
    # humans: 3 fail, 2 pass. Judge passes 1 of the fails, fails 1 of the passes.
    pairs = [(False, True), (False, False), (False, False), (True, True), (True, False)]
    assert false_pass_rate(pairs) == pytest.approx(1 / 3)
    assert false_fail_rate(pairs) == pytest.approx(1 / 2)
    assert confusion_matrix(pairs) == {"tp": 1, "fp": 1, "tn": 2, "fn": 1}


def test_majority_and_flip_rate():
    assert majority([True, True, False]) is True
    assert majority([True, False]) is None
    assert majority([]) is None
    assert judge_flip_rate([[True, True, True], [True, False, True], [False]]) == pytest.approx(0.5)


def test_summarize_keeps_no_verdict_items_out_of_agreement():
    results = [
        {"human_label": "pass", "verdicts": [True, True, True]},
        {"human_label": "fail", "verdicts": [False, False, True]},
        {"human_label": "fail", "verdicts": []},
    ]
    s = summarize(results)
    assert (s["items"], s["scored_items"], s["no_verdict_items"]) == (3, 2, 1)
    assert s["agreement"] == 1.0
    assert s["too_small_to_trust"] is True


def test_gate_reports_each_failed_threshold():
    s = {"cohen_kappa": 0.4, "false_pass_rate": 0.3}
    assert len(gate(s, min_kappa=0.6, max_false_pass=0.2)) == 2
    assert gate({"cohen_kappa": 0.8, "false_pass_rate": 0.1}, 0.6, 0.2) == []


# ── verdict prompt and parser ───────────────────────────────────────────────

def test_rubric_asks_for_reasoning_before_verdict():
    assert JUDGE_RUBRIC_SINGLE_TESTCASE.index('"reasoning"') < JUDGE_RUBRIC_SINGLE_TESTCASE.index('"verdict"')
    system, user = build_judge_prompt_for_single_testcase(build_labeled_items(DATASET)[0])
    assert system is JUDGE_RUBRIC_SINGLE_TESTCASE
    assert "Reset link expires after 30 minutes" in user and "Password reset" in user


@pytest.mark.parametrize("raw,expected", [
    ('{"reasoning": "specific", "verdict": "pass"}', (True, "specific")),
    ('```json\n{"reasoning": "vague", "verdict": "FAIL"}\n```', (False, "vague")),
])
def test_parse_judge_verdict(raw, expected):
    assert parse_judge_verdict(raw) == expected


@pytest.mark.parametrize("raw", ['{"reasoning": "x"}', "not json", '{"verdict": "maybe"}'])
def test_parse_judge_verdict_raises_on_bad_output(raw):
    with pytest.raises((KeyError, ValueError)):
        parse_judge_verdict(raw)


# ── CLI end to end ──────────────────────────────────────────────────────────

def _ollama_client(script):
    """OllamaClient on MockTransport; script(user_prompt) -> reply text, or an int HTTP status."""
    def handler(request):
        user = json.loads(request.content)["messages"][1]["content"]
        reply = script(user)
        if isinstance(reply, int):
            return httpx.Response(reply)
        return httpx.Response(200, json={"message": {"content": reply}})
    return OllamaClient(model="judge", http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def _write(tmp_path, cases):
    path = tmp_path / "labels.json"
    path.write_text(json.dumps({"cases": cases}))
    return path


CASES = [{
    "id": "c", "suite_name": "S", "feature_description": "Login",
    "accepted_titles": ["Wrong password shows an error", "Locked account cannot log in"],
    "rejected": [{"title": "Test login", "reason": "Too vague"}, {"title": "Login works", "reason": "Too vague"}],
}]


def test_cli_writes_report_prints_disagreements_and_counts_failures_separately(tmp_path, capsys):
    def script(user):
        if "Locked account" in user:
            return 500                                      # every call fails -> no verdict
        if "Login works" in user:
            return '{"reasoning": "looks fine", "verdict": "pass"}'   # false pass
        passed = "error" in user
        return json.dumps({"reasoning": "r", "verdict": "pass" if passed else "fail"})

    out = tmp_path / "report.json"
    code = calibrate_judge.main(["--dataset", str(_write(tmp_path, CASES)), "--judge-model", "judge",
                                 "--judge-repeats", "3", "--output", str(out)], client=_ollama_client(script))
    assert code == 0
    report = json.loads(out.read_text())
    s = report["summary"]
    assert (s["items"], s["scored_items"], s["no_verdict_items"]) == (4, 3, 1)
    assert s["false_pass_rate"] == 0.5
    assert report["judge_prompt_version"] and report["judge_model"] == "judge"
    printed = capsys.readouterr().out
    assert "Disagreements (1)" in printed and "Login works" in printed and "Too vague" in printed
    assert "too small to trust" in printed


def test_cli_gate_fails_on_a_judge_that_passes_everything(tmp_path):
    client = _ollama_client(lambda user: '{"reasoning": "ok", "verdict": "pass"}')
    code = calibrate_judge.main(["--dataset", str(_write(tmp_path, CASES)), "--judge-model", "judge",
                                 "--judge-repeats", "1", "--gate"], client=client)
    assert code == 1


def test_cli_gate_passes_on_a_judge_that_matches_the_humans(tmp_path):
    accepted = set(CASES[0]["accepted_titles"])

    def script(user):
        title = user.rsplit("Test case title: ", 1)[1].strip()
        return json.dumps({"reasoning": "r", "verdict": "pass" if title in accepted else "fail"})

    code = calibrate_judge.main(["--dataset", str(_write(tmp_path, CASES)), "--judge-model", "judge",
                                 "--judge-repeats", "2", "--gate"], client=_ollama_client(script))
    assert code == 0


def test_cli_passes_the_judge_temperature_through(tmp_path):
    seen = []

    class Client:
        def generate(self, system, user, temperature=0.7):
            seen.append(temperature)
            return '{"reasoning": "r", "verdict": "pass"}'

    calibrate_judge.main(["--dataset", str(_write(tmp_path, CASES)), "--judge-model", "j",
                          "--judge-repeats", "1", "--judge-temperature", "0.7"], client=Client())
    assert set(seen) == {0.7}
