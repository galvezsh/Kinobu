# Managed by @APP_NAME@: changes inside this block are overwritten

# Environment. Java, when you have not named another one: the one of now, or the one of before while that one is not there
kinobu_path() { case ":$PATH:" in *":$1:"*) ;; *) [[ -d $1 ]] && PATH="$1:$PATH" ;; esac; }
kinobu_path "$HOME/.local/bin"
for dir in @JAVA_DIR@ /opt/java/graalvm-jdk-*; do
    if [[ -x $dir/bin/java && ${JAVA_HOME:-/opt/java/graalvm-jdk-} == /opt/java/graalvm-jdk-* ]]; then
        export JAVA_HOME=$dir
        kinobu_path "$dir/bin"
        break
    fi
done
unset -f kinobu_path
unset dir
export PATH

# Oh My Bash (interactive shells only)
export OSH="$HOME/.oh-my-bash"
OSH_THEME="@OMB_THEME@"
plugins=(@OMB_PLUGINS@)
completions=(@OMB_COMPLETIONS@)
aliases=(@OMB_ALIASES@)
DISABLE_AUTO_UPDATE=true    # it would ask when a terminal opens, and closed there it never opens well again: `kinobu update` renews it
if [[ $- == *i* && -f $OSH/oh-my-bash.sh ]]; then
    kinobu_was=$(shopt -po noclobber; declare -p CDPATH 2>/dev/null; alias cd wget 2>/dev/null)
    source "$OSH/oh-my-bash.sh"
    # What it changes of the usual, back, or as you had it: `>` writes over a file, cd says nothing, wget begins again. cp and mv do ask first
    unset CDPATH
    unalias cd wget 2>/dev/null
    eval "$kinobu_was"
    unset kinobu_was
fi

# Aliases
@ALIAS_LINES@
# Only where a person types, and each one only if it is installed: Ctrl+R finds what was typed before, Ctrl+T puts a file's
# path in the line, `z some` goes to a folder visited before, `lt` shows a folder as a tree. cd, ls and cat stay as they were
if [[ $- == *i* ]]; then
    export FZF_DEFAULT_OPTS="${FZF_DEFAULT_OPTS---color=16}" BAT_THEME="${BAT_THEME-ansi}"   # the terminal's own colours
    if command -v fzf &>/dev/null; then eval "$(fzf --bash 2>/dev/null)"; fi
    if command -v zoxide &>/dev/null; then eval "$(zoxide init bash)"; fi
    if command -v eza &>/dev/null; then alias lt='eza --tree --level=2'; fi
    # Ubuntu gives these two another name
    if command -v batcat &>/dev/null && ! command -v bat &>/dev/null; then alias bat=batcat; fi
    if command -v fdfind &>/dev/null && ! command -v fd &>/dev/null; then alias fd=fdfind; fi
fi

# ff: fastfetch in the theme's accent: the centre of the rings, the name and the keys take it,
# and the rings carry a faint tint of it. The theme engine writes the colours of each mode
# (~/.local/state/kinobu/terminal-dark and -light), legible on the terminal's background; without
# them, GNOME's accent colour (Settings > Appearance) on a dark terminal.
ff() {
    local mode=light colour ring1 ring2 r g b
    if [[ $(gsettings get org.gnome.desktop.interface color-scheme 2>/dev/null) == *dark* ]]; then mode=dark; fi
    read -r colour ring1 ring2 2>/dev/null <"$HOME/.local/state/kinobu/terminal-$mode" || true
    if [[ -z ${ring2:-} ]]; then
        case $(gsettings get org.gnome.desktop.interface accent-color 2>/dev/null) in
            *blue*)   colour='98;160;234' ;;  *teal*)   colour='51;199;222' ;;
            *green*)  colour='87;227;137' ;;  *orange*) colour='255;163;72' ;;
            *red*)    colour='246;97;81' ;;   *pink*)   colour='240;130;180' ;;
            *purple*) colour='192;97;203' ;;  *slate*)  colour='153;170;190' ;;
            *brown*)  colour='181;131;90' ;;  *)        colour='201;165;74' ;;
        esac
        IFS=';' read -r r g b <<<"$colour"
        ring1="$(((238 * 88 + r * 12) / 100));$(((238 * 88 + g * 12) / 100));$(((238 * 88 + b * 12) / 100))"
        ring2="$(((165 * 88 + r * 12) / 100));$(((165 * 88 + g * 12) / 100));$(((165 * 88 + b * 12) / 100))"
    fi
    KINOBU_ACCENT="38;2;$colour" command fastfetch --logo-color-1 "38;2;$ring1" \
        --logo-color-2 "38;2;$ring2" --logo-color-3 "38;2;$colour" --color-keys "38;2;$colour" "$@"
}

# System info once per Ptyxis window or tab (not in subshells or in IDE terminals started from it)
if [[ $- == *i* && -n ${PTYXIS_VERSION:-} && -z ${KINOBU_FETCHED:-} && ${TERM_PROGRAM:-} != vscode && ${TERMINAL_EMULATOR:-} != JetBrains-JediTerm ]]; then
    export KINOBU_FETCHED=1
    if command -v fastfetch &>/dev/null; then ff; fi
fi
