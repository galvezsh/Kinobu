"""Block "voice": Willow, the voice assistant (its launcher and icon, Kokoro, the Piper voices of the
desktop language, its Python packages through uv)."""

import os

from kinobu.apps import i18n
from kinobu.blocks.apps import handy_settings_step
from kinobu.blocks.common import AGAIN, packages_step, render, system_file
from kinobu.engine.step import USER, Block, Change, Ctx, Heading, Note, Step
from kinobu.paths import PYTHON, ROOT

KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e"
# Model files and their SHA-256 (GitHub's release digests and Hugging Face's LFS ids, read 2026-12-11; the .onnx.json, of that
# commit, worked out from the files on 2026-12-23).
KOKORO = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
SIZES = {   # one of another size was cut before Kinobu waited for the disk (0.6.4): it is brought again
    "kokoro-v1.0.onnx": 325505369, "voices-v1.0.bin": 28214398, "es_ES-davefx-medium.onnx": 63221984,
    "en_US-joe-medium.onnx": 63221984, "en_US-kristin-medium.onnx": 63531379,
}
PIPER = {   # language → voices (path on Hugging Face, SHA-256 of the .onnx and of its .onnx.json); only free licences
    "es": [("es/es_ES/davefx/medium/es_ES-davefx-medium",
            "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07",
            "7d82d069eccca0f87963bd23c33166fe1ef6d24a6b231543931bfe692397f256")],
    "en": [("en/en_US/joe/medium/en_US-joe-medium",
            "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2",
            "9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56"),
           ("en/en_US/kristin/medium/en_US-kristin-medium",
            "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4",
            "5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c")],
}


def language() -> str:
    """The language that Willow speaks here (its texts'), if it has voices for it; English otherwise."""
    lang = i18n.language()
    return lang if lang in PIPER else "en"


def models(ctx: Ctx) -> str:
    """Willow's model folder."""
    return str(ctx.paths.user_data / "voice" / "models")


def model_step(name: str, url: str, sha256: str) -> Step:
    """One model file, downloaded once (a cut download goes on from where it stopped)."""

    def path(c: Ctx) -> str:
        """Where it goes."""
        return f"{models(c)}/{name}"

    def whole(c: Ctx) -> bool:
        """There, and all of it."""
        size = c.sys.files.size(path(c))
        return size == SIZES.get(name, size) and size > 0

    return Step(f"voice.model.{name}", f"{name} is there", lambda c: None if whole(c) else Change(f"{name} downloaded"),
                lambda c: c.sys.net.download(url, path(c), sha256=sha256, resume=True), optional=True,
                failed=f"{name} could not be downloaded", hint=AGAIN)


def run_py(ctx: Ctx) -> str:
    """The run.py of the installed version (the repository's when nothing is installed yet)."""
    installed = ctx.paths.current / "src" / "kinobu" / "run.py"
    return str(installed) if ctx.sys.files.is_file(installed) else str(ROOT / "src" / "kinobu" / "run.py")


def voice_config(c: Ctx) -> str:
    """~/.config/kinobu/voice.json."""
    return str(c.paths.config / "voice.json")


def config_change(data: dict) -> dict:
    """Kokoro for a new config; the engine it names, when there is one."""
    return {"engine": "kokoro", **data}


def config_step() -> Step:
    """voice.json exists and names an engine."""

    def check(c: Ctx) -> Change | None:
        """Missing, or without an engine → a change."""
        data = c.sys.files.read_object(voice_config(c))
        return None if data is None or data and config_change(data) == data else Change("Willow speaks with Kokoro")

    return Step("voice.config", "Willow's settings are kept", check,
                lambda c: c.sys.files.edit_json(voice_config(c), config_change))


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("Willow (voice assistant, Super+Shift+Space)")
    if ctx.sys.system_writes:
        launcher = ctx.paths.command("kinobu-launch")
        yield system_file("voice.desktop", str(ctx.paths.applications / "os.kinobu.Voice.desktop"),
                          lambda c: render("apps/voice.desktop", LAUNCHER=launcher), "Willow is in the app grid")
        yield system_file("voice.icon", str(ctx.paths.icons / "hicolor/scalable/apps/os.kinobu.Voice.svg"),
                          lambda c: render("apps/voice.svg"), "Willow's icon is installed")
    yield packages_step("voice.calendar", "Willow can read and write the calendar", lambda c: ["gir1.2-ecal-2.0"], optional=True,
                        failed="What opens the calendar for Willow could not be installed", hint=AGAIN)
    for name, sha in KOKORO.items():
        yield model_step(name, f"{KOKORO_URL}/{name}", sha)
    for voice, *sums in PIPER[language()]:
        for ending, sha in zip((".onnx", ".onnx.json"), sums, strict=True):
            yield model_step(f"{voice.rsplit('/', 1)[1]}{ending}", f"{PIPER_URL}/{voice}{ending}", sha)
    yield Step("voice.prepare", "Willow's voice engine is ready", lambda c: Change("Willow's voice engine is ready"),
               lambda c: c.sys.proc.run([PYTHON, "-I", "-X", "utf8", run_py(c), "willow", "--prepare"],
                                        env={"PATH": f"{c.paths.home}/.local/bin:{os.environ.get('PATH', '')}"}),
               always=True, optional=True, failed="Willow's voice engine could not be prepared",
               hint=AGAIN)
    yield config_step()
    if ctx.mode == USER and ctx.sys.apt.installed("handy"):       # the block "apps" does it for who installs
        yield Heading("Handy (dictation that stays on this computer)")
        yield handy_settings_step()
    if ctx.left_out("apt", "handy"):
        yield Note("Willow listens through Handy, which you took out: it cannot hear you")
    elif not ctx.plan and ctx.sys.system_writes and not ctx.sys.apt.installed("handy"):
        ctx.ui.warn("Willow listens through Handy, which is not installed: run kinobu update")


BLOCK = Block("voice", "Willow", "The voice assistant: its app and voices (about 450 MB the first time)", steps,
              update_desc="The voice assistant and its voices", extra=True)
