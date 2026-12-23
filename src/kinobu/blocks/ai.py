"""Block "ai": the AI agents and local AI tools the user chose, uv, and the default agent."""

import os
from pathlib import Path

from kinobu import catalogue, ollama
from kinobu.blocks.apps import deb_step
from kinobu.blocks.common import AGAIN, LATER, unless_out
from kinobu.engine.step import Block, Change, Ctx, Heading, Note, Step

CLAUDE_URL = "https://claude.ai/install.sh"       # official installers, run as the user
LMSTUDIO = "lm-studio https://lmstudio.ai/download/latest/linux/x64?format=deb"   # package, URL
UV_URL = "https://astral.sh/uv/install.sh"
TOOL_LIMIT = 900            # seconds that a tool has to update itself: one that waits for ever would leave the rest without its own
UV_RECEIPT = ".config/uv/uv-receipt.json"       # what its installer leaves: without it, uv refuses to update itself


def local_path(ctx: Ctx) -> None:
    """Put ~/.local/bin first on this run's PATH (where the agents and uv install)."""
    local = str(ctx.paths.home / ".local" / "bin")
    if local not in os.environ.get("PATH", "").split(":"):
        os.environ["PATH"] = local + ":" + os.environ.get("PATH", "")


def has(ctx: Ctx, command: str) -> str | None:
    """The path of an installed command (also in ~/.local/bin)."""
    found = ctx.sys.proc.which(command)
    if found:
        return found
    local = ctx.paths.home / ".local" / "bin" / command
    return str(local) if ctx.sys.files.is_file(local) else None


def install_tool(ctx: Ctx, command: str, url: str, shell: str) -> None:
    """A new tool from its official installer, run as the user with its output in the log."""
    script = ctx.sys.files.temp_file("installer.sh")
    ctx.sys.net.download(url, script)
    with ctx.sys.ledger.announced("tool", [command], user=True, arrived=lambda name: has(ctx, name) is not None):
        ctx.sys.proc.run([shell, str(ctx.sys.files.p(script))])


def claude_step() -> Step:
    """Claude Code by its own installer (a failure is a warning)."""

    def apply(c: Ctx) -> None:
        """Run the installer; it then needs one sign-in."""
        install_tool(c, "claude", CLAUDE_URL, "bash")
        c.ui.report.next_step("Open Claude Code once to sign in: type claude in a terminal")

    return Step("ai.claude", "Already installed", lambda c: None if has(c, "claude") else Change("Installed"), apply, optional=True,
                program="claude", failed="Claude Code could not be installed", hint=f"{LATER}, or see https://claude.ai")


def ollama_step() -> Step:
    """Ollama and its service, for the whole computer: one that is there in another way is left as it is."""

    def apply(c: Ctx) -> None:
        """What is missing: a run that was cut left it without its service."""
        with c.sys.ledger.announced("tool", ["ollama"], user=False, arrived=lambda name: has(c, name) is not None):
            if not has(c, "ollama"):
                ollama.put(c, c.sys.net.latest(ollama.REPOSITORY))
            ollama.serve(c)

    return Step("ai.ollama", "Already installed", lambda c: None if has(c, "ollama") and not ollama.missing(c) else Change("Installed"), apply,
                optional=True, root=True, program="ollama", failed="Ollama could not be installed", hint=f"{LATER}, or see {ollama.PAGE}")


def ollama_update() -> Step:
    """The latest one, only when it is newer."""

    def check(c: Ctx) -> Change | None:
        """An older one → a change."""
        release = c.sys.net.latest(ollama.REPOSITORY)
        if release is None:
            c.ui.info(f"Could not check for a newer Ollama ({ollama.version(c)} kept)")
        return Change(f"Ollama {release.version} installed") if release and ollama.old(c, release) else None

    return Step("ai.update.ollama", "Up to date", check, lambda c: ollama.renew(c, c.sys.net.latest(ollama.REPOSITORY)), optional=True, root=True,
                program="ollama", failed="Ollama could not be updated", hint="the one that was there goes on")


def default_agent(ctx: Ctx) -> str | None:
    """The first chosen agent that is installed; with none chosen, any installed one."""
    for tool in catalogue.AGENT_TOOLS:
        if tool in ctx.chosen and (ctx.plan or has(ctx, tool)):
            return has(ctx, tool) or tool
    for tool in catalogue.AGENT_TOOLS:
        if has(ctx, tool):
            return has(ctx, tool)
    return None


