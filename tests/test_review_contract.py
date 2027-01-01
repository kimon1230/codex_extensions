"""Check the review documents and pilot fixtures without invoking a model."""

import re
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
SKILLS = TESTS.parent / "skills"
CASES = TESTS / "review_cases"


@pytest.mark.parametrize(
    ("skill", "roles", "verdicts", "references"),
    [
        ("critical-review", 4, {"needs-revision", "clean"}, set()),
        ("code-review", 5, {"fail", "conditional-pass", "pass"}, {"languages.md"}),
        (
            "security-audit",
            7,
            {"fail", "conditional-pass", "pass"},
            {"web.md", "infrastructure.md"},
        ),
    ],
)
def test_review_interface(
    skill: str, roles: int, verdicts: set[str], references: set[str]
) -> None:
    folder = SKILLS / skill
    doc = (folder / "SKILL.md").read_text(encoding="utf-8")
    assert "contract.md" in doc and "../review-output-contract.md" in doc
    assert verdicts | {"incomplete"} <= set(re.findall(r"`([a-z-]+)`", doc))
    assert re.findall(r"^(\d+)\. ", doc, re.M) == [str(n) for n in range(1, roles + 1)]
    if skill == "security-audit":
        assert "7. Web only." in doc
    assert set(re.findall(r"\]\(([^)]+\.md)\)", doc)) == references
    for reference in references:
        assert (folder / reference).is_file()


def test_review_outcomes_reach_batch_coordinator() -> None:
    contract = (SKILLS / "review-output-contract.md").read_text(encoding="utf-8")
    batch = (SKILLS / "implement-batch/SKILL.md").read_text(encoding="utf-8")
    assert "`coverage complete`" in contract and "`coverage incomplete`" in contract
    assert "`conditional-pass`" in contract and "`conditional-pass`" in batch
    assert "incomplete coverage" in batch


@pytest.mark.parametrize("skill", ["critical-review", "implement-batch"])
def test_plan_workflows_require_checkpoint_helper(skill: str) -> None:
    guidance = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "$save is required" in guidance and "session.py" in guidance
    assert "$save's `paths`" in guidance and "readable plan" in guidance
    assert "unsaved" in guidance
    if skill == "implement-batch":
        handoff = guidance.split("## 4. Hand off")[1]
        assert "Invoke $save from the main session" in handoff
        assert "both histories" in handoff and "unsaved checkpoint in chat" in handoff


def test_every_exercise_has_one_grade() -> None:
    cases = (CASES / "cases.md").read_text(encoding="utf-8")
    grading = (CASES / "grading.md").read_text(encoding="utf-8")
    ids = re.findall(r"^## (\w+)$", cases, re.M)
    grades = re.findall(r"^\| (\w+\d+) \| ([a-z-]+) \| (\w+) \| .+ \|$", grading, re.M)
    assert len(ids) == len(set(ids))
    assert sorted(ids) == sorted(case for case, _, _ in grades)
    for prefix, success in (("P", "clean"), ("C", "pass"), ("S", "pass")):
        group = [(v, c) for case, v, c in grades if case.startswith(prefix)]
        assert (success, "complete") in group
        assert any(coverage == "incomplete" for _, coverage in group)
        assert any(
            v in {"needs-revision", "conditional-pass", "fail"} for v, _ in group
        )
