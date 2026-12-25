"""The person at the terminal: open questions, private saved answers, the closing list.

Saved answers live in ``<profile name>.answers.json`` beside the profile, never in
the profile. Only a wording that says nothing sensitive and points at no other
question, role, place or pay may be saved (systemdesign §12). When in doubt, it
is not saved.
"""

import json
import os
import re
import sys
import time
from pathlib import Path

from hireloop import profile as profiles
from hireloop.meanings import KINDS
from hireloop.text import decode, may_be_saved, wording_may_be_saved
from hireloop.types import IN_BROWSER, Field, Meaning, Option, Question

# One of these words and the answer is asked every time.
def _clean(text: str) -> str:
    """Page text for the terminal: no control characters, so it cannot steer the screen."""
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", decode(text)).split())


def _wording_may_be_saved(field: Field) -> bool:
    return wording_may_be_saved(field.label, field.help)


# The agent's reasons, said plainly. First match wins.
_PLAIN_WHY = (
    ("own text too short", "What you wrote about this in your details is only a word or so, so I did not put it in. "
                           "Write a sentence there, or answer here"),
    ("ai did not answer", "The AI did not answer, so I did not read this question. Run it again later"),
    ("ai not set up, unread", "The AI is not set up or is signed out, so I did not read this question. "
                              "Sign in, then run it again"),
    ("work-out not set up", "The AI is not set up or is signed out, so I could not work this one out. "
                            "Sign in, then run it again"),
    ("work-out lost", "The AI did not answer, so I could not work this one out. Run it again later"),
    ("work-out without CV", "I could not read your CV, so I could not work this one out. "
                            "Add your CV again, then run it again"),
    ("work-out not sent", "I did not work this one out, so please answer it yourself"),
    ("question not read", "I did not read this question, so please answer it yourself"),
    ("sensitive question", "This may be a legal or personal question, so I leave it to you"),
    ("not answered", "I could not answer this from your CV and your details"),
    ("work-status", "This is about your right to work, so please answer it yourself"),
    ("required legal", "This is a legal question, so only you can answer"),
    ("required consent", "This asks for your agreement, so only you can give it"),
    ("required demographic", "This is a personal question, so only you can answer"),
    ("no matching option", "None of the choices matches your profile"),
    ("no answer", "I could not find this in your profile"),
    ("could not fill", "I could not fill this in myself"),
    ("follow-up", "The form asks for this only after certain answers, and I am not sure it applies"),
)


_SEARCHABLE = ("typeahead", "combobox", "multiselect")
_SHOWN = 10


def plain_why(why: str) -> str:
    return next((plain for word, plain in _PLAIN_WHY if word in why), why)


def at_terminal(stream) -> bool:
    """Whether someone can type: on Windows NUL says it is a terminal and is not a console."""
    if not stream.isatty():
        return False
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt

    mode = ctypes.c_ulong()
    handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))