def agent_step(ctx: Ctx) -> Step | Note:
    """The agent Super+Shift+Enter opens (~/.config/kinobu/agent). Another one that the person wrote there stays while it is there."""

    def check(c: Ctx) -> Change | None:
        """The file names the default agent (or is gone when there is none), as kinobu-launch reads it: by its whole path."""
        path = c.paths.config / "agent"
        agent = default_agent(c)
        current = c.sys.files.read_text(path).strip()
        if current.startswith("/") and c.sys.files.is_file(current):
            return None
        if agent is None:
            return Change("No agent installed: Super+Shift+Enter has nothing to open") if current else None
        return None if current == agent else Change(f"{os.path.basename(agent)} opens with Super+Shift+Enter")

    def apply(c: Ctx) -> None:
        """Write or remove the file."""
        path = c.paths.config / "agent"
        agent = default_agent(c)
        if agent is None:
            c.sys.files.remove_user(path)
        else:
            c.sys.files.put_user(path, agent + "\n")

    if not default_agent(ctx) and not ctx.sys.files.read_text(ctx.paths.config / "agent").strip():
        return Note("None yet: Super+Shift+Enter has nothing to open")
    return Step("ai.default-agent", "The default agent opens with Super+Shift+Enter", check, apply)


def npm_prefix_step() -> Step:
    """npm installs global tools in ~/.local instead of /usr (no sudo needed). One that the person has in their home already needs
    none either, and nvm does not go with it: each of its versions has a folder of its own."""

    def check(c: Ctx) -> Change | None:
        """npm present with a prefix that is the system's → a change."""
        if not c.sys.proc.which("npm") or c.sys.ledger.undone("choice", "npm-prefix") or c.sys.files.exists(c.paths.home / ".nvm/nvm.sh"):
            return None
        prefix = c.sys.proc.out(["npm", "config", "get", "prefix"]).strip()
        return None if Path(prefix).is_relative_to(c.paths.home) else Change("npm installs global tools in ~/.local")

    return Step("ai.npm-prefix", "npm installs global tools in your folder", check,
                lambda c: c.sys.choose("npm-prefix", str(c.paths.home / ".local")), optional=True, program="devbase",
                failed="npm could not be told to install in ~/.local")


def steps(ctx: Ctx):
    """The block's steps, or its update form."""
    local_path(ctx)
    if ctx.updating:
        yield from update_steps(ctx)
        return
    yield npm_prefix_step()
    if "claude" in ctx.chosen:
        yield Heading("Claude Code")
        yield claude_step()
    if ctx.sys.system_writes and "ollama" in ctx.chosen:
        yield Heading("Ollama")
        yield ollama_step()
    if ctx.sys.system_writes and "lmstudio" in ctx.chosen:
        yield Heading("LM Studio")
        package, url = LMSTUDIO.split(" ", 1)
        yield deb_step("lmstudio", f"{package} {url}", updates="")
    yield Heading("uv (Python tools for your agents)")
    yield uv_step()
    yield Heading("Default agent")
    yield agent_step(ctx)


def uv_step() -> Step:
    """uv by its own installer. Willow's voices need it, so an update brings it too."""
    return Step("ai.uv", "Already installed", lambda c: None if has(c, "uv") else Change("Installed"),
                lambda c: install_tool(c, "uv", UV_URL, "sh"), optional=True, program="uv",
                failed="uv could not be installed", hint=f"Willow has no voice without it; {AGAIN}")


def update_steps(ctx: Ctx):
    """Each installed tool updated with its own updater."""
    claude, theirs, studio = has(ctx, "claude"), has(ctx, "ollama"), ctx.sys.apt.installed("lm-studio")
    if claude:
        yield Heading("Claude Code")
        yield Step("ai.update.claude", "Up to date", lambda c: Change("Up to date"),
                   lambda c: c.sys.proc.run([has(c, "claude") or "claude", "update"], timeout=TOOL_LIMIT), always=True,
                   optional=True, failed="Claude Code could not be updated", hint="it updates itself too")
    if theirs:
        yield Heading("Ollama")
        yield ollama_update() if ctx.sys.files.exists(ollama.PROGRAM) else Note("It was put here in another way, and it is left as it is")
    if studio:
        yield Heading("LM Studio")
        yield Note("It is updated by hand: lmstudio.ai has the newest one")
    if not (claude or theirs or studio):
        yield Heading("AI tools")
        yield Note("None installed")
    yield Heading("uv (Python tools for your agents)")
    if has(ctx, "uv") and not ctx.sys.files.exists(ctx.paths.home / UV_RECEIPT):
        yield Note("It was put here in another way, and it is left as it is")
    elif has(ctx, "uv"):
        yield Step("ai.update.uv", "Up to date", lambda c: Change("Up to date"),
                   lambda c: c.sys.proc.run([has(c, "uv") or "uv", "self", "update"], timeout=TOOL_LIMIT), always=True, optional=True,
                   failed="uv could not be updated")
    else:
        yield unless_out(ctx, "tool", "uv", "uv", uv_step())
    yield Heading("Default agent")
    yield agent_step(ctx)


BLOCK = Block("ai", "AI tools", "The AI agents and local AI tools you choose", steps,
              update_desc="The AI tools that are installed", extra=True)
