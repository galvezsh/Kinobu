"""Block "voice": Willow, the voice assistant (its launcher and icon, Kokoro, the Piper voices of the
desktop language, its Python packages through uv). Qwen3-TTS and llama.cpp are gone since 0.4."""

import json
import os

from kinobu.blocks.common import render, system_file
from kinobu.engine.step import Block, Change, Ctx, Heading, Step
from kinobu.paths import ROOT

KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
# Model files and their SHA-256 (GitHub's release digests and Hugging Face's LFS ids, read 2026-12-11).
# The voices' .onnx.json files are small settings, not code: they are not pinned.
KOKORO = {
    "kokoro-v1.0.onnx": "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
PIPER = {   # language → voices (path on Hugging Face, SHA-256 of the .onnx); only free licences
    "es": [("es/es_ES/davefx/medium/es_ES-davefx-medium",
            "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07")],
    "en": [("en/en_US/joe/medium/en_US-joe-medium",
            "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"),
           ("en/en_US/kristin/medium/en_US-kristin-medium",
            "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4")],
}
# What 0.3.3 left for Qwen3-TTS (removed: about 2 GB)
QWEN_LEFTOVERS = ("llama", "models/qwen3-tts-1.7b-base-Q4_K_M.gguf", "models/mmproj-qwen3-tts-1.7b-base-Q8_0.gguf")


def language() -> str:
    """The desktop language if Willow has voices for it, English otherwise."""
    lang = os.environ.get("LANG", "").split("_")[0].split(".")[0]
    return lang if lang in PIPER else "en"


def models(ctx: Ctx) -> str:
    """Willow's model folder."""
    return str(ctx.paths.user_data / "voice" / "models")


def model_step(name: str, url: str, sha256: str | None) -> Step:
    """One model file, downloaded once (a cut download goes on from where it stopped)."""

    def path(c: Ctx) -> str:
        """Where it goes."""
        return f"{models(c)}/{name}"

    return Step(f"voice.model.{name}", f"{name} is there",
                lambda c: None if c.sys.files.is_file(path(c)) else Change(f"{name} downloaded"),
                lambda c: c.sys.net.download(url, path(c), sha256=sha256, resume=True), optional=True,
                hint="kinobu update tries again")


def run_py(ctx: Ctx) -> str:
    """The run.py of the installed version (the repository's when nothing is installed yet)."""
    installed = ctx.paths.current / "src" / "kinobu" / "run.py"
    return str(installed) if ctx.sys.files.is_file(installed) else str(ROOT / "src" / "kinobu" / "run.py")


def voice_config(c: Ctx) -> str:
    """~/.config/kinobu/voice.json."""
    return str(c.paths.config / "voice.json")


def config_change(data: dict) -> dict:
    """Kokoro for a new config and for one that chose Qwen3-TTS (gone since 0.4)."""
    if data.get("engine") in (None, "qwen"):
        return {**data, "engine": "kokoro"}
    return data


def config_step() -> Step:
    """voice.json exists and names an engine Willow still has."""

    def check(c: Ctx) -> Change | None:
        """Missing, or Qwen3-TTS → a change."""
        text = c.sys.files.read_text(voice_config(c))
        try:
            data = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError:
            return None
        return None if data and config_change(data) == data else Change("Willow speaks with Kokoro")

    return Step("voice.config", "Willow's settings are kept", check,
                lambda c: c.sys.files.edit_json(voice_config(c), config_change))


def qwen_leftovers(ctx: Ctx) -> list:
    """What 0.3.3 left for Qwen3-TTS: llama.cpp, its models and its reference voices."""
    found = [ctx.paths.user_data / "voice" / r for r in QWEN_LEFTOVERS]
    return [p for p in found if ctx.sys.files.exists(p)] + ctx.sys.files.glob(models(ctx), "qwen-ref-*.wav")


def leftovers_step() -> Step:
    """Qwen3-TTS's files removed (about 2 GB)."""
    return Step("voice.qwen-leftovers", "No Qwen3-TTS leftovers",
                lambda c: Change("Removed Qwen3-TTS's files (that voice is gone; about 2 GB freed)")
                if qwen_leftovers(c) else None,
                lambda c: [c.sys.files.remove_user(p) for p in qwen_leftovers(c)])


def steps(ctx: Ctx):
    """The block's steps."""
    yield Heading("Willow (voice assistant, Super+Shift+Space)")
    if ctx.sys.system_writes:
        launcher = ctx.paths.command("kinobu-launch")
        yield system_file("voice.desktop", str(ctx.paths.applications / "os.kinobu.Voice.desktop"),
                          lambda c: render("apps/voice.desktop", LAUNCHER=launcher), "Willow is in the app grid")
        yield system_file("voice.icon", str(ctx.paths.icons / "hicolor/scalable/apps/os.kinobu.Voice.svg"),
                          lambda c: render("apps/voice.svg"), "Willow's icon is installed")
    for name, sha in KOKORO.items():
        yield model_step(name, f"{KOKORO_URL}/{name}", sha)
    for voice, sha in PIPER[language()]:
        base = voice.rsplit("/", 1)[1]
        yield model_step(f"{base}.onnx", f"{PIPER_URL}/{voice}.onnx", sha)
        yield model_step(f"{base}.onnx.json", f"{PIPER_URL}/{voice}.onnx.json", None)
    yield Step("voice.prepare", "Willow's voice engine is ready", lambda c: Change("Willow's voice engine is ready"),
               lambda c: c.sys.proc.run(["python3", "-I", "-X", "utf8", run_py(c), "willow", "--prepare"],
                                        env={"PATH": f"{c.paths.home}/.local/bin:{os.environ.get('PATH', '')}"}),
               always=True, optional=True, hint="kinobu update tries again")
    yield config_step()
    yield leftovers_step()
    if not ctx.plan and ctx.sys.system_writes and not ctx.sys.apt.installed("handy"):
        ctx.ui.warn("Willow listens through Handy, which is not installed: run kinobu update")


BLOCK = Block("voice", "Willow", "The voice assistant: its app and voices (about 450 MB the first time)", steps,
              update_desc="The voice assistant and its voices")
