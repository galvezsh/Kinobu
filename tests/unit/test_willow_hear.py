"""What Willow hears: the microphone cut into sentences and pieces, what Handy writes of them, and what it says when it cannot."""

import io
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from threading import Thread
from unittest import mock

from kinobu.tools import launch
from kinobu.willow import ears, hear, sound
from tests.unit.test_willow_talk import Base

REAL = hear.transcribe
VOICE, SILENCE = b"\x00\x20" * 480, b"\x00\x00" * 480
END = [SILENCE] * 105                          # what ends a sentence, 2.9 s, and some more


def frames(path):
    """How many frames of 30 ms a recording has."""
    with wave.open(str(path)) as w:
        return w.getnframes() // 480


class TestListener(unittest.TestCase):
    """The real ear, with a microphone of bytes."""

    def hear(self, sounds, at=None):
        """(what comes of these frames: the length of each piece, and True or False at the end of a sentence; whether
        somebody was speaking when they ended; the ear; the files left). `at`: frame → what is done just before it."""
        came = []
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(hear.subprocess, "Popen") as popen, \
                mock.patch.object(hear.GLib, "idle_add", lambda func, *args: late.append((func, args))), \
                mock.patch.object(hear, "Writing", lambda path: self.ahead.append(frames(path))):
            self.ahead = []
            late, sound, at = [], io.BytesIO(b"".join(sounds)), at or {}
            ear = hear.Listener(lambda path: came.append(frames(path)), came.append, folder)
            count = iter(range(len(sounds) + 1))

            def read(size):
                """One more frame."""
                at.get(next(count), lambda _ear: None)(ear)
                return sound.read(size)
            popen.return_value.stdout.read = read
            ear.listen(True)
            with mock.patch.object(ear, "is_alive", return_value=True):
                ear.run()
            talking = ear.talking
            for func, args in late:
                func(*args)
            left = len(list(Path(folder).iterdir()))
        return came, talking, ear, left

    def test_a_sentence(self):
        """True from the first words until the window has them; nothing after a noise."""
        came, talking, ear, _left = self.hear([SILENCE] * 10 + [VOICE] * 20 + END)
        self.assertEqual((came, talking, ear.talking, ear.mode), ([7 + 20 + 17, True], True, False, "off"))
        came, talking, ear, _left = self.hear([SILENCE] * 10 + [VOICE] * 3 + [SILENCE] * 40)
        self.assertEqual((came, talking, ear.mode, self.ahead), ([], False, "on", []))

    def test_ahead(self):
        """From 0.24 s of silence it begins to be written, as long as the piece will be; not a pause: nothing of it is left."""
        came, _talking, _ear, left = self.hear([SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 10 + [VOICE] * 20 + END)
        self.assertEqual((came, self.ahead, left), ([7 + 50 + 17, True], [7 + 20 + 17, 7 + 50 + 17], 1))
        came, _talking, _ear, left = self.hear([SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 10, {38: lambda ear: ear.drop()})
        self.assertEqual((came, len(self.ahead), left), ([], 1, 0))
        came, _talking, _ear, left = self.hear([SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 10)      # the microphone went away
        self.assertEqual((came, len(self.ahead), left), ([], 1, 0))
        came, _talking, _ear, _left = self.hear([SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 12, {40: lambda ear: ear.send()})
        self.assertEqual((came, self.ahead), ([7 + 20 + 17, True], [7 + 20 + 17]))

    def test_nowhere_to_write(self):
        """Its folder has gone with Willow, or there is no room: it ends, lets the microphone go and says why. Nothing is left half written."""
        with mock.patch.object(hear, "record", side_effect=FileNotFoundError), mock.patch.object(hear.process, "bury") as bury:
            came, _talking, ear, left = self.hear([SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 40)
        self.assertEqual((came, left, ear.unwritten), ([], 0, True))
        bury.assert_called_once_with(ear.proc)
        with mock.patch.object(hear.wave.Wave_write, "writeframes", side_effect=OSError(28, "No space left on device")):
            came, _talking, ear, left = self.hear([SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 40)
        self.assertEqual((came, left, ear.unwritten), ([], 0, True))

    def test_pieces(self):
        """One at each pause of 0.5 s, with 0.2 s before its voice, as the first; a shorter one cuts nothing, and a noise after the last
        is not waited for."""
        start, end = [SILENCE] * 10, END
        came, *_ = self.hear(start + [VOICE] * 20 + [SILENCE] * 25 + [VOICE] * 10 + end)
        self.assertEqual(came, [44, 7 + 10 + 17, True])
        came, *_ = self.hear(start + [VOICE] * 20 + [SILENCE] * 15 + [VOICE] * 10 + end)
        self.assertEqual(came, [7 + 20 + 15 + 10 + 17, True])
        came, *_ = self.hear(start + [VOICE] * 20 + [SILENCE] * 25 + [VOICE] * 2 + end)
        self.assertEqual(came, [44, True])
        came, *_ = self.hear(start + [VOICE] * 20 + [SILENCE] * 25 + [VOICE] * 4 + end)   # it may be a "no"
        self.assertEqual(came, [44, 7 + 4 + 17, True])

    def test_time_to_go_on(self):
        """After each pause there are 2.9 s to go on, or to erase it; a key of the keyboard now and then does not make them longer. A
        noise has only the short silence."""
        start = [SILENCE] * 10 + [VOICE] * 20
        came, *_ = self.hear(start + [SILENCE] * 90 + [VOICE] * 10 + END)
        self.assertEqual(came, [44, 7 + 10 + 17, True])
        came, talking, ear, _left = self.hear(start + [SILENCE] * 96)
        self.assertEqual((came, talking, ear.mode), ([44], True, "on"))
        came, *_ = self.hear(start + [SILENCE] * 97)
        self.assertEqual(came, [44, True])
        came, *_ = self.hear(start + [SILENCE] * 25 + ([VOICE] * 2 + [SILENCE] * 7) * 8)
        self.assertEqual(came, [44, True])
        came, _talking, _ear, left = self.hear(start + [SILENCE] * 80 + [SILENCE] * 30, {90: hear.Listener.drop})
        self.assertEqual((came, left), ([], 0))
        _came, talking, *_ = self.hear([SILENCE] * 10 + [VOICE] * 3 + [SILENCE] * 30)
        self.assertFalse(talking)

    def test_two_minutes(self):
        """Who never stops is answered at 2 minutes."""
        came, *_ = self.hear([SILENCE] * 10 + ([VOICE] * 8 + [SILENCE] * 4) * 342)
        self.assertEqual(came, [4000, True])

    def test_a_fan(self):
        """A noise that does not end, begun in a quiet room or there before Willow, is somebody speaking for some seconds and not for ever; what is
        said over it has its beginning and its end. A voice, with its stops, is never taken for the room."""
        voice = ([3000.0] * 12 + [500.0] * 5) * 12
        for before, fan in ((60, 400), (60, 2000), (700, 700)):
            hum = [fan * (0.95 + 0.02 * (at * 7 % 6)) for at in range(1200)]
            cutter, came = hear.Cutter(), []
            said = [max(one, two * fan / 400) for one, two in zip(hum, voice, strict=False)]
            for at, rms in enumerate([before] * 100 + hum + said + hum):
                came += [(what, at) for what, _pcm in cutter.hear(b"", rms) if what in ("begins", "ends")]
            (one, begun), (two, over), (three, again), (four, end) = came
            self.assertEqual((one, two, three, four), ("begins", "ends") * 2, (before, fan))
            self.assertLess(over - begun, 200, (before, fan))                  # 6 s
            self.assertTrue(1300 <= again < 1306 and 0 <= end - (1300 + len(said) - 6) - cutter.OVER < 6, (came, before, fan))
        cutter = hear.Cutter()
        for rms in [60.0] * 100 + voice * 5:
            list(cutter.hear(b"", rms))
        self.assertLess(cutter.floor, 100)

    def test_sent(self):
        """With the key it goes at once, with what is left of it; with nothing said, that is told."""
        start = [SILENCE] * 10 + [VOICE] * 20
        came, _talking, ear, _left = self.hear(start + [VOICE] * 40, {40: hear.Listener.send})
        self.assertEqual((came, ear.mode), ([38, True], "off"))
        came, *_ = self.hear(start + [SILENCE] * 25, {50: hear.Listener.send})
        self.assertEqual(came, [44, True])
        came, *_ = self.hear([SILENCE] * 30, {15: hear.Listener.send})
        self.assertEqual(came, [False])

    def test_dropped(self):
        """What was said up to there goes nowhere, its pieces neither, and it goes on listening."""
        sounds = [SILENCE] * 10 + [VOICE] * 20 + END + [VOICE] * 20 + END
        for when, first in ((25, 44), (50, 44), (130, 41)):              # halfway through it; with a piece on its way; all of it on its way
            came, _talking, _ear, left = self.hear(sounds, {when: hear.Listener.drop})
            self.assertEqual((came, left), ([first, True], 1))
        with mock.patch.object(hear.GLib, "idle_add", lambda func, *args: func(*args)):
            ear = hear.Listener(self.fail, self.fail, "/nowhere")
            ear.listen(True)
            batch = ear.batch
            ear.drop()                         # at the very moment that it ended
            ear.post(True, batch)
        self.assertEqual(ear.mode, "on")

    def test_deaf(self):
        """Closed, what was half said is thrown away; what was being sent is not."""
        sounds = [SILENCE] * 10 + [VOICE] * 20 + [SILENCE] * 40
        came, talking, _ear, _left = self.hear(sounds, {20: lambda ear: ear.listen(False)})
        self.assertEqual((came, talking), ([], False))
        came, *_ = self.hear(sounds, {25: lambda ear: (ear.send(), ear.listen(False))})
        self.assertEqual(came, [23, True])

    def test_regretted(self):
        """Its silence had come, or it was sent, and it is let go before the window sees it: nothing of it comes, now or in the talk of after."""
        sounds = [SILENCE] * 10 + [VOICE] * 20 + END
        for at in ({130: lambda ear: ear.listen(False)}, {130: hear.Listener.stop}, {25: lambda ear: (ear.send(), ear.stop())}):
            came, talking, _ear, left = self.hear(sounds, at)
            self.assertEqual((came, talking, left), ([], False, 0))

    def test_no_microphone(self):
        """What is sent is answered, even so; and it is known that it went away by itself, not if it was let go."""
        came = []
        with mock.patch.object(hear.GLib, "idle_add", lambda func, *args: func(*args)), \
                mock.patch.object(hear.subprocess, "Popen", side_effect=OSError):
            ear = hear.Listener(self.fail, came.append, "/nowhere")
            self.assertFalse(ear.lost)         # it has not begun
            ear.start()
            ear.join(5)
            self.assertTrue(ear.lost)
            ear.listen(True)
            ear.send()
            ear.stop()
        self.assertEqual((came, ear.lost), ([False], False))

    def test_after(self):
        """For a card: what was already being said when it opened is not heard, until 0.9 s of silence; the last of
        Willow's own voice does not count as that, and what begins then is heard whole."""
        opens = {0: lambda ear: ear.listen(True, after=True)}
        yes = [VOICE] * 15 + [SILENCE] * 40
        came, *_ = self.hear([VOICE] * 12 + [SILENCE] * 10 + yes, opens)
        self.assertEqual(came, [])             # "yo creo que… sí", begun before
        came, *_ = self.hear([VOICE] * 12 + [SILENCE] * 31 + yes, opens)
        self.assertEqual(len(came), 2)         # and its end is not waited for: it is a word
        for tail in (0, 4):
            came, *_ = self.hear([VOICE] * tail + [SILENCE] * 4 + yes, opens)
            self.assertEqual(len(came), 2)

    def test_microphone(self):
        """What the system says of it: muted, not, or that there is none. Without one, PipeWire offers the speakers, or
        nothing; if it does not answer, it is taken for there."""
        source, speakers = '  * media.class = "Audio/Source"', '  * media.class = "Audio/Sink"'
        for about, volume, is_muted in ((source, "Volume: 1.00 [MUTED]", True), (source, "Volume: 1.00", False),
                                        (speakers, "Volume: 1.00", None), ("", "", None), (None, None, False)):
            with mock.patch.object(sound, "wpctl", lambda what, _of, about=about, volume=volume: about if what == "inspect" else volume):
                self.assertIs(sound.microphone(), is_muted)

    def test_the_sound_does_not_answer(self):
        """It is asked once, and not once for each thing: the window waits for it."""
        looked = mock.Mock()
        with mock.patch.object(sound.subprocess, "run", side_effect=subprocess.TimeoutExpired("wpctl", 2)) as run:
            ears = sound.Sound(looked)
            ears.look()
            self.assertEqual((run.call_count, looked.call_args.args), (1, (False, False)))
            ears.mute(True)
        self.assertEqual((run.call_count, looked.call_count), (2, 1))


class TestSentence(unittest.TestCase):
    """The pieces of a sentence, with a Handy that writes what the test says, when it says."""

    def setUp(self):
        """Three pieces of one frame, and nobody writes yet."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.texts, self.written = Path(folder.name), {}, []
        self.threads, self.seen, self.done = [], [], []
        for where, name, value in ((hear, "transcribe", self.transcribe), (hear.GLib, "idle_add", lambda func, *args: func(*args)),
                                   (hear.threading, "Thread", self.thread)):
            patch = mock.patch.object(where, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.sentence = hear.Sentence(self.seen.append, self.done.append)
        for name in "abc":
            hear.record(str(self.folder / f"{name}.wav"), VOICE)

    def thread(self, target, args=(), **_):
        """One that waits for the test."""
        self.threads.append(lambda: target(*args))
        return mock.Mock()

    def transcribe(self, path, _begun):
        """Its text by its name."""
        self.written.append((Path(path).name, frames(path)))
        return self.texts.get(Path(path).name.split(".")[0] if "whole" not in path else "whole", "")

    def say(self, *names):
        """These pieces."""
        for name in names:
            self.sentence.add(str(self.folder / f"{name}.wav"))

    def write(self, place=0):
        """Handy ends one of those that wait."""
        self.threads.pop(place)()

    def test_seen_in_order(self):
        """As it is said, also if the second is written before the first; whole only when it has ended, and it leaves nothing."""
        self.texts = {"a": "Apaga el", "b": "Wi-Fi", "c": ""}
        self.say("a", "b", "c")
        self.write(1)
        self.assertEqual(self.seen, [])
        self.write()
        self.assertEqual((self.seen, self.done), (["Apaga el Wi-Fi"], []))
        self.sentence.end()
        self.assertEqual(self.done, [])
        self.write()
        self.assertEqual((self.seen, self.done), (["Apaga el Wi-Fi"], ["Apaga el Wi-Fi"]))
        self.assertEqual((len(self.written), list(self.folder.iterdir())), (3, []))

    def test_exact(self):
        """For a card the whole is written again, and it is what counts; one piece is already the whole."""
        self.texts = {"a": "Sí", "b": "Pero mañana", "whole": "Sí, pero mañana"}
        self.say("a", "b")
        self.sentence.end(exact=True)
        self.write()
        self.write()
        self.assertEqual(self.done, [])
        self.write()
        self.assertEqual((self.done, self.written[-1]), (["Sí, pero mañana"], ("a.wav.whole.wav", 2)))
        self.assertEqual([path.name for path in self.folder.iterdir()], ["c.wav"])
        self.sentence = hear.Sentence(self.seen.append, self.done.append)
        self.texts = {"c": "Sí"}
        self.say("c")
        self.sentence.end(exact=True)
        self.write()
        self.assertEqual((self.done[1:], self.threads), (["Sí"], []))

    def test_a_piece_is_missing(self):
        """An order never goes without one of its pieces: the whole is tried, and if it fails too, it has failed."""
        for whole in ("Tira las fotos, pero no las de mamá", None):
            with self.subTest(whole=whole):
                self.setUp()
                self.texts = {"a": "Tira las fotos", "b": None, "whole": whole}
                self.say("a", "b")
                self.sentence.end()
                while self.threads:
                    self.write()
                self.assertEqual(self.done, [whole])

    def test_a_handy_that_does_not_answer(self):
        """The whole is not asked of it after that: nobody waits for it twice."""
        self.texts = {"a": "Tira las fotos", "b": None, "whole": "Tira las fotos, pero no las de mamá"}
        self.say("a", "b")
        self.sentence.end()
        with mock.patch.object(hear.time, "monotonic", return_value=self.sentence.since + hear.AGAIN):
            self.write()
            self.write()
        self.assertEqual((self.done, self.threads), ([None], []))

    def test_left(self):
        """Nothing more is written nor told, and its recordings go."""
        self.say("a", "b")
        self.sentence.leave()
        self.write()
        self.write()
        self.sentence.end()
        self.assertEqual((self.written, self.seen, self.done, len(list(self.folder.iterdir()))), ([], [], [], 1))

    def test_ahead(self):
        """One that was being written already is not begun again; thrown away, who writes it stops."""
        path = str(self.folder / "a.wav")
        with mock.patch.object(hear, "transcribe", lambda _path, begun: begun(proc) or "Hola"):
            proc = mock.Mock()
            hear.Writing(path)
            self.write()
            self.say("a")
            self.assertEqual((self.seen, self.written, self.threads), (["Hola"], [], []))
            self.sentence.leave()
            self.assertEqual((hear.WRITING, proc.kill.call_count), ({}, 1))
            ahead = hear.Writing(path)
            ahead.leave()
            self.write()
            self.assertEqual((ahead.text, proc.kill.call_count), (None, 1))
            hear.remove(path)

    def test_nobody_wants_it(self):
        """Who writes it stops then, begun ahead or not."""
        proc = mock.Mock()
        with mock.patch.object(hear, "transcribe", lambda _path, begun: begun(proc) or self.sentence.leave()):
            self.say("a")
            self.write()
        self.assertEqual((proc.kill.call_count, self.done, hear.WRITING), (1, [], {}))

    def test_handy(self):
        """What it writes, what it cannot, and one that is stopped."""
        path, run = str(self.folder / "a.wav"), subprocess.Popen
        for code, text in (("print('x'); print('{\"text\": \" Hola \"}')", "Hola"), ("print('x')", None), ("import time; time.sleep(9)", None),
                           ("print('{\"text\": null}')", ""), ("print('{\"text\": 5}')", None)):
            with mock.patch.object(hear.subprocess, "Popen", lambda _argv, code=code, **more: run([sys.executable, "-c", code], **more)):
                self.assertEqual(REAL(path, (lambda proc: proc.kill()) if "sleep" in code else lambda _proc: None), text)
        with mock.patch.object(hear.subprocess, "Popen", side_effect=FileNotFoundError):
            self.assertIsNone(REAL(path, mock.Mock()))

    def test_a_fault_while_ahead(self):
        """Whatever goes wrong there, who waits for it does not wait for ever."""
        with mock.patch.object(hear, "transcribe", side_effect=RuntimeError):
            ahead = hear.Writing(str(self.folder / "a.wav"))
            with self.assertRaises(RuntimeError):
                self.write()
        self.assertEqual((ahead.over, ahead.text), (True, None))
        hear.remove(ahead.path)

    def test_two_at_once(self):
        """Never three."""
        going, most, gate = [], [], threading.Event()

        def slow(path, _begun):
            """Until the gate opens."""
            going.append(path)
            most.append(len(going))
            gate.wait(5)
            going.remove(path)
            return ""
        with mock.patch.object(hear, "transcribe", slow):
            self.say("a", "b", "c")
            running = [Thread(target=work, daemon=True) for work in self.threads]
            for thread in running:
                thread.start()
            until = time.monotonic() + 5
            while len(most) < 2 and time.monotonic() < until:
                time.sleep(0.001)
            gate.set()
            for thread in running:
                thread.join(5)
        self.assertEqual((max(most), len(most)), (2, 3))


class TestSeen(Base):
    """The talk while somebody speaks."""

    def test_as_it_is_said(self):
        """Each piece is seen, without the answer of before; the last one sends it."""
        talk = self.be("speaking")
        self.says("done")
        self.quiet()
        self.heard_as = "Pon el modo oscuro"
        talk.ears.on_piece("a.wav")
        self.threads.pop()()
        self.assertEqual((talk.state, self.shown[-2:]), ("listening", [("heard", "Pon el modo oscuro"), ("said", "")]))
        self.assertEqual(talk.told()[1], "sub_talking")
        self.heard_as = "y baja el brillo"
        self.speaks("b.wav")
        self.assertEqual((talk.state, talk.mind.agent.send.call_count), ("writing", 1))
        self.threads.pop()()
        self.assertEqual((talk.state, talk.mind.desk.sentence), ("thinking", "Pon el modo oscuro y baja el brillo"))
        talk.mind.agent.send.assert_called_with("Pon el modo oscuro y baja el brillo")

    def test_thrown_away(self):
        """Esc, the mute and typing take away what was half said, and what was in sight comes back."""
        def muted(talk):
            """The system's microphone."""
            self.muted["SOURCE"] = True
            talk.sound.look()
        for leave in (lambda talk: talk.happens("esc"), muted, lambda talk: talk.typing(), lambda talk: talk.leave_alone(True)):
            talk = self.be("speaking")
            self.says("done")
            self.quiet()
            talk.ears.on_piece("a.wav")
            self.threads.pop()()
            talk.ears.listener.talking = True
            talk.ears.on_piece("b.wav")             # not written down yet
            leave(talk)
            self.assertEqual((self.shown[-2:], talk.ears.sentence), ([("heard", "Hola"), ("said", "Son las dos. Y")], None))
            self.threads.pop()()
            self.assertEqual((self.shown[-1][1], talk.mind.agent.send.call_count), ("Son las dos. Y", 1))
            self.doCleanups()
            self.setUp()

    def test_to_a_card(self):
        """What is said to it is seen over its question, which stays, and it is written down again whole."""
        talk = self.be("asking")
        self.heard_as = "Sí"
        talk.ears.on_piece("a.wav")
        self.threads.pop()()
        self.assertEqual((self.shown[-1], talk.state), (("heard", "Sí"), "asking"))
        with mock.patch.object(hear.Sentence, "end") as end:
            talk.ears.on_end(True)
        end.assert_called_once_with(exact=True)
        card = talk.asking.card
        talk.choose("no")
        self.assertEqual((card.answer, talk.ears.sentence), ("no", None))
        self.assertIn(("heard", "Hola"), self.shown[-3:])

    def test_not_understood(self):
        """Said once, and it listens again; not a second time until it has understood something."""
        self.heard_as = ""
        talk = self.be("listening")
        for said in (["not_heard"], ["not_heard"]):
            self.speaks()
            self.threads.pop()()
            self.quiet()
            self.assertEqual((talk.voice.speaker.said, talk.state, talk.ears.listener.on, talk.told()[1]), (said, "listening", True, "not_heard. sub_esc"))
        talk.order("Hola")
        self.says("text", "Dime.")
        self.says("done")
        self.quiet()
        self.speaks()
        self.threads.pop()()
        self.assertEqual(talk.voice.speaker.said, ["not_heard", "Dime.", "not_heard"])


class TestCannotHear(Base):
    """It is never silent about it (states.md, "Why it is silent"), and what is typed still counts."""

    def gone(self):
        """It is looked for until it is taken for gone, and not before."""
        for _ in range(ears.MISSES):
            self.talk.sound.look()
            self.assertEqual(self.talk.ears.deaf, "")
        self.talk.sound.look()
        self.assertEqual(self.talk.ears.deaf, "no_microphone")

    def test_no_microphone(self):
        """None when it opens: said, and said again with the key; connected, the key opens it."""
        self.muted["SOURCE"] = None
        talk = self.talk
        talk.happens("key")
        self.assertEqual((talk.voice.speaker.said, talk.state, talk.ears.listener.on), (["No: no_microphone.", "0."], "speaking", False))
        self.quiet()
        self.assertEqual((talk.state, talk.told()[1]), ("paused", "type. sub_esc"))
        self.assertTrue(talk.order("Hola"))
        self.says("text", "Dime.")
        self.says("done")
        self.quiet()
        self.assertEqual((talk.state, talk.ears.listener.on), ("paused", False))
        talk.happens("key")
        self.assertEqual(len(talk.voice.speaker.said), 5)
        self.quiet()
        self.muted["SOURCE"] = False
        talk.sound.look()
        self.assertEqual(talk.state, "paused")
        talk.happens("key")
        self.assertEqual((talk.state, talk.ears.listener.on), ("listening", True))

    def test_no_room(self):
        """What is said cannot be kept while it is written down: it says so, and goes on."""
        talk = self.be("listening")
        talk.ears.listener.lost = talk.ears.listener.unwritten = True
        talk.sound.look()
        self.assertEqual((talk.voice.speaker.said, talk.ears.misses, talk.ears.listener.unwritten), (["No: no_room.", "0."], 0, False))
        self.quiet()
        self.assertEqual((talk.state, talk.ears.listener.on), ("listening", True))

    def test_its_button(self):
        """With no microphone it mutes nothing: it would be the speakers."""
        talk = self.be("listening")
        with mock.patch.object(sound, "wpctl") as run:
            talk.mute(True)
            self.assertEqual(run.call_args.args, ("set-mute", "@DEFAULT_AUDIO_SOURCE@", "1"))
            run.reset_mock()
            self.muted["SOURCE"] = None
            talk.mute(True)
            run.assert_not_called()

    def test_unplugged(self):
        """While it listens it is said then; while it answers, nothing is lost."""
        talk = self.be("listening")
        self.muted["SOURCE"] = None
        self.gone()
        self.assertEqual((talk.voice.speaker.said[:1], talk.state), (["No: no_microphone."], "speaking"))
        self.doCleanups()
        self.setUp()
        talk = self.be("thinking")
        self.muted["SOURCE"] = None
        self.gone()
        self.assertEqual((talk.voice.speaker.said, talk.state), ([], "thinking"))

    def test_looked_apart(self):
        """What the thread brings counts, unless it is older than another look or the window has gone."""
        talk = self.be("listening")
        self.muted["SOURCE"] = None
        self.due("look")
        self.assertEqual(talk.ears.deaf, "")
        for _ in range(ears.MISSES):
            self.assertEqual(talk.ears.deaf, "")
            self.threads.pop()()
            self.due("look")
        self.threads.pop()()
        self.assertEqual(talk.ears.deaf, "no_microphone")
        self.due("look")
        self.due("look")                       # one at a time
        old, = self.threads
        self.threads.clear()
        self.muted["SOURCE"] = False
        talk.sound.look()
        with mock.patch.object(sound, "microphone", return_value=None):
            old()
        self.assertEqual(talk.ears.deaf, "")
        self.due("look")
        talk.happens("close")
        self.threads.pop()()
        self.assertEqual(talk.state, "closed")

    def test_started_again(self):
        """The microphone went away by itself: another one, with nothing said; again and again, there is none."""
        talk = self.be("writing")
        talk.happens("key")
        talk.ears.listener.talking = True
        talk.ears.on_piece("a.wav")
        talk.happens("key")                    # it was being sent
        old, old.lost = talk.ears.listener, True
        talk.sound.look()
        self.assertIsNot(talk.ears.listener, old)
        self.assertEqual((old.did[-1], talk.ears.sentence, talk.state, talk.ears.listener.on), ("stop", None, "listening", True))
        for misses in range(2, ears.MISSES + 2):
            self.assertEqual(talk.ears.deaf, "")
            talk.ears.listener.lost = True
            talk.sound.look()
            self.assertEqual(talk.ears.misses, misses)
        self.assertEqual((talk.ears.deaf, talk.voice.speaker.said[:1]), ("no_microphone", ["No: no_microphone."]))

    def test_started_again_while_it_is_written(self):
        """A sentence that is whole and is being written down is not lost with the microphone."""
        talk = self.be("writing")
        talk.ears.listener.lost = True
        talk.sound.look()
        self.assertEqual((talk.state, talk.ears.listener.did), ("writing", ["start"]))
        self.threads.pop()()
        talk.mind.agent.send.assert_called_once_with(self.heard_as)
        self.assertEqual(talk.state, "thinking")

    def test_no_handy(self):
        """Not installed, it is said; installed but it fails, too, and nothing is sent."""
        self.handy = False
        self.talk.happens("key")
        self.assertEqual(self.talk.voice.speaker.said[0], "No: no_handy.")
        self.doCleanups()
        self.setUp()
        self.heard_as = None
        talk = self.be("writing")
        self.threads.pop()()
        self.assertEqual((talk.voice.speaker.said[0], talk.mind.agent.send.called), ("No: handy.", False))
        self.quiet()
        self.assertEqual(talk.state, "listening")

    def test_a_card(self):
        """Its question waits for a click, and the key says why."""
        talk = self.be("asking")
        self.muted["SOURCE"] = None
        self.gone()
        talk.happens("key")
        self.assertEqual((talk.state, talk.ears.listener.on, talk.told()[1]), ("asking", False, "fail_no_microphone. sub_esc"))


class TestKey(unittest.TestCase):
    """The key while Willow is running."""

    def press(self, **ran):
        """(whether the app was opened, what gdbus was told)."""
        with mock.patch.object(launch.subprocess, "run", **ran) as run, mock.patch.object(launch, "run_app", return_value=0) as opened, \
                mock.patch.dict(launch.os.environ, {"XDG_ACTIVATION_TOKEN": "gnome-shell/Willow/1-2_TIME3"}):
            self.assertEqual(launch.main(["voice"]), 0)
        return opened.called, run.call_args.args[0]

    def test_passed_on(self):
        """It is told, and nothing is opened; slow to answer, it is not pressed twice."""
        done = subprocess.CompletedProcess
        opened, told = self.press(return_value=done([], 0, "()", ""))
        self.assertEqual((opened, told[0], told[-1]), (False, "gdbus", "{'activation-token': <'gnome-shell/Willow/1-2_TIME3'>}"))
        self.assertFalse(self.press(return_value=done([], 1, "", "Error: Timeout was reached"))[0])

    def test_nobody(self):
        """Not running, on its way out, or no gdbus: it is opened."""
        nobody = "Error: GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown: The name is not activatable"
        ending = "Error: GDBus.Error:org.freedesktop.DBus.Error.NoReply: Message recipient disconnected from message bus without replying"
        for said in (nobody, ending):
            self.assertTrue(self.press(return_value=subprocess.CompletedProcess([], 1, "", said))[0])
        self.assertTrue(self.press(side_effect=FileNotFoundError)[0])
