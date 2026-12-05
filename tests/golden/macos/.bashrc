# .bashrc
case $- in
  *i*) ;;
  *) return ;;
esac

if [ -r "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env" ]; then
  case $- in
    *a*) source "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env" ;;
    *)
      set -a
      source "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env"
      set +a
      ;;
  esac
fi

export PATH="$HOME/bin:$HOME/.local/bin:$PATH"
bin_exists() { command -v "$1" >/dev/null 2>&1; }
[ -f "$HOME/.aliases" ] && source "$HOME/.aliases"
# --- bash_base ---
ulimit -n 65536

export COLORTERM="${COLORTERM:-truecolor}"

set_win_title() {
  local status=$?
  printf '\033]0;%s@%s:%s\007' "${USER:-?}" "${HOSTNAME%%.*}" "${PWD/#$HOME/~}"
  return "$status"
}
case ";${PROMPT_COMMAND:-};" in
  *";set_win_title;"*|*"; set_win_title;"*) ;;
  *) PROMPT_COMMAND="set_win_title${PROMPT_COMMAND:+;${PROMPT_COMMAND}}" ;;
esac

checkpoint() {
  local script="$HOME/.agents/skills/checkpoint/scripts/checkpoint.py"
  if [ ! -r "$script" ]; then
    script="$HOME/.claude/skills/checkpoint/scripts/checkpoint.py"
  fi
  if [ ! -r "$script" ]; then
    printf '%s\n' "checkpoint: install the checkpoint skill for Codex or Claude Code" >&2
    return 1
  fi
  uv run --no-project --script "$script" "$@"
}

epoch() {
  python3 - "$1" <<'PYEOF'
import sys, datetime as d
print(d.datetime.fromtimestamp(int(sys.argv[1])).isoformat())
PYEOF
}

[ -f "$HOME/repos/limrun/cluster/playbooks/lim-helpers.sh" ] && source "$HOME/repos/limrun/cluster/playbooks/lim-helpers.sh"
if [ -d "/opt/homebrew/bin" ]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi
[ -r "$HOME/.orbstack/shell/init.bash" ] && source "$HOME/.orbstack/shell/init.bash"

# Focus the remote field, then run vncpaste to type the clipboard (or piped text).
vncpaste() {
  local text
  if [ -t 0 ]; then
    text=$(pbpaste) || return
  else
    text=$(cat) || return
  fi
  osascript - "$text" <<'APPLESCRIPT'
on run argv
  tell application "Screen Sharing" to activate
  delay 1
  tell application "System Events" to keystroke (item 1 of argv)
end run
APPLESCRIPT
}

# --- fzf_bash_history ---
HISTFILE=~/.bash_history
HISTSIZE=100000
HISTFILESIZE=100000
HISTCONTROL=ignoreboth
shopt -s histappend

__dotgen_history_sync() {
  local status=$?
  history -a
  history -n
  return "$status"
}
case ";${PROMPT_COMMAND:-};" in
  *";__dotgen_history_sync;"*|*"; __dotgen_history_sync;"*) ;;
  *) PROMPT_COMMAND="__dotgen_history_sync${PROMPT_COMMAND:+;${PROMPT_COMMAND}}" ;;
esac

if [ "${__DOTGEN_FZF_BASH_INITIALIZED:-0}" != 1 ]; then
  if bin_exists fzf; then
    case " ${FZF_CTRL_R_OPTS-} " in
      *" --no-sort "*) ;;
      *) FZF_CTRL_R_OPTS="${FZF_CTRL_R_OPTS:+${FZF_CTRL_R_OPTS} }--no-sort" ;;
    esac
    export FZF_CTRL_R_OPTS
    if __dotgen_fzf_bash_init="$(fzf --bash)" && eval "$__dotgen_fzf_bash_init"; then
      __DOTGEN_FZF_BASH_INITIALIZED=1
    elif [ "${__DOTGEN_FZF_BASH_WARNED:-0}" != 1 ]; then
      printf 'warning: fzf Bash integration failed; using native Bash history search\n' >&2
      __DOTGEN_FZF_BASH_WARNED=1
    fi
    unset __dotgen_fzf_bash_init
  elif [ "${__DOTGEN_FZF_BASH_WARNED:-0}" != 1 ]; then
    printf 'warning: fzf is unavailable; using native Bash history search\n' >&2
    __DOTGEN_FZF_BASH_WARNED=1
  fi
fi

# --- herdr ---
export BUN_INSTALL="$HOME/.bun"
export PATH="$BUN_INSTALL/bin:$PATH"

# --- helix ---
export EDITOR=hx
export VISUAL=hx

# --- starship ---
if bin_exists starship; then
  eval "$(starship init bash)"
fi

# --- zoxide ---
if bin_exists zoxide; then
  eval "$(zoxide init bash)"
fi

# --- kubectl ---
[ -d "$HOME/.kube" ] && export KUBECONFIG="$HOME/.kube/config"
if bin_exists kubectl; then
  source <(kubectl completion bash)
fi
if bin_exists helm; then
  source <(helm completion bash)
fi
if bin_exists kubie; then
  source <(kubie generate-completion)
fi
if bin_exists kind; then
  source <(kind completion bash)
fi

# --- uv ---
[ -f "$HOME/.local/bin/env" ] && source "$HOME/.local/bin/env"

# --- rust ---
[ -f "$HOME/.cargo/env" ] && source "$HOME/.cargo/env"

# --- zig ---
export PATH="$HOME/.local/share/zig:$PATH"

# --- node_fnm ---
export PATH="$HOME/.local/share/fnm:$PATH"
if bin_exists fnm; then
  eval "$(fnm env --use-on-cd --shell bash)"
fi

# --- postgres ---
export PATH="/opt/homebrew/opt/postgresql@18/bin:$PATH"

# --- go_lang ---
export GOPATH="${GOPATH:-$HOME/go}"
export GOROOT="$HOME/.local/share/go"
export PATH="$GOROOT/bin:$GOPATH/bin:$PATH"

# --- gcloud ---
for _f in \
  "/opt/homebrew/share/google-cloud-sdk/path.bash.inc" \
  "/opt/homebrew/share/google-cloud-sdk/completion.bash.inc" \
  "/usr/lib/google-cloud-sdk/path.bash.inc" \
  "/usr/lib/google-cloud-sdk/completion.bash.inc"; do
  [ -f "$_f" ] && source "$_f"
done
unset _f

# --- aws ---
if bin_exists aws_completer; then
  complete -C "$(command -v aws_completer)" aws
fi

# --- java ---
JAVA_HOME="$(brew --prefix openjdk@25)/libexec/openjdk.jdk/Contents/Home"
export JAVA_HOME
export PATH="$JAVA_HOME/bin:$PATH"

PATH="$HOME/bin:${PATH//":$HOME/bin:"/:}"
export PATH
