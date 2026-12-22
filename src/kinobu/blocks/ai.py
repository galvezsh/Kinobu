"""Block "ai": the AI agents and local AI tools the user chose, uv, and the default agent."""

import os

from kinobu import catalogue
from kinobu.blocks.apps import deb_step
from kinobu.engine.step import Block, Change, Ctx, Heading, Note, Step

# Official installers, run as the user: (software id, command it installs, installer URL, shell)
INSTALLERS = (
    ("claude", "claude", "https://claude.ai/install.sh", "bash"),
    ("ollama", "ollama", "https://ollama.com/install.sh", "sh"),
)
LMSTUDIO = "lm-studio https://lmstudio.ai/download/latest/linux/x64?format=deb"   # package, URL
UV_URL = "https://astral.sh/uv/install.sh"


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


def run_installer(ctx: Ctx, url: str, shell: str) -> None:
    """Download an official installer and run it as the user, its output in the log."""
    script = ctx.sys.files.temp_file("installer.sh")
    ctx.sys.net.download(url, script)
    ctx.sys.proc.run([shell, str(ctx.sys.files.p(script))])


def install_tool(ctx: Ctx, command: str, url: str, shell: str) -> None:
    """A new tool from its official installer: written down before it starts, taken off when it fails."""
    item = ctx.sys.ledger.record("tool", command, user=command != "ollama")     # Ollama is for the whole computer
    ctx.sys.ledger.save()
    try:
        run_installer(ctx, url, shell)
    finally:
        if item is not None and not has(ctx, command):
            ctx.sys.ledger.drop(item)


def installer_step(software_id: str, command: str, url: str, shell: str) -> Step:
    """A tool installed by its vendor's own installer (a failure is a warning)."""
    name = catalogue.name(software_id)

    def apply(c: Ctx) -> None:
        """Run the installer; an agent then needs one sign-in."""
        install_tool(c, command, url, shell)
        if software_id in catalogue.AGENT_TOOLS:
            c.ui.report.next_step(f"Open {name} once to sign in: type {command} in a terminal")

    return Step(f"ai.{software_id}", "Already installed",
                lambda c: None if has(c, command) else Change("Installed"), apply, optional=True,
                program=software_id, failed=f"{name} could not be installed",
                hint=f"run Kinobu again later, or see {url.rsplit('/', 1)[0]}")


def default_agent(ctx: Ctx) -> str | None:
    """The first chosen agent that is installed; with none chosen, any installed one."""
    for tool in catalogue.AGENT_TOOLS:
        if tool in ctx.chosen and has(ctx, tool):
            return has(ctx, tool)
    for tool in catalogue.AGENT_TOOLS:
        if has(ctx, tool):
            return has(ctx, tool)
    return None


def agent_step() -> Step:
    """The agent Super+Shift+Enter opens (~/.config/kinobu/agent)."""

    def check(c: Ctx) -> Change | None:
        """The file names the default agent (or is gone when there is none)."""
        path = c.paths.config / "agent"
        agent = default_agent(c)
        current = c.sys.files.read_text(path).strip()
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

    return Step("ai.default-agent", "The default agent opens with Super+Shift+Enter", check, apply)


def npm_prefix_step() -> Step:
    """npm installs global tools in ~/.local instead of /usr (no sudo needed)."""

    def check(c: Ctx) -> Change | None:
        """npm present with another prefix → a change."""
        if not c.sys.proc.which("npm"):
            return None
        prefix = c.sys.proc.out(["npm", "config", "get", "prefix"]).strip()
        return None if prefix == str(c.paths.home / ".local") else Change("npm installs global tools in ~/.local")

    return Step("ai.npm-prefix", "npm installs global tools in ~/.local", check,
                lambda c: c.sys.choose("npm-prefix", str(c.paths.home / ".local")), optional=True, program="devbase",
                failed="npm could not be told to install in ~/.local")


def steps(ctx: Ctx):
    """The block's steps, or its update form."""
    local_path(ctx)
    if ctx.updating:
        yield from update_steps(ctx)
        return
    yield npm_prefix_step()
    for software_id, command, url, shell in INSTALLERS:
        if software_id not in ctx.chosen:
            continue
        if ctx.user_mode and software_id not in catalogue.AGENT_TOOLS:
            continue                       # Ollama installs a system service: never in a user run
        yield Heading(catalogue.name(software_id))
        yield installer_step(software_id, command, url, shell)
    if ctx.sys.system_writes and "lmstudio" in ctx.chosen:
        yield Heading("LM Studio")
        package, url = LMSTUDIO.split(" ", 1)
        yield deb_step("lmstudio", f"{package} {url}")
    yield Heading("uv (Python tools for your agents)")
    yield Step("ai.uv", "Already installed", lambda c: None if has(c, "uv") else Change("Installed"),
               lambda c: install_tool(c, "uv", UV_URL, "sh"), optional=True, program="uv",
               failed="uv could not be installed", hint="see https://docs.astral.sh/uv/")
    yield Heading("Default agent")
    yield agent_step()


def update_steps(ctx: Ctx):
    """Each installed tool updated with its own updater."""
    found = False
    for software_id, command, url, shell in INSTALLERS:
        if not has(ctx, command):
            continue
        found = True
        yield Heading(catalogue.name(software_id))
        if software_id == "claude":
            yield Step("ai.update.claude", "Up to date", lambda c: Change("Up to date"),
                       lambda c: c.sys.proc.run([has(c, "claude") or "claude", "update"]), always=True,
                       optional=True, failed="Claude Code could not be updated", hint="it updates itself too")
        elif ctx.sys.system_writes:        # Ollama: the installer is also the updater (settings kept)
            yield Step(f"ai.update.{software_id}", "Up to date", lambda c: Change("Up to date"),
                       lambda c, url=url, shell=shell: run_installer(c, url, shell), always=True, optional=True,
                       failed=f"{catalogue.name(software_id)} could not be updated")
    if ctx.sys.apt.installed("lm-studio"):
        found = True
        yield Heading("LM Studio")
        yield Note("It updates itself")
    if not found:
        yield Heading("AI tools")
        yield Note("None installed")
    yield Heading("uv (Python tools for your agents)")
    if has(ctx, "uv"):
        yield Step("ai.update.uv", "Up to date", lambda c: Change("Up to date"),
                   lambda c: c.sys.proc.run([has(c, "uv") or "uv", "self", "update"]), always=True, optional=True,
                   failed="uv could not be updated")
    else:
        yield Note("Not installed")
    yield Heading("Default agent")
    yield agent_step()


BLOCK = Block("ai", "AI tools", "The AI agents and local AI tools you choose", steps,
              update_desc="The AI tools that are installed")
