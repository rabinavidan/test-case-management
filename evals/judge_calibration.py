"""Judge calibration: does the LLM judge agree with human reviewers?

The judge (evals/llm_judge.py) scores AI output, but a judge score only
means something if it tracks what a human would decide. This module turns
human accept/reject decisions into labeled items, asks the judge for a
binary verdict on each (K repeats, majority vote), and reports agreement.

Pure functions here; the model calls and printing live in
evals/calibrate_judge.py.

Metrics (human label is the ground truth, "pass" is the positive class):
  agreement        fraction of items where the judge's majority verdict equals the human label
  cohen_kappa      agreement corrected for chance; 0 = no better than guessing, 1 = perfect
  false_pass_rate  of the items humans REJECTED, the fraction the judge passed - the dangerous one:
                   a gate built on this judge would let bad output through
  false_fail_rate  of the items humans ACCEPTED, the fraction the judge failed - a noisy gate
  judge_flip_rate  fraction of items whose K verdicts were not unanimous - judge self-consistency
"""
from collections import Counter

MIN_TRUSTED_ITEMS = 30


def build_labeled_items(reviewed_dataset: dict) -> list[dict]:
    """One item per accepted title ("pass") and per rejected title ("fail",
    with the reviewer's reason). Same case format as
    evals/datasets/test_generation_reviewed.json."""
    items = []
    for case in reviewed_dataset["cases"]:
        base = {
            "case_id": case["id"],
            "source": case.get("source", "unknown"),
            "suite_name": case.get("suite_name", ""),
            "feature_description": case.get("feature_description", ""),
        }
        for title in case.get("accepted_titles", []):
            if title and title.strip():
                items.append(base | {"title": title.strip(), "human_label": "pass"})
        for rejected in case.get("rejected", []):
            title = (rejected.get("title") or "").strip()
            if title:
                items.append(base | {"title": title, "human_label": "fail",
                                     "human_reason": rejected.get("reason", "")})
    return items


def majority(verdicts: list[bool]) -> bool | None:
    """Majority of the judge's repeats; None for no verdicts or a tie."""
    if not verdicts:
        return None
    counts = Counter(verdicts)
    if counts[True] == counts[False]:
        return None
    return counts[True] > counts[False]


def confusion_matrix(pairs: list[tuple[bool, bool]]) -> dict:
    """pairs are (human_pass, judge_pass)."""
    m = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
    for human, judge in pairs:
        if human and judge:
            m["tp"] += 1
        elif not human and judge:
            m["fp"] += 1
        elif not human and not judge:
            m["tn"] += 1
        else:
            m["fn"] += 1
    return m


def agreement(pairs: list[tuple[bool, bool]]) -> float:
    return sum(h == j for h, j in pairs) / len(pairs) if pairs else 0.0


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float:
    """(p_o - p_e) / (1 - p_e). When chance agreement is already 1 (both
    raters used one class only), kappa is undefined: returns 1.0 if they
    agree on everything, else 0.0, instead of dividing by zero."""
    if not pairs:
        return 0.0
    n = len(pairs)
    p_o = agreement(pairs)
    human_pass = sum(h for h, _ in pairs) / n
    judge_pass = sum(j for _, j in pairs) / n
    p_e = human_pass * judge_pass + (1 - human_pass) * (1 - judge_pass)
    if p_e == 1.0:
        return 1.0 if p_o == 1.0 else 0.0
    return (p_o - p_e) / (1 - p_e)


def false_pass_rate(pairs: list[tuple[bool, bool]]) -> float:
    fails = [j for h, j in pairs if not h]
    return sum(fails) / len(fails) if fails else 0.0


def false_fail_rate(pairs: list[tuple[bool, bool]]) -> float:
    passes = [j for h, j in pairs if h]
    return sum(not j for j in passes) / len(passes) if passes else 0.0


def judge_flip_rate(verdict_lists: list[list[bool]]) -> float:
    """Items with 2+ verdicts that were not unanimous, over items with 2+ verdicts."""
    repeated = [v for v in verdict_lists if len(v) >= 2]
    return sum(len(set(v)) > 1 for v in repeated) / len(repeated) if repeated else 0.0


def summarize(results: list[dict]) -> dict:
    """results: one dict per item with "human_label" and "verdicts" (list of
    bool; empty when every judge call failed). Items with no majority (all
    calls failed, or a tie) are counted separately and left out of the
    agreement metrics - never counted as agreeing."""
    scored, no_verdict = [], 0
    for r in results:
        m = majority(r["verdicts"])
        if m is None:
            no_verdict += 1
        else:
            scored.append((r["human_label"] == "pass", m))
    labels = Counter(r["human_label"] for r in results)
    return {
        "items": len(results),
        "scored_items": len(scored),
        "no_verdict_items": no_verdict,
        "human_pass": labels["pass"],
        "human_fail": labels["fail"],
        "agreement": agreement(scored),
        "cohen_kappa": cohen_kappa(scored),
        "false_pass_rate": false_pass_rate(scored),
        "false_fail_rate": false_fail_rate(scored),
        "judge_flip_rate": judge_flip_rate([r["verdicts"] for r in results]),
        "confusion_matrix": confusion_matrix(scored),
        "too_small_to_trust": len(results) < MIN_TRUSTED_ITEMS,
    }


def gate(summary: dict, min_kappa: float, max_false_pass: float) -> list[str]:
    """Reasons the calibration fails its gate; empty means it passes."""
    reasons = []
    if summary["cohen_kappa"] < min_kappa:
        reasons.append(f"cohen_kappa {summary['cohen_kappa']:.2f} < {min_kappa}")
    if summary["false_pass_rate"] > max_false_pass:
        reasons.append(f"false_pass_rate {summary['false_pass_rate']:.2f} > {max_false_pass}")
    return reasons
