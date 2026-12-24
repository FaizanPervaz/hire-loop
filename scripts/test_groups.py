"""The test files of the CI matrix. Every tests/test_*.py file is in exactly one group.

Run one group: python scripts/test_groups.py files 3   (prints the file paths)
Check the split: python scripts/test_groups.py check   (fails if a file is missing or listed twice)
"""

import sys
from pathlib import Path

GROUPS = {
    "1": [
        "tests/test_app.py",
        "tests/test_cv.py",
        "tests/test_assist.py",
        "tests/test_pages_next.py",
        "tests/test_required_signs.py",
        "tests/test_persons_turn.py",
        "tests/test_portal.py",
        "tests/test_consent_whole.py",
        "tests/test_score.py",
        "tests/test_tiny.py",
        "tests/test_work_status_option.py",
        "tests/test_posting.py",
        "tests/test_experiments.py",
    ],
    "2": [
        "tests/test_agent.py",
        "tests/test_baseline.py",
        "tests/test_reader_lever.py",
        "tests/test_success.py",
        "tests/test_p0_unnamed_question.py",
        "tests/test_skills.py",
        "tests/test_cache.py",
        "tests/test_consent.py",
        "tests/test_ai_ban.py",
        "tests/test_counter.py",
        "tests/test_cli_overhead.py",
    ],
    "3": [
        "tests/test_app_ends.py",
        "tests/test_portal_workable.py",
        "tests/test_private.py",
        "tests/test_full_profile.py",
        "tests/test_next_rule.py",
        "tests/test_open_form.py",
        "tests/test_ashby.py",
        "tests/test_app_hooks.py",
        "tests/test_place_picker.py",
        "tests/test_ai.py",
        "tests/test_controls.py",
        "tests/test_name_family.py",
        "tests/test_option_wordings.py",
        "tests/test_runlog.py",
    ],
    "4": [
        "tests/test_places.py",
        "tests/test_page_plumbing.py",
        "tests/test_fields.py",
        "tests/test_ashby_salary.py",
        "tests/test_unread_labels.py",
        "tests/test_summary.py",
        "tests/test_barrier.py",
        "tests/test_button_lists.py",
        "tests/test_local_portal_flow.py",
        "tests/test_meanings.py",
        "tests/test_profile.py",
        "tests/test_cli.py",
        "tests/test_seam.py",
    ],
    "5": [
        "tests/test_ready.py",
        "tests/test_real_person.py",
        "tests/test_reader.py",
        "tests/test_teamtailor.py",
        "tests/test_local_form_page.py",
        "tests/test_pages.py",
        "tests/test_families.py",
        "tests/test_person.py",
        "tests/test_report.py",
        "tests/test_page_plumbing.py",
        "tests/test_places.py",
        "tests/test_census.py",
        "tests/test_independent_count.py",
        "tests/test_skeleton.py",
    ],
}

ROOT = Path(__file__).resolve().parents[1]


def check() -> int:
    listed = [f for files in GROUPS.values() for f in files]
    on_disk = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("test_*.py"))
    duplicated = sorted({f for f in listed if listed.count(f) > 1})
    missing = sorted(set(on_disk) - set(listed))
    unknown = sorted(set(listed) - set(on_disk))
    if duplicated or missing or unknown:
        print("duplicated:", duplicated, "missing:", missing, "unknown:", unknown)
        return 1
    print(f"{len(listed)} files in {len(GROUPS)} groups, each file once")
    return 0


def main(argv):
    if argv[:1] == ["check"]:
        return check()
    if argv[:1] == ["files"] and len(argv) == 2 and argv[1] in GROUPS:
        print(" ".join(GROUPS[argv[1]]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
