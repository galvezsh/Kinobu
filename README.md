<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/kinobu-dark.svg">
    <img alt="Kinobu" src="assets/kinobu-light.svg" width="640">
  </picture>
</p>

# Kinobu

> **Stable roots, endless growth.**

**The agentic Ubuntu desktop.** One command that turns a fresh Ubuntu 26.04 LTS into a computer ready to work with AI: the apps, the development tools, AI agents truly integrated into the system, a voice assistant and a familiar, good-looking desktop where everything works together from the first minute.

**It is not an operating system**, nor another Linux distribution: it is a customisation layer on top of Ubuntu, as Samsung's One UI is on top of Android. Underneath there is still the same Ubuntu, with its updates, its apps and its support. Kinobu sets it up, gives it its look, adds its own apps and keeps it all up to date.

By **Alberto Gálvez** ([agalvezsh](https://github.com/galvezsh)) · version **0.8.1** (in development) · [AGPL-3.0-or-later](LICENSE)

> [!WARNING]
> Kinobu 0.8.1 is still in development and tested in simulation and on a test computer: do not use it on a computer you care about yet.

## Why it exists

Installing an AI agent is easy. **Truly integrating it into the system** is not: it has to be set up to measure, and almost nothing gives you that done, and done well.

[Omarchy](https://omarchy.org) does, but on Arch and Hyprland: a base that changes every day and a desktop you have to learn from scratch. Kinobu brings the idea to a base that is **stable for years** and to a desktop **you already know**, made for real work and programming, with no fear of an update breaking it.

## The name

**Ki** + g**no**me + u**bu**ntu = **Kinobu**

Like Omarchy, the name says what it is made of: **GNOME** and **Ubuntu** are the base. *Ki* means "tree" in Japanese and *nobu*, "to grow": **the tree grows**. A tree is not replaced: it keeps its roots and its trunk and grows on them. Kinobu does not reinvent Ubuntu or GNOME; it improves what already works.

The logo is a trunk seen from above: the thick outer ring is the base, the inner rings are what Kinobu adds, and the centre takes your accent colour. Each major version will be a new ring, named after a fruit.

## What you get

- **A desktop you already know.** A dock at the bottom with the apps you choose, Ubuntu's own ones gathered in three folders, four workspaces, shortcuts that are easy to guess (Super+Shift and a letter opens an app, Super+Ctrl and a letter a page of Settings) and **Trail**, the cheat sheet on **Super+K**, which begins with how to remember them. **Super+Shift+T** copies the text of anything you see, even in a picture or a video, and reads QR codes: mark it and it is copied, without leaving your computer. **Super+V** brings back the last things you copied (they stay written on your disk, passwords too; its menu has a private mode that stops it). A screen that turned off by itself comes back with a move of the mouse; the password is asked after a suspend and after **Super+L**.
- **AI agents, integrated.** Claude Code opens with **Super+Shift+Enter**, knows this system through Kinobu's skill, builds programs the right way (a spec agreed before the code and precise enough to think it out with a strong model and build it with a lighter one, today's documentation, git checkpoints, a context that survives a new conversation, an architecture that can grow), debates your ideas honestly with a council of independent advisors, can ask a read-only investigator for help and notifies you when it finishes or needs your permission. More agents will follow once this one is complete.
- **Talk to your computer.** **Willow** (Super+Shift+Space) listens and answers aloud with voices that run on your computer: your voice never leaves it. The words, and what it reads to answer you, go to Claude with your own account. It answers in the language you speak to it. It changes the volume, the theme or the music, reads, writes and changes your calendar (that of your Google account too, if it is in GNOME, so it reaches your phone), reminds you of things on any day, chooses which apps open when you log in, puts your windows in their place, rewrites the text you have selected, finds your files, reads them and keeps them in order, begins a mail that you then send, remembers what you ask it to, looks at your computer, your screen or the web when you ask, and opens your projects in Claude Code for the real work. It asks before anything delicate, and it can undo nearly everything it does. Its menu has examples of what you can ask. **Handy** (Super+Space) types what you dictate.
- **A terminal that helps.** Still bash, with **Ctrl+R** to find what you typed before, **Ctrl+T** to put a file in the line and `z` to go back to a folder by a few letters of its name; `bat` shows a file with colours, `lt` a folder as a tree and `tldr` a few examples of any command.
- **Your look, your way.** **Grove** changes the whole look at once with eight themes (Kinobu, Tokyo Night, Catppuccin with Dracula, Nord, Gruvbox, Rosé Pine, Windows and macOS), each with at least two dark and two light palettes: app colours, icons, cursor, terminal and window buttons. Pick your own icons, cursor, fonts and a wallpaper per workspace, and they stay when you change themes; make a theme of your own from any other and change its colours. The login screen wears Kinobu's own background, without Ubuntu's logo, Kinobu's small rings turn under the maker's logo while the computer starts, and a soft chord greets you when you log in (or a sound of your own, or none). With Papirus icons, the folders take the theme's colour.
- **To play too, if you want.** Tick **Steam** in the installer's last menu and it comes ready: what the games need of your graphics card comes with it.
- **Easy to follow.** A quick check of your computer, menus to choose your software and a clean screen that shows each step, made for people who are new to the terminal.
- **For every user of the computer.** Kinobu installs itself once for the whole system; each user gets their own part at their first login.
- **Done right, then left alone.** Run it again at any time: it only does what is missing. It saves your GNOME settings first, logs every run and never touches disks or partitions.
- **Up to date, safely.** `kinobu update` brings the latest published Kinobu, checks it before it runs, then updates Ubuntu, your apps and your agents. `kinobu plan` shows what it would change, changing nothing. If the login screen's theme cannot be built after an Ubuntu update, Ubuntu's own comes back by itself.

## Quick start

There is no published release yet: the first one will be 1.0. Until then, download [the version in development](https://github.com/galvezsh/Kinobu/archive/refs/heads/dev.tar.gz) (`Kinobu-dev.tar.gz`), unpack it and run it:

```bash
tar xzf Kinobu-dev.tar.gz
cd Kinobu-dev/
./kinobu install
```

Run it **as your normal user** (not with `sudo`), **from a terminal in the GNOME desktop**, on Ubuntu 26.04 LTS (amd64) with about 25 GB free and an internet connection. It checks the computer, lets you choose your software, tells you what it is going to do and asks before changing anything. Afterwards the `kinobu` command is installed for every user.

To bring a newer version in development, download it again and run `./kinobu plan` and then `./kinobu update` from the unpacked folder. Your look, your choices and your apps are kept. A Kinobu older than 0.8.0 goes to 0.8.0 first (Kinobu tells you how). From 1.0 on, `kinobu update` will bring it by itself.

| Command | What it does |
|---|---|
| `kinobu install` | Sets this computer up. Run again, its menus come with what you have ticked, and it puts back what you took out |
| `kinobu update` | Brings Kinobu, Ubuntu, your apps and your agents up to date; your look is kept |
| `kinobu plan` | Shows what `install` or `update` would change now; nothing is changed |
| `kinobu list` | Shows what Kinobu has put on this computer: programs, extensions and changes; `kinobu list all`, every file and setting with what it was before |
| `kinobu rollback` | Goes back to the Kinobu from before the last update, also without internet. Your look, files and programs stay |
| `kinobu remove` | Takes Kinobu off and puts Ubuntu back as it was. It asks which programs go, shows everything first and never touches your documents. `kinobu remove user`: only your user; `kinobu plan remove`: only look |
| `kinobu check` | Only checks this computer; nothing is changed |
| `kinobu user` | Sets Kinobu up for another user of the computer (it also runs by itself at their first login) |

## Kinobu's apps

They speak English, Spanish, German, French, Italian and Portuguese, following the desktop's language.

| App | What it is | Open it |
|---|---|---|
| **Sprout** | The welcome tour | Super+F1 |
| **Trail** | Every keyboard shortcut on screen | Super+K |
| **Willow** | The voice assistant | Super+Shift+Space |
| **Grove** | All of Kinobu's settings, in one window with five parts: | Super+Ctrl+T, or the app grid ("Kinobu settings" finds it too) |
| · Look | Themes (GNOME's panels included), icons, cursors, fonts, wallpapers and sounds | |
| · Notices | What Kinobu tells you: that an agent finishes, fails or needs you (and Willow, when you are not looking at it), with sounds you can tell apart without looking (three notes, two or one); and a charger that is not enough, a disk that is failing, a USB device in a slow port, a drive unplugged without ejecting it, or a Windows drive that does not open, which it repairs if you say yes | |
| · Startup apps | What opens when you log in: any app or command of yours, at once or some seconds later, and which ones are off | |
| · Touchpad | What it does when you swipe with three fingers (at first, to move between desktops and windows) or four (to change, maximise or minimise the window in use), what closing the thumb and three fingers does (at first, it shows all your apps) and opening them (the desktop), and how fast two fingers scroll | |
| · Face unlock | Opens the lock screen with your face, on a computer with an infrared camera like the ones of Windows Hello, if you chose `Face unlock`. Only the lock screen: turning the computer on and everything that asks for an administrator still want your password | |
| **Gate** | Approves or denies what an agent, or Willow with its window closed, asks permission for | Opens by itself |

## Undoing things

**To leave Kinobu: `kinobu remove`.** GNOME goes back to how it was before Kinobu, setting by setting, but for what you changed yourself since then; your programs stay unless you tick them.

**If an update of Kinobu goes wrong: `kinobu rollback`.** If not even that starts, run the version from before by its own name: `ls /usr/local/share/kinobu/versions` shows the two on the computer, and `sh /usr/local/share/kinobu/versions/<the older one>/kinobu rollback` goes back to it.

To undo only one thing (what you take out, or change, stays so in the updates; `kinobu install` puts back what you took out):

| To undo | Do |
|---|---|
| All GNOME settings | `(dconf reset -f / && dconf load /) < ~/.local/state/kinobu/dconf-<date>.ini`, then log out and in. The oldest of those files, never deleted, is from before Kinobu |
| Shell changes | Remove the `kinobu` block from `~/.bashrc` (a backup is in `~/.bashrc.kinobu.bak`) and `rm -rf ~/.oh-my-bash` |
| App colours | Remove the `kinobu` block from `~/.config/gtk-4.0/gtk.css` and `~/.config/gtk-3.0/gtk.css` (applying a theme in Grove puts it back) |
| Agent context and notifications | Remove the `kinobu` links, block and hook entries in `~/.claude/` |
| Kinobu's login screen | `sudo kinobu-login-screen --remove` |
| Kinobu's boot splash | `sudo kinobu-boot-splash --remove` (Ubuntu's comes back at the next start) |
| Face unlock | Grove > Face unlock > Delete my face; or `sudo apt purge kinobu-face`, which also deletes the faces of the other users |
| The login and logout sounds | Grove > Look > Sounds, or turn the alert sounds off in Settings > Sound |

## Learn more

- **[specs/](specs/)**: how Kinobu is designed and why, and the facts it relies on.
- **[AGENTS.md](AGENTS.md)**: how the code is organised and tested, for contributors and AI agents.
- **[Licence](LICENSE)**: GNU AGPL-3.0-or-later. One file of Kinobu's GNOME extension is GPL-3.0-or-later: `wallpapers.js`, the wallpaper of each workspace, which takes after [workspace-wallpapers](https://github.com/jonathan-lambrechts/gnome-workspace-wallpapers), by Jonathan Lambrechts (GPL-2.0-or-later).
