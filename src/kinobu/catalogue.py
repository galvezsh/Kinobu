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
    strays: str = ""                 # how the keys begin that its package leaves by itself, trusted for every source


@dataclass(frozen=True)
class Program:
    """Software Kinobu installs without asking, as a person would name it."""

    id: str
    name: str
    desc: str
    packages: tuple[str, ...] = ()
    only_kinobu: bool = False        # nobody uses it once Kinobu is gone


MENUS = ("apps", "dev", "ai", "extra", "gaming")
MENU_TITLE = {"apps": "Applications", "dev": "Development", "ai": "AI agents", "extra": "Extra tools", "gaming": "Gaming"}
MENU_TEXT = {
    "apps": "Everyday apps. Firefox always stays installed; the first browser you pick here becomes the default one.",
    "dev": "Editors and IDEs. Python, Node.js, the GraalVM JDK and the build tools are always installed.",
    "ai": "The coding agent that Kinobu integrates into the system. It opens with Super+Shift+Enter.",
    "extra": "Containers, virtual machines, local AI and office suites.",
    "gaming": "To play on this computer too. What the games need of your graphics card comes with it.",
}

STEAM, BITS_32 = "steam-launcher", "i386"        # Steam's package, and what the games of 32 bits are for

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
    W("apps", "mkvtoolnix", "MKVToolNix", "joins, splits and edits MKV videos", source="apt:mkvtoolnix-gui"),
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
    S("extra", "This computer"),
    W("extra", "face", "Face unlock", "open the locked screen by looking at it"),
    S("gaming", "Shops"),
    W("gaming", "steam", "Steam", "Valve's shop, with many games made for Windows too", source=f"apt:{STEAM} steam-libs-{BITS_32}:{BITS_32}"),
)
AI_TOOLS = ("claude", "ollama", "lmstudio")   # installed by the ai block; the rest by apps
AGENT_TOOLS = ("claude",)                     # coding agents, in the order they become the default one

REPOS = (
    Repo("helium", "Helium", "https://raw.githubusercontent.com/imputnet/helium-linux/main/pubkey.asc",
         "/usr/share/keyrings/helium.gpg", "helium.list", ("BE677C1989D35EAB2C5F26C9351601AD01D6378E",)),
    Repo("spotify", "Spotify", "https://download.spotify.com/debian/pubkey_5384CE82BA52C83A.asc",
         "/usr/share/keyrings/spotify.gpg", "spotify.list", ("E1096BCBFF6D418796DE78515384CE82BA52C83A",),
         "/etc/apt/trusted.gpg.d/spotify-"),
    Repo("vscode", "Visual Studio Code", "https://packages.microsoft.com/keys/microsoft.asc",
         "/usr/share/keyrings/microsoft.gpg", "vscode.sources", ("BC528686B50D79E339D3721CEB3E94ADBE1229CF",)),
    Repo("cursor", "Cursor", "https://downloads.cursor.com/keys/anysphere.asc",
         "/usr/share/keyrings/anysphere.gpg", "cursor.sources", ("380FF4BCDC34A4BD92A3565342A1772E62E492D6",)),
    Repo("docker", "Docker", "https://download.docker.com/linux/ubuntu/gpg",
         "/etc/apt/keyrings/docker.asc", "docker.sources", ("9DC858229FC7DD38854AE2D88D81803C0EBFCD88",)),
    # The source and the key are files of Steam's package too, byte for byte: there is one of each, and dpkg finds its own
    Repo("steam", "Steam", "https://repo.steampowered.com/steam/archive/stable/steam.gpg",
         "/usr/share/keyrings/steam.gpg", "steam-stable.list",
         ("BA1816EF8E75005FCF5E27A1F24AEA9FB05498B7", "DB23C56BF0F377FD02970A2A84706F31879D59CB")),
)
# What is installed always, and the packages of each one (a package is written only here)
PROGRAMS = (
    Program("cli", "Command line tools", "curl, git, ripgrep and others",
            ("curl", "wget", "git", "jq", "unzip", "fastfetch", "ripgrep", "fd-find", "gh")),
    Program("terminal", "A better terminal", "find what you typed (Ctrl+R), z, bat, lt, tldr",
            ("fzf", "zoxide", "eza", "bat", "tealdeer", "wl-clipboard")),
    Program("devbase", "Development base", "build tools, Node.js and Python",
            ("build-essential", "nodejs", "npm", "python3-pip", "python3-venv", "python-is-python3")),
    Program("gnomeapps", "GNOME apps", "contacts, calendar, weather, clocks, calculator and characters",
            ("gnome-contacts", "gnome-calendar", "gnome-weather", "gnome-clocks", "gnome-calculator", "gnome-characters")),
    Program("geary", "Geary", "mail", ("geary",)),
    Program("helpers", "System helpers", "VPN, AppImages and graphics information",
            ("wireguard", "libfuse2t64", "vulkan-tools", "mesa-utils")),
    Program("handy", "Handy", "dictation that stays on this computer", ("handy", "ydotool")),
    Program("java", "Java (GraalVM)", "the JDK in /opt/java"),
    Program("uv", "uv", "Python tools"),
    Program("extensions", "GNOME extensions", "the desktop's extensions",
            ("gnome-shell-extensions", "gnome-shell-ubuntu-extensions", "gnome-browser-connector"), True),
    Program("looks", "Icons, cursors and fonts", "the ones the themes use",
            ("papirus-icon-theme", "numix-icon-theme-circle", "elementary-icon-theme", "bibata-cursor-theme",
             "breeze-cursor-theme", "fonts-inter", "fonts-jetbrains-mono"), True),
    Program("screentext", "Text from the screen", "reads the text of a picture (Super+Shift+T)",
            ("tesseract-ocr", "tesseract-ocr-script-latn", "python3-zbar"), True),
    # kinobu-do's music and brightness, the login screen's builder, GTK 4 and libadwaita from Python
    Program("support", "What Kinobu's own apps use", "nothing you open by yourself",
            ("playerctl", "brightnessctl", "libgio-2.0-dev-bin", "python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1",
             "gir1.2-gudev-1.0", "gir1.2-ecal-2.0", "ca-certificates", "gnupg", "ubuntu-drivers-common"), True),
)
# Face unlock: its package is built on the computer (face.py), with what it needs to run and to be built
# (and python3-pip, which is the development base's)
FACE_PACKAGES = ("python3-opencv", "python3-numpy", "libinireader0", "libevdev2", "cmake", "g++", "python3-dev",
                 "python3-setuptools", "python3-wheel")
