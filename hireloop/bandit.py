"""A multi-armed bandit for training runs: which way to find or fill a control.

It explores, so only training on the local form copy uses it. Real runs take the
method scoring.py promoted.
"""

import random

TOKEN_COST = 0.0001  # reward lost per token
SECOND_COST = 0.01  # reward lost per second
WINDOW = 20  # recent attempts per arm, so that a site change is noticed


def reward(ok: bool, tokens: int, seconds: float) -> float:
    """1 for a correct readback, minus a small cost for tokens and time."""
    return float(ok) - TOKEN_COST * tokens - SECOND_COST * seconds


class _Learner:
    def __init__(self, arms):
        if not arms:
            raise ValueError("a bandit needs at least one arm")
        self.arms = tuple(arms)
        self.seen = {arm: [] for arm in self.arms}

    def record(self, arm: str, ok: bool, tokens: int, seconds: float) -> None:
        self.seen[arm] = (self.seen[arm] + [(ok, tokens, seconds)])[-WINDOW:]


class AlwaysFirst(_Learner):
    """Comparison: never tries anything but the first arm."""

    def choose(self) -> str:
        return self.arms[0]


class RoundRobin(_Learner):
    """Comparison: every arm in turn, learning nothing."""

    def __init__(self, arms):
        super().__init__(arms)
        self._turn = 0

    def choose(self) -> str:
        self._turn += 1
        return self.arms[(self._turn - 1) % len(self.arms)]


class Thompson(_Learner):
    """Thompson sampling: draw each arm's success rate from what was seen, minus its mean cost."""

    def __init__(self, arms, seed: int):
        super().__init__(arms)
        self._random = random.Random(seed)

    def _draw(self, arm: str) -> float:
        attempts = self.seen[arm]
        successes = sum(a[0] for a in attempts)
        cost = sum(TOKEN_COST * a[1] + SECOND_COST * a[2] for a in attempts) / len(attempts) if attempts else 0.0
        return self._random.betavariate(successes + 1, len(attempts) - successes + 1) - cost

    def choose(self) -> str:
        return max(self.arms, key=self._draw)


def train(learner, attempt, attempts: int) -> list[dict]:
    """Run ``attempt(arm, number) -> (ok, tokens, seconds)`` the given number of times."""
    history = []
    for number in range(attempts):
        arm = learner.choose()
        ok, tokens, seconds = attempt(arm, number)
        learner.record(arm, ok, tokens, seconds)
        history.append({"arm": arm, "ok": ok, "tokens": tokens, "seconds": seconds,
                        "reward": reward(ok, tokens, seconds)})
    return history
