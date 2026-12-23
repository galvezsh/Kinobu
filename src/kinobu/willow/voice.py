"""What Willow says aloud: the text of its answer, which gives its sentences as they are whole, and the voice that says them, each one in
its own language."""

import re
import time
from collections.abc import Callable, Iterator

from kinobu.willow import settings
from kinobu.willow.languages import spoken
from kinobu.willow.settings import ENGINES, t
from kinobu.willow.speak import Speaker, unspoken

LONG = 160                                     # letters that are made to sound at once: nothing else can be said until they are
SENTENCE = re.compile(r"(.+?(?:[.!?…:;]|(?=\n)))(\s+|$)", re.S)       # or a line: those of a list have no full stop


def parts(sentence: str) -> Iterator[str]:
    """A long sentence, by one of its commas or by a space: it begins to sound before, and what comes after one that was stopped does not
    wait for all of it."""
    while len(sentence) > LONG:
        comma = max(sentence.rfind(sign, LONG // 2, LONG) for sign in ",;:")
        cut = (comma if comma > 0 else sentence.rfind(" ", 1, LONG)) + 1 or LONG
        yield sentence[:cut].rstrip()
        sentence = sentence[cut:].lstrip()
    if sentence:
        yield sentence


class Answer:
    """What is answered to one order, as it comes, and how much of it has been said."""

    def __init__(self, text: str = ""):
        """Nothing of it said yet."""
        self.text, self.said = text, 0

    def __str__(self) -> str:
        """As it is seen."""
        return self.text.strip()

    def add(self, text: str) -> bool:
        """More of it. False with spaces before its first word, which are not one yet."""
        if not self.text and not text.strip():
            return False
        self.text += text
        return True

    def ready(self, final: bool) -> Iterator[str]:
        """The sentences that are whole and were not said; at the end, what is left too."""
        while m := SENTENCE.match(self.text, self.said):
            if not final and not m.group(2):   # the last one may still grow
                return
            self.said = m.end()
            yield m.group(1)
        if final:
            rest, self.said = self.text[self.said:], len(self.text)
            yield rest

    def skip(self) -> None:
        """What was not said yet will not be."""
        self.said = len(self.text)


class Voice:
    """Who says it. It knows whether it can be heard, but not whether there is somebody there: that is the talk's."""

    def __init__(self, folder: str, config: dict, quiet: Callable[[], object]):
        """`config`: the talk's own, as it is at each moment. `quiet`: each time that nothing is left to say."""
        self.config = config
        self.speaker = Speaker(folder, self.on_play, quiet)
        self.tongue = settings.LANG            # the language of the last sentence of the answer
        self.muted = False                     # the system's speakers
        self.sounds, self.since = [], 0.0      # how loud the sentence that sounds is, and when it began
        self.told = False                      # that it does not start
        self.warm()

    def warm(self) -> None:
        """The voice that is chosen gets ready."""
        self.speaker.warm(self.config["engine"], self.config["voice"])

    def busy(self) -> bool:
        """Whether something is left to say."""
        return self.speaker.busy()

    def follow(self, sentence: str, lang: str = "") -> str:
        """The language of one more sentence of the answer: `lang`, or its own, or that of the one before."""
        self.tongue = lang or spoken(unspoken(sentence), self.tongue)
        return self.tongue

    def say(self, text: str, lang: str = "") -> None:
        """Aloud, sentence by sentence, if there is a voice to say it and it can be heard. `lang`: the desktop's, unless it is told."""
        if self.muted or not self.config["aloud"] or self.config["engine"] not in ENGINES:
            return
        lang = lang or settings.LANG
        if not (voice := settings.voice_in(self.config, lang)):       # nobody speaks it: it is only written
            return
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            for part in parts(unspoken(sentence)):
                self.speaker.say(part, *voice, lang)

    def sample(self) -> None:
        """How the voice that is chosen sounds."""
        self.stop()
        self.speaker.say(t("sample"), self.config["engine"], self.config["voice"])

    def on_play(self, sounds: list[float]) -> None:
        """A sentence begins to sound."""
        self.sounds, self.since = sounds, time.monotonic()

    def level(self) -> float:
        """How loud it is now, 0 to 1."""
        at = int((time.monotonic() - self.since) / 0.02)
        return self.sounds[at] if at < len(self.sounds) else 0.0

    def missing(self) -> bool:
        """True when it does not start, only once: it has to be told."""
        if self.told or not self.speaker.failed:
            return False
        self.told = True
        return True

    def trim(self) -> None:
        """Only the sentence that sounds is left."""
        self.speaker.trim()

    def stop(self) -> None:
        """What was left to say is not said."""
        self.speaker.stop()
        self.sounds = []

    def close(self) -> None:
        """Nothing is left of it."""
        self.speaker.close()