# Installed by a block of their own (Handy comes from GitHub), not with the rest of the base
ELSEWHERE = ("handy", "gir1.2-gudev-1.0", "gir1.2-ecal-2.0", "ca-certificates", "gnupg", "ubuntu-drivers-common",
             "fzf", "zoxide", "eza", "bat", "tealdeer", "wl-clipboard", "tesseract-ocr", "tesseract-ocr-script-latn",
             "python3-zbar")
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
    return "face" if software_id == "face" else "ai" if software_id in AI_TOOLS else "apps"


def base_packages() -> list[str]:
    """The APT packages the block "apps" installs always."""
    return [p for program in PROGRAMS for p in program.packages if p not in ELSEWHERE]


def packages_of(software_id: str) -> tuple[str, list[str]]:
    """(kind, names) of what a program is made of: ("apt", packages) or ("snap", [name]); ("", []) for the
    ones that are neither (Java, an agent)."""
    for program in PROGRAMS:
        if program.id == software_id:
            return ("apt", list(program.packages)) if program.packages else ("", [])
    if software_id == "lmstudio":
        return "apt", ["lm-studio"]
    if software_id == "face":
        return "apt", ["kinobu-face", *FACE_PACKAGES]
    entry = find(software_id)
    kind, _, rest = (entry.source if entry else "").partition(":")
    if kind == "apt":
        return "apt", rest.split()
    return ("", []) if not rest else ({"deb": "apt"}.get(kind, kind), rest.split()[:1])


def program_of(package: str) -> str:
    """The program an APT package or a snap belongs to, "" when it is none of Kinobu's."""
    ids = [p.id for p in PROGRAMS] + [s.id for s in software()]
    return next((i for i in ids if package in packages_of(i)[1]), "")


def program_name(program_id: str) -> str:
    """A program as a person names it ("Google Chrome"); an unknown id as it is."""
    return next((p.name for p in PROGRAMS if p.id == program_id), name(program_id))


def only_kinobu(program_id: str) -> bool:
    """True for what nobody uses, or renews, once Kinobu is gone."""
    return program_id == "face" or any(p.only_kinobu for p in PROGRAMS if p.id == program_id)


def program_desc(program_id: str) -> str:
    """What a program is for; "" for an unknown one."""
    entry = find(program_id)
    return next((p.desc for p in PROGRAMS if p.id == program_id), entry.desc if entry else "")
