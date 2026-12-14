"""CLI: measure the LLM judge against human accept/reject labels.

    python -m evals.calibrate_judge \
      --judge-model qwen2.5:1.5b --judge-repeats 3 \
      --output evals/reports/judge_calibration.json \
      [--gate --min-kappa 0.6 --max-false-pass 0.2]

Prints the metrics and every disagreement (title, human label and reason,
judge verdict and reasoning): the disagreements are the useful output.
See evals/judge_calibration.py for what each metric means.
"""
import argparse
import json
import sys
from pathlib import Path

from evals.judge_calibration import MIN_TRUSTED_ITEMS, build_labeled_items, gate, majority, summarize
from evals.llm_judge import (
    JUDGE_RUBRIC_SINGLE_TESTCASE,
    build_judge_prompt_for_single_testcase,
    parse_judge_verdict,
)
from evals.ollama_client import OllamaClient
from evals.prompt_versions import prompt_version

DEFAULT_DATASETS = [Path("evals/datasets/test_generation_reviewed.json"), Path("evals/datasets/judge_calibration.json")]


def judge_items(items: list[dict], client, repeats: int, temperature: float = 0.0) -> list[dict]:
    """Asks the judge `repeats` times per item. A failed call (unreachable,
    unparseable, bad verdict) is recorded as an error and contributes no
    verdict, so it can never count as agreement."""
    results = []
    for item in items:
        system, user = build_judge_prompt_for_single_testcase(item)
        verdicts, reasons, errors = [], [], []
        for _ in range(repeats):
            try:
                passed, reasoning = parse_judge_verdict(client.generate(system, user, temperature=temperature))
                verdicts.append(passed)
                reasons.append(reasoning)
            except Exception as exc:
                errors.append(str(exc))
        results.append(item | {"verdicts": verdicts, "judge_reasoning": reasons, "judge_errors": errors})
    return results


def disagreements(results: list[dict]) -> list[dict]:
    out = []
    for r in results:
        m = majority(r["verdicts"])
        if m is not None and m != (r["human_label"] == "pass"):
            out.append(r)
    return out


def _print_report(summary: dict, results: list[dict], model: str) -> None:
    print(f"Judge calibration: {model}, {summary['items']} labeled items "
          f"({summary['human_pass']} pass / {summary['human_fail']} fail)")
    for key in ("agreement", "cohen_kappa", "false_pass_rate", "false_fail_rate", "judge_flip_rate"):
        print(f"  {key:16} {summary[key]:.2f}")
    print(f"  confusion        {summary['confusion_matrix']}")
    if summary["no_verdict_items"]:
        print(f"  no verdict       {summary['no_verdict_items']} item(s): every judge call failed, or a tie")
    if summary["too_small_to_trust"]:
        print(f"WARNING: fewer than {MIN_TRUSTED_ITEMS} labeled items - calibration too small to trust.")
    rows = disagreements(results)
    print(f"\nDisagreements ({len(rows)}):")
    for r in rows:
        human = r["human_label"] + (f" ({r['human_reason']})" if r.get("human_reason") else "")
        judge = "pass" if majority(r["verdicts"]) else "fail"
        why = r["judge_reasoning"][0] if r["judge_reasoning"] else ""
        print(f"- {r['title']}\n    human: {human}\n    judge: {judge} ({why})")


def main(argv: list[str] | None = None, client=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dataset", type=Path, action="append",
                        help="Reviewed-dataset file; repeatable (default: the real reviews plus the draft labels).")
    parser.add_argument("--judge-model", required=True)
    parser.add_argument("--host", default=None)
    parser.add_argument("--judge-repeats", type=int, default=3)
    parser.add_argument("--judge-temperature", type=float, default=0.0,
                        help="0.0 (default) matches how the harness calls the judge; repeats are then "
                             "near-identical, so judge_flip_rate needs a temperature above 0 to mean anything.")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--gate", action="store_true", help="Exit 1 below --min-kappa or above --max-false-pass.")
    parser.add_argument("--min-kappa", type=float, default=0.6)
    parser.add_argument("--max-false-pass", type=float, default=0.2)
    args = parser.parse_args(argv)

    datasets = args.dataset or DEFAULT_DATASETS
    items = [i for path in datasets for i in build_labeled_items(json.loads(path.read_text()))]
    client = client or OllamaClient(host=args.host, model=args.judge_model)
    results = judge_items(items, client, args.judge_repeats, args.judge_temperature)
    summary = summarize(results)
    _print_report(summary, results, args.judge_model)

    report = {
        "judge_model": args.judge_model,
        "judge_prompt_version": prompt_version(JUDGE_RUBRIC_SINGLE_TESTCASE),
        "judge_repeats": args.judge_repeats,
        "judge_temperature": args.judge_temperature,
        "datasets": [str(p) for p in datasets],
        "summary": summary,
        "items": results,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    if args.gate:
        reasons = gate(summary, args.min_kappa, args.max_false_pass)
        if reasons:
            print("\nGATE FAILED: " + "; ".join(reasons))
            return 1
        print("\nGate passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