class Person:
    """Asks on the terminal. ``ask_line`` and ``say`` are ``input`` and ``print``."""

    def __init__(self, profile_path, ask_line=input, say=print):
        profile_path = Path(profile_path)
        self.profile_id = json.loads(profile_path.read_text(encoding="utf-8"))["id"]
        self.path = profile_path.with_name(f"{profile_path.stem}.answers.json")
        self.ask_line, self.say = ask_line, say
        self.answers = self._load()
        self.job = ""  # "title at company, place", shown once above the first question
        self.matches = None  # the agent sets it: (question, typed) -> the options a search box offers

    def _load(self) -> dict:
        """The saved answers; a damaged file or another profile's is refused and left as it is."""
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            answers = data["answers"]
            good = data["schema"] == 1 and all(isinstance(v, str) for v in answers.values())
        except (ValueError, KeyError, TypeError, AttributeError):
            good = False
        if not good:
            raise ValueError(f"the saved answers file is damaged, move it away: {self.path}")
        if data.get("profile_id") != self.profile_id:
            raise ValueError(f"the saved answers file belongs to another profile: {self.path}")
        return answers

    def may_save(self, field: Field, meaning: Meaning | None) -> bool:
        return meaning is not None and may_be_saved(field.label, field.help, meaning.meaning,
                                                    KINDS.get(meaning.meaning))

    def saved(self, field: Field, company: str) -> str | None:
        """The saved answer for this wording at this company, if it is still offered."""
        value = profiles.kept_under(self.answers, field.key, company)
        if value is None or not _wording_may_be_saved(field):
            return None
        if field.options and value not in [o.label for o in field.options]:
            return None
        return value

    def save(self, field: Field, company: str, text: str) -> None:
        if not text or not _wording_may_be_saved(field):
            return
        self.answers[f"{field.key}|{company}"] = text
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps({"schema": 1, "profile_id": self.profile_id, "answers": self.answers},
                                        indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.path)

    def _line(self, prompt: str) -> str:
        try:
            return self.ask_line(prompt).strip()
        except EOFError:
            time.sleep(0.1)  # on Windows Ctrl+C ends input() first; the interrupt arrives here
            return ""  # nobody is typing: the question stays open

    def about(self, job: str) -> None:
        self.job = job

    def _header(self) -> None:
        if self.job:
            self.say(f"\nThe job: {_clean(self.job)}")
            self.job = ""

    def confirm_saved(self, reused: list[tuple[str, str]]) -> set[int]:
        """Show the answers saved last time; returns the positions the person wants to change."""
        self._header()
        self.say("\nI will use these answers again:")
        for number, (label, value) in enumerate(reused, 1):
            self.say(f"  {number}. {_clean(label)}: {_clean(value)} (saved from last time)")
        while True:
            typed = self._line("Numbers to change, or Enter to keep all: ")
            picked = typed.replace(",", " ").split()
            if all(n.isdecimal() and 1 <= int(n) <= len(reused) for n in picked):
                return {int(n) - 1 for n in picked}
            self.say("  That is not one of the numbers.")

    def ask(self, questions: list[Question]) -> list:
        """One reply per question: an Option, a text, IN_BROWSER, or None for left open."""
        self._header()
        replies = []
        for number, question in enumerate(questions, 1):
            replies.append(self._one(number, len(questions), question))
        return replies

    def _one(self, number: int, total: int, question: Question):
        field = question.field
        self.say(f"\n[{number}/{total}] {_clean(field.label)}")
        if field.help:
            self.say(f"  {_clean(field.help)}")
        self.say(f"  Why you are asked: {_clean(plain_why(question.why))}")
        for fact in question.facts:
            self.say(f"  {_clean(fact)}" if fact.startswith("Above,") else f"  Your profile: {_clean(fact)}")
        if self.matches and field.control in _SEARCHABLE and not (field.options and field.options_complete):
            return self._search(question)
        numbered = field.options if field.options_complete else ()
        for n, option in enumerate(numbered, 1):
            self.say(f"  {n}. {_clean(option.label)}")
        if field.control == "file":
            how = "b = attach it in the browser"
        elif numbered:
            how = "a number; b = I do it in the browser"
        elif field.options:
            how = "the exact text of one option; b = I do it in the browser"
        elif field.control == "checkbox":
            how = "y = tick it; b = I do it in the browser"
        else:
            how = "your answer; b = I do it in the browser"
        while True:
            typed = self._line(f"  {how}; Enter = leave open: ")
            if not typed:
                return None
            if typed.lower() == "b":
                return IN_BROWSER
            if numbered:
                if typed.isdecimal() and 1 <= int(typed) <= len(numbered):
                    return numbered[int(typed) - 1]
            elif field.options:
                found = [o for o in field.options if o.label == typed]
                if len(found) == 1:
                    return found[0]
            elif field.control == "checkbox":
                if typed.lower() in ("y", "yes"):
                    return "yes"
            elif field.control != "file":
                return typed
            self.say("  That is not one of the choices.")

    def _search(self, question: Question):
        """A search box: the person types part of a name and picks one of the matches."""
        found: list[str] = []
        while True:
            how = "a number, or other words to search again" if found else "type part of the name"
            typed = self._line(f"  {how}; b = I do it in the browser; Enter = leave open: ")
            if not typed:
                return None
            if typed.lower() == "b":
                return IN_BROWSER
            if found and typed.isdecimal() and 1 <= int(typed) <= len(found):
                return Option(found[int(typed) - 1])
            found = self.matches(question, typed)[:_SHOWN]
            for number, label in enumerate(found, 1):
                self.say(f"  {number}. {_clean(label)}")
            if not found:
                self.say("  Nothing matches.")

    def wait_in_browser(self, questions: list[Question]) -> None:
        self.say("\nDo these in the browser window:")
        for question in questions:
            self.say(f"  - {_clean(question.field.label)}")
        self._line("Press Enter when you are done: ")

    def review(self, lines: list[str]) -> None:
        self.say("")
        for line in lines:
            self.say(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", line))  # indentation stays
        self._line("\nCheck the form in the browser. Press Enter to close: ")
