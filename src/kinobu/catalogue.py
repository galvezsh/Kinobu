"""The software the user can choose (data only): menus, sources, vendor repositories, browsers.

A source tells the apps block how to install it: "apt:<packages>", "snap:<name> [flags]",
"deb:<package> <url>"; AI tools have none (the ai block installs them). Unticking never uninstalls.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Software:
    """One choice in a menu; on = preselected."""

    menu: str
    id: str
    name: str
    desc: str
    on: bool = False
    source: str = ""


@dataclass(frozen=True)
class Section:
    """A heading inside a menu."""

    menu: str
    title: str


@dataclass(frozen=True)
class Repo:
    """A vendor APT repository, added only when its app is chosen (key checked by fingerprint)."""

    software: str
    name: str
    key_url: str
    keyring: str
    source: str                      # file in files/apt/
    fingerprints: tuple[str, ...]    # primary keys accepted (facts.md: where each was checked)


MENUS = ("apps", "dev", "ai", "extra")
MENU_TITLE = {"apps": "Applications", "dev": "Development", "ai": "AI agents", "extra": "Extra tools"}
MENU_TEXT = {
    "apps": "Everyday apps. Firefox always stays installed; the first browser you pick here becomes the default one.",
    "dev": "Editors and IDEs. Python, Node.js, the GraalVM JDK and the build tools are always installed.",
    "ai": "The coding agent that Kinobu integrates into the system. It opens with Super+Shift+Enter.",
    "extra": "Containers, virtual machines, local AI and office suites.",
}

S, W = Section, Software
CATALOGUE: tuple[Software | Section, ...] = (
    S("apps", "Web browsers"),
    W("apps", "helium", "Helium", "fast, private Chromium", source="apt:helium-bin"),
    W("apps", "chrome", "Google Chrome", "Google's browser", True,
      "deb:google-chrome-stable https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"),
    S("apps", "Media"),
    W("apps", "spotify", "Spotify", "music streaming", source="apt:spotify-client"),
    W("apps", "vlc", "VLC", "plays any video or audio file", source="apt:vlc"),
    S("apps", "Media creation"),
    W("apps", "obs", "OBS Studio", "screen recording and streaming", source="apt:obs-studio"),
    W("apps", "audacity", "Audacity", "audio editor", source="apt:audacity"),
    W("apps", "handbrake", "HandBrake", "video converter", source="apt:handbrake"),
    W("apps", "blender", "Blender", "3D modelling and animation", source="snap:blender --classic"),
    W("apps", "gimp", "GIMP", "photo editing", source="apt:gimp"),
    W("apps", "krita", "Krita", "digital painting", source="apt:krita"),
    S("apps", "Desktop"),
    W("apps", "missioncenter", "Mission Center", "task manager, like the one in Windows (Ctrl+Shift+Esc)", True,
      "snap:mission-center"),
    S("dev", "Editors"),
    W("dev", "vscode", "VS Code", "Microsoft's editor, with Copilot", True, "apt:code"),
    W("dev", "antigravity", "Antigravity", "Google's agentic IDE", source="snap:antigravity-ide-snap --classic"),
    W("dev", "cursor", "Cursor", "AI code editor", source="apt:cursor"),
    W("dev", "androidstudio", "Android Studio", "Android apps", source="snap:android-studio --classic"),
    W("dev", "eclipse", "Eclipse", "Java IDE (Eclipse Foundation)", source="snap:eclipse --classic"),
    S("dev", "JetBrains"),
    W("dev", "intellij", "IntelliJ IDEA", "Java, Kotlin", True, "snap:intellij-idea --classic"),
    W("dev", "pycharm", "PyCharm", "Python", True, "snap:pycharm --classic"),
    W("dev", "webstorm", "WebStorm", "JavaScript, TypeScript", source="snap:webstorm --classic"),
    W("dev", "clion", "CLion", "C, C++", source="snap:clion --classic"),
    W("dev", "goland", "GoLand", "Go", source="snap:goland --classic"),
    W("dev", "rider", "Rider", ".NET, C#", source="snap:rider --classic"),
    W("dev", "phpstorm", "PhpStorm", "PHP", source="snap:phpstorm --classic"),
    W("dev", "rubymine", "RubyMine", "Ruby", source="snap:rubymine --classic"),
    W("dev", "rustrover", "RustRover", "Rust", source="snap:rustrover --classic"),
    W("dev", "datagrip", "DataGrip", "databases", source="snap:datagrip --classic"),
    S("ai", "Coding agents"),
    W("ai", "claude", "Claude Code", "Anthropic", True),
    S("extra", "Containers and virtual machines"),
    W("extra", "docker", "Docker Engine", "containers (used with sudo docker)",
      source="apt:docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin"),
    W("extra", "virtmanager", "virt-manager", "virtual machines with KVM",
      source="apt:virt-manager qemu-system-x86 libvirt-daemon-system ovmf swtpm-tools qemu-utils"),
    S("extra", "Local AI"),
    W("extra", "ollama", "Ollama", "run models on this computer"),
    W("extra", "lmstudio", "LM Studio", "run models on this computer, with a window"),
    S("extra", "Office"),
    W("extra", "libreoffice", "LibreOffice", "Writer, Calc, Impress",
      source="apt:libreoffice libreoffice-gnome libreoffice-style-yaru"),
    W("extra", "onlyoffice", "OnlyOffice", "suite that looks like Microsoft Office", source="snap:onlyoffice-desktopeditors"),
)
AI_TOOLS = ("claude", "ollama", "lmstudio")   # installed by the ai block; the rest by apps
AGENT_TOOLS = ("claude",)                     # coding agents, in the order they become the default one

REPOS = (
    Repo("helium", "Helium", "https://raw.githubusercontent.com/imputnet/helium-linux/main/pubkey.asc",
         "/usr/share/keyrings/helium.gpg", "helium.list", ("BE677C1989D35EAB2C5F26C9351601AD01D6378E",)),
    Repo("spotify", "Spotify", "https://download.spotify.com/debian/pubkey_5384CE82BA52C83A.asc",
         "/usr/share/keyrings/spotify.gpg", "spotify.list", ("E1096BCBFF6D418796DE78515384CE82BA52C83A",)),
    Repo("vscode", "Visual Studio Code", "https://packages.microsoft.com/keys/microsoft.asc",
         "/usr/share/keyrings/microsoft.gpg", "vscode.sources", ("BC528686B50D79E339D3721CEB3E94ADBE1229CF",)),
    Repo("cursor", "Cursor", "https://downloads.cursor.com/keys/anysphere.asc",
         "/usr/share/keyrings/anysphere.gpg", "cursor.sources", ("380FF4BCDC34A4BD92A3565342A1772E62E492D6",)),
    Repo("docker", "Docker", "https://download.docker.com/linux/ubuntu/gpg",
         "/etc/apt/keyrings/docker.asc", "docker.sources", ("9DC858229FC7DD38854AE2D88D81803C0EBFCD88",)),
)
# Browsers that can become the default one, in order of preference: (software id, launcher)
BROWSERS = (("helium", "helium.desktop"), ("chrome", "google-chrome.desktop"))


def software() -> list[Software]:
    """Every choice, in menu order."""
    return [entry for entry in CATALOGUE if isinstance(entry, Software)]


def find(software_id: str) -> Software | None:
    """The entry of a software id."""
    return next((s for s in software() if s.id == software_id), None)


def name(software_id: str) -> str:
    """The visible name of a software id ("Google Chrome")."""
    entry = find(software_id)
    return entry.name if entry else software_id


def block_of(software_id: str) -> str:
    """The block that installs a software id."""
    return "ai" if software_id in AI_TOOLS else "apps"
