"""Repair one broken step: a field that cannot be found, or whose value did not read back.

In order: the same wording found again on the page (by a saved locator first), another field
that the cache or a rule reads with the same meaning, then one AI call about the fields that
are new on the page. A candidate is never taken for its id alone: the same element may now ask
another question. A repair is saved only after a correct readback; a failed one saves nothing.
"""

from hireloop import cache, meanings
from hireloop.types import Field, Job, Meaning


def repair(run, job: Job, field: Field, meaning: Meaning, known_keys: set[str]) -> bool:
    """Fill `field`'s question again on the page as it is now. `run` is the agent's Run.

    `meaning` is what the broken field asked, and `known_keys` are the wordings read before.
    True means the value was filled and read back.
    """
    run.check_wall()  # a CAPTCHA or account wall is not something to repair
    try:
        found = _find(run, job, field, meaning, known_keys)
        ok = bool(found) and _fill(run, job, meaning, *found)
    except Exception as failure:  # a repair that fails leaves the step failed, nothing more
        run.log.write("error", message=f"repair: {type(failure).__name__}: {str(failure)[:300]}")
        ok = False
    if not ok:
        run.step("repair", field.key, "none", ok=False)
    return ok


def _find(run, job: Job, field: Field, meaning: Meaning, known_keys: set[str]):
    """(field on the page now, how it was found, saved options), or None."""
    fresh = run.read(job)
    same = [f for f in fresh if (f.key, f.occurrence) == (field.key, field.occurrence)]
    if same:
        saved = run.snap.locators(job, field)
        how = "locator" if any(at in saved for at in same[0].locators) else "wording"
        return same[0], how, {}

    new = [f for f in fresh if f.key not in known_keys]
    matched = []
    for candidate in new:
        candidate = run.list_options(job, candidate)
        known, _, _, saved = run.lookup(job, candidate)
        if known == meaning:
            matched.append((candidate, "meaning", saved))
    if matched:
        return matched[0] if len(matched) == 1 else None

    # A status reading only the AI gave is never used, and `unknown` matches anything: no call for either.
    if run.no_ai or not new or meaning.meaning in cache.AI_UNTRUSTED or meaning.meaning == "unknown":
        return None
    new = [run.list_options(job, f) for f in new]
    read = [(f, "ai", options) for f, (got, options) in zip(new, run.ask_ai(new)) if got == meaning]
    return read[0] if len(read) == 1 else None


def _fill(run, job: Job, meaning: Meaning, field: Field, how: str, saved: dict) -> bool:
    field = run.list_options(job, field)
    answer, _ = run.answer(job, field, meaning)
    if not answer:
        return False
    agrees = answer.canonical == "yes" and (field.control == "checkbox"
                                            or meanings.KINDS.get(meaning.meaning) == "consent")
    if agrees and how == "ai" and not meanings.ai_may_agree(field, meaning):
        return False
    if field.control == "checkbox" and answer.canonical != "yes":
        return False
    if field.control == "typeahead" and meaning.meaning in meanings.WORK_STATUS:
        return False
    option = run.choose(job, field, meaning, answer, saved) if run.needs_options(field) else None
    if run.needs_options(field) and option is None:
        return False
    ok, method, expected, actual = run.fill(field, answer, option)
    run.step("repair", field.key, how, ok=ok, detail={"expected": expected, "actual": actual})
    if not ok:
        return False
    run.readbacks.append(True)
    run.snap.learn_locators(job, field, field.locators)
    run.snap.learn_method(job, f"fill:{field.key}", method, "repaired")
    if how == "ai":
        try:
            run.snap.learn_question(field, meaning, saved, "ai")
        except cache.CacheError as refused:
            run.log.write("error", message=f"not saved: {field.key}: {refused}"[:300])
    return True
