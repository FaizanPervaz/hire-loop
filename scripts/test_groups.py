"""The CI test groups, computed from the files in tests/. Nothing to keep up by hand.

Each tests/test_*.py file goes to the group with the smallest known load, in name order, so the
result is the same on every machine. A file not in KNOWN counts as DEFAULT, so a new file needs no edit.

  python scripts/test_groups.py files 3   prints the files of group 3 (CI runs this)
  python scripts/test_groups.py check    fails unless the groups are exactly the files on disk, each once
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUP_COUNT = 8
DEFAULT = 20
# Tests collected per file when this was written; only used to spread the files evenly.
KNOWN = {
    "test_agent.py": 45,
    "test_ai.py": 82,
    "test_ai_ban.py": 16,
    "test_app_hooks.py": 7,
    "test_ashby.py": 11,
    "test_assist.py": 46,
    "test_barrier.py": 11,
    "test_baseline.py": 15,
    "test_button_lists.py": 7,
    "test_cache.py": 49,
    "test_cli.py": 13,
    "test_cli_overhead.py": 1,
    "test_consent.py": 28,
    "test_consent_whole.py": 62,
    "test_controls.py": 51,
    "test_counter.py": 6,
    "test_experiments.py": 8,
    "test_families.py": 150,
    "test_local_form_page.py": 11,
    "test_local_portal_flow.py": 2,
    "test_meanings.py": 135,
    "test_name_family.py": 29,
    "test_next_rule.py": 39,
    "test_open_form.py": 15,
    "test_option_wordings.py": 17,
    "test_p0_unnamed_question.py": 4,
    "test_pages.py": 6,
    "test_pages_next.py": 16,
    "test_person.py": 43,
    "test_persons_turn.py": 10,
    "test_place_picker.py": 3,
    "test_portal.py": 5,
    "test_posting.py": 23,
    "test_profile.py": 46,
    "test_reader.py": 13,
    "test_reader_lever.py": 12,
    "test_ready.py": 19,
    "test_report.py": 13,
    "test_required_signs.py": 13,
    "test_runlog.py": 12,
    "test_score.py": 52,
    "test_seam.py": 11,
    "test_skeleton.py": 11,
    "test_skills.py": 79,
    "test_success.py": 10,
    "test_summary.py": 14,
    "test_test_groups.py": 3,
    "test_unread_labels.py": 27,
    "test_work_status_option.py": 31,
}


def _files():
    return sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").glob("test_*.py"))


def groups():
    """{"1": [files], ...}: files in name order, each to the least-loaded group (lowest number on a tie)."""
    bins = {str(i + 1): [] for i in range(GROUP_COUNT)}
    load = {g: 0 for g in bins}
    for path in _files():
        weight = KNOWN.get(path.split("/")[-1], DEFAULT)
        target = min(bins, key=lambda g: (load[g], int(g)))
        bins[target].append(path)
        load[target] += weight
    return bins


def check() -> int:
    bins = groups()
    listed = [f for files in bins.values() for f in files]
    if sorted(listed) != _files() or any(not files for files in bins.values()):
        print("groups do not match the files on disk", file=sys.stderr)
        return 1
    print(f"{len(listed)} files in {len(bins)} groups, each file once")
    return 0


def main(argv):
    if argv[:1] == ["check"]:
        return check()
    if argv[:1] == ["files"] and len(argv) == 2 and argv[1] in groups():
        print(" ".join(groups()[argv[1]]))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
