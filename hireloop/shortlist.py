"""Suggest up to eight meanings for one question, with no AI call and no installed model.

    shortlist(key, examples) -> ["prior_employment", "prior_interview", ...]

The suggestion comes from the most alike labelled wordings (words and letter groups, rare ones
count more). It only narrows what the AI is asked; it never answers. The list may hold
work-status and consent meanings: they are there so that the AI can name such a question, and the caller
then refuses it. "None of these" must always be offered beside the list.
"""

import json
import math
from collections import Counter
from functools import cached_property
from pathlib import Path

from hireloop.meanings import KINDS

SIZE = 8
NOT_OFFERED = {"custom", "unknown"}


def features(text: str) -> Counter:
    """Words, word pairs and letter groups of three to five."""
    words = text.split()
    out = Counter(f"w {w}" for w in words) + Counter(f"p {a} {b}" for a, b in zip(words, words[1:]))
    for word in words:
        padded = f" {word} "
        for n in (3, 4, 5):
            out.update(f"c {padded[i:i + n]}" for i in range(len(padded) - n + 1))
    return out


class Examples:
    """Labelled wordings: {wording: meaning}. The order of the file does not matter.

    Every meaning's own name is an example too, so each one can be suggested.
    """

    def __init__(self, labels: dict[str, str]):
        named = {meaning.replace("_", " "): meaning for meaning in KINDS}
        self.items = [(key, meaning) for key, meaning in sorted((named | labels).items())
                      if meaning in KINDS and meaning not in NOT_OFFERED]

    @classmethod
    def load(cls, path) -> "Examples":
        """Read a wordings file."""
        return cls(json.loads(Path(path).read_text(encoding="utf-8"))["wordings"])

    @cached_property
    def _index(self):
        counts = [features(key) for key, _ in self.items]
        seen = Counter(name for c in counts for name in c)
        weight = {name: math.log((1 + len(counts)) / (1 + n)) + 1 for name, n in seen.items()}
        return weight, [_scaled(c, weight) for c in counts]

    def scores(self, key: str) -> dict[str, float]:
        """The best likeness of each meaning, only where something is alike."""
        weight, vectors = self._index
        asked, best = _scaled(features(key), weight), {}
        for (_, meaning), vector in zip(self.items, vectors):
            small, large = sorted((asked, vector), key=len)
            alike = sum(value * large[name] for name, value in small.items() if name in large)
            if alike > best.get(meaning, 0):
                best[meaning] = alike
        return best


def _scaled(counts: Counter, weight: dict) -> dict[str, float]:
    raw = {name: (1 + math.log(n)) * weight[name] for name, n in counts.items() if name in weight}
    size = math.sqrt(sum(v * v for v in raw.values()))
    return {name: v / size for name, v in raw.items()} if size else {}


def shortlist(key: str, examples: Examples, size: int = SIZE) -> list[str]:
    """Up to ``size`` meanings, most likely first; empty when nothing is alike. Same input, same list."""
    ranked = sorted(examples.scores(key).items(), key=lambda item: (-round(item[1], 9), item[0]))
    return [meaning for meaning, _ in ranked[:size]]
