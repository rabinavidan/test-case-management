"""dependabot.yml groups minor/patch bumps and keeps majors as single PRs.

Without groups a weekly run opened ~20 one-package PRs; this keeps the
backlog reviewable and stops someone from quietly dropping the grouping.
"""
import pathlib

import yaml

CONFIG = yaml.safe_load(
    (pathlib.Path(__file__).resolve().parents[2] / ".github" / "dependabot.yml").read_text()
)
UPDATES = CONFIG["updates"]


def test_every_ecosystem_groups_minor_and_patch_only():
    for update in UPDATES:
        groups = update.get("groups")
        assert groups, f"{update['package-ecosystem']}: no groups"
        for name, group in groups.items():
            assert sorted(group["update-types"]) == ["minor", "patch"], (
                f"{name}: majors must stay ungrouped so each is reviewed alone"
            )


def test_every_python_image_is_covered_by_the_single_pip_entry():
    pip = [u for u in UPDATES if u["package-ecosystem"] == "pip"]
    assert len(pip) == 1
    root = pathlib.Path(__file__).resolve().parents[2]
    with_requirements = {
        "/" + str(p.parent.relative_to(root)) for p in root.glob("services/*/requirements.txt")
    } | {"/"}
    assert set(pip[0]["directories"]) == with_requirements
