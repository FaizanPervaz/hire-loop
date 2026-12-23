"""Deliberate failure to prove the container job goes red; reverted in the next commit."""


def test_deliberate_container_failure():
    assert False, "deliberate: container job must go red"
