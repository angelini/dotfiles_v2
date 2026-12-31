#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1-}" in
  deploy) ;;
  -h|--help|help)
    printf 'usage: %s deploy\n' "$0"
    printf '  deploy apply changes (overwrites configs)\n'
    exit 0 ;;
  "")
    printf 'usage: %s deploy\n' "$0" >&2; exit 2 ;;
  *)
    printf 'unknown mode: %s\nusage: %s deploy\n' "${1-}" "$0" >&2; exit 2 ;;
esac
source "$DIR/os_shim.sh"
if [ "$(id -u)" -eq 0 ]; then
  error "deploy must run as a regular user, not root"
  exit 2
fi
if ! bin_exists sudo; then
  error "deploy requires sudo"
  exit 2
fi
deployment_preflight
if ! sudo -v; then
  error "unable to authenticate with sudo"
  exit 2
fi
bin_exists envsubst || install_package gettext
if [ ! -r "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env" ]; then
  error "deploy requires ${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env"
  error "copy from: $DIR/config/dotgen/secrets.env.template"
  exit 2
fi
upgrade_packages

# --- bash_base ---
component_begin "bash_base"
if (
  set -e
  if [ "$(detect_os)" = macos ]; then
    install_package bash
    if ! grep -q "/opt/homebrew/bin/bash" /etc/shells; then
      log "adding homebrew bash to /etc/shells"
      echo "/opt/homebrew/bin/bash" | sudo tee -a /etc/shells >/dev/null
    fi
    if [ "$SHELL" != "/opt/homebrew/bin/bash" ]; then
      log "changing shell to homebrew bash"
      sudo chsh -s /opt/homebrew/bin/bash "$(whoami)"
    fi
  fi
); then
  component_end "bash_base" 0
else
  _rc=$?; component_end "bash_base" "$_rc"; exit "$_rc"
fi

# --- core_utils ---
component_begin "core_utils"
if (
  set -e
  install_packages coreutils git git-delta just jq fzf ripgrep rclone fd eza bat tree vim htop btop cloc gnupg bash-completion protobuf
  _install_yq() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=amd64; checksum=3a812fce205a4d67014fb71b7fa297092210e580df3d8f52dddc2cf3a599c22b ;;
      aarch64|arm64) arch=arm64; checksum=fee511a181bd8b3e6b7da98842b41973bfac8cd3bcd341ed29a584620b5b2844 ;;
      *) error "unsupported arch for yq: $(detect_arch)"; return 1 ;;
    esac
    download_bin_sha256 yq "https://github.com/mikefarah/yq/releases/download/v4.54.1/yq_darwin_${arch}" "$checksum" "v4.54.1" --version
  }
  _install_yq
  _install_ast_grep() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=x86_64; checksum=ac58607739258f84bcfa3ca1dac5cfff91f264135a9ade70893f4d2bae826ff3 ;;
      aarch64|arm64) arch=aarch64; checksum=84f40ecf1732d4c3adf62a1a5e4b4d02f825f05cf82acdfcd71a85e7100fea2c ;;
      *) error "unsupported arch for ast-grep: $(detect_arch)"; return 1 ;;
    esac
    download_zip_bin_sha256 ast-grep "https://github.com/ast-grep/ast-grep/releases/download/0.51.4/app-${arch}-apple-darwin.zip" "$checksum" ast-grep "0.51.4" --version
  }
  _install_ast_grep
); then
  component_end "core_utils" 0
else
  _rc=$?; component_end "core_utils" "$_rc"; exit "$_rc"
fi

# --- fzf_bash_history ---
component_begin "fzf_bash_history"
if (
  set -e
  history_file="$HOME/.bash_history"
  if [ -L "$history_file" ] || { [ -e "$history_file" ] && [ ! -f "$history_file" ]; }; then
    error "unsafe Bash history path (expected a regular non-symlink file): $history_file"
    exit 1
  fi
  if [ ! -e "$history_file" ]; then
    if ! (umask 077; set -o noclobber; : > "$history_file") 2>/dev/null; then
      error "unable to create Bash history file safely: $history_file"
      exit 1
    fi
  fi
  if [ -L "$history_file" ] || [ ! -f "$history_file" ]; then
    error "unsafe Bash history path (expected a regular non-symlink file): $history_file"
    exit 1
  fi
  if ! chmod 0600 "$history_file"; then
    error "unable to secure Bash history file: $history_file"
    exit 1
  fi
); then
  component_end "fzf_bash_history" 0
else
  _rc=$?; component_end "fzf_bash_history" "$_rc"; exit "$_rc"
fi

# --- herdr ---
component_begin "herdr"
if (
  set -e
  _install_herdr() {
    local arch bun_path checksum plugin_json remote_bin
    install_package unzip
    if [ ! -x "$HOME/.bun/bin/bun" ]; then
      BUN_INSTALL="$HOME/.bun" install_script bun "https://bun.com/install"
    fi
    if [ -x "$HOME/.bun/bin/bun" ]; then
      bun_path="$HOME/.bun/bin"
    elif bin_exists bun; then
      bun_path="$(dirname "$(command -v bun)")"
    else
      error "Bun installer completed; bun unavailable"
      return 1
    fi
    case "$(detect_arch)" in
      x86_64) arch=x86_64; checksum=ab50262c8190cd7aa9056d249d255c08c328c3e8716de9cfa29db4f131b8e2c1 ;;
      aarch64|arm64) arch=aarch64; checksum=a5d4f4d504d8b309c91f811050559300faba31258425f53c50852fc96f6ae574 ;;
      *) error "unsupported arch for Herdr: $(detect_arch)"; return 1 ;;
    esac
    download_bin_sha256 herdr "https://github.com/herdrdev/herdr/releases/download/v0.8.2/herdr-macos-${arch}" "$checksum" "0.8.2" --version
    ensure_dir "$HOME/.local/bin"
    remote_bin="$HOME/.local/bin/herdr"
    if [ -d "$remote_bin" ] || { [ -e "$remote_bin" ] && [ ! -f "$remote_bin" ] && [ ! -L "$remote_bin" ]; }; then
      error "unsafe Herdr remote binary destination: $remote_bin"
      return 1
    fi
    link_file "$HOME/bin/herdr" "$remote_bin"
    if [ ! -f "$remote_bin" ] || [ ! -x "$remote_bin" ]; then
      error "failed to publish Herdr remote binary: $remote_bin"
      return 1
    fi
    install_config "$DIR/config/herdr/local.toml" "${XDG_CONFIG_HOME:-$HOME/.config}/herdr/local.toml"
    install_config "$DIR/config/herdr/remote.toml" "${XDG_CONFIG_HOME:-$HOME/.config}/herdr/remote.toml"
    install -m 0755 "$DIR/config/herdr/herd-local" "$HOME/.local/bin/herd-local"
    install -m 0755 "$DIR/config/herdr/herd-remote" "$HOME/.local/bin/herd-remote"
    plugin_json="$("$remote_bin" plugin list --plugin "herdr.collie" --json)"
    if ! jq -e '
      .result.plugins[]
      | select(
          .plugin_id == "herdr.collie"
          and .source.kind == "github"
          and .source.owner == "AltanS"
          and .source.repo == "collie"
        )
    ' <<<"$plugin_json" >/dev/null; then
      PATH="$bun_path:$PATH" "$remote_bin" plugin install "AltanS/collie" --yes
    fi
  }
  _install_herdr
); then
  component_end "herdr" 0
else
  _rc=$?; component_end "herdr" "$_rc"; exit "$_rc"
fi

# --- helix ---
component_begin "helix"
if (
  set -e
  install_package helix
  install_config "$DIR/config/helix/config.toml" "$HOME/.config/helix/config.toml"
); then
  component_end "helix" 0
else
  _rc=$?; component_end "helix" "$_rc"; exit "$_rc"
fi

# --- marksman ---
component_begin "marksman"
if (
  set -e
  _install_marksman() {
    local asset checksum
    case "$(detect_arch)" in
      x86_64) asset=marksman-macos; checksum=6a801c17b5ac0dba69787c5282b3b3bd416e66c96253fae098d311c6bbd1833b ;;
      aarch64|arm64) asset=marksman-macos; checksum=6a801c17b5ac0dba69787c5282b3b3bd416e66c96253fae098d311c6bbd1833b ;;
      *) error "unsupported arch for Marksman: $(detect_arch)"; return 1 ;;
    esac
    download_bin_sha256 marksman "https://github.com/artempyanykh/marksman/releases/download/2026-02-08/${asset}" "$checksum" "2026-02-08" --version
  }
  _install_marksman
); then
  component_end "marksman" 0
else
  _rc=$?; component_end "marksman" "$_rc"; exit "$_rc"
fi

# --- starship ---
component_begin "starship"
if (
  set -e
  ensure_dir "$HOME/.local/bin"
  install_script starship https://starship.rs/install.sh -y -b "$HOME/.local/bin"
  install_config "$DIR/config/starship/starship.toml" "${XDG_CONFIG_HOME:-$HOME/.config}/starship.toml"
); then
  component_end "starship" 0
else
  _rc=$?; component_end "starship" "$_rc"; exit "$_rc"
fi

# --- shellcheck ---
component_begin "shellcheck"
if (
  set -e
  install_package shellcheck
); then
  component_end "shellcheck" 0
else
  _rc=$?; component_end "shellcheck" "$_rc"; exit "$_rc"
fi

# --- zoxide ---
component_begin "zoxide"
if (
  set -e
  install_package zoxide
); then
  component_end "zoxide" 0
else
  _rc=$?; component_end "zoxide" "$_rc"; exit "$_rc"
fi

# --- kubectl ---
component_begin "kubectl"
if (
  set -e
  install_packages kubectl kubectl-cnpg helm k9s kubectx kubie kind k0sproject/tap/k0sctl talosctl argocd kubelogin qjoly/tap/talosctl-oidc
); then
  component_end "kubectl" 0
else
  _rc=$?; component_end "kubectl" "$_rc"; exit "$_rc"
fi

# --- uv ---
component_begin "uv"
if (
  set -e
  install_script uv https://astral.sh/uv/install.sh
); then
  component_end "uv" 0
else
  _rc=$?; component_end "uv" "$_rc"; exit "$_rc"
fi

# --- python_tools ---
component_begin "python_tools"
if (
  set -e
  if ! python3 -c 'import yaml' >/dev/null 2>&1; then
    # Homebrew's externally managed Python rejects pip install --user.
    python_user_site="$(python3 -m site --user-site)"
    python3 -m pip install --target "$python_user_site" PyYAML
  fi
  python3 -c 'import yaml'
  uv_bin="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"
  if [ ! -x "$uv_bin" ]; then
    error "python_tools: uv not found"
    exit 1
  fi
  "$uv_bin" tool install python-lsp-server
  "$uv_bin" tool install ruff
  "$uv_bin" tool install pyflakes
); then
  component_end "python_tools" 0
else
  _rc=$?; component_end "python_tools" "$_rc"; exit "$_rc"
fi

# --- gh ---
component_begin "gh"
if (
  set -e
  install_package gh
  install_config "$DIR/config/gh/config.yml" "$HOME/.config/gh/config.yml"
  gh extension install github/gh-stack
); then
  component_end "gh" 0
else
  _rc=$?; component_end "gh" "$_rc"; exit "$_rc"
fi

# --- git_signing ---
component_begin "git_signing"
if (
  set -e
  ensure_dir "$HOME/.ssh"
  chmod 700 "$HOME/.ssh"
  if [ ! -f "$HOME/.ssh/id_signing" ]; then
    ssh-keygen -t ed25519 -a 100 -N "" \
      -C "$(detect_os)-$(hostname)-signing" \
      -f "$HOME/.ssh/id_signing"
  fi
  if bin_exists gh && gh auth status >/dev/null 2>&1; then
    _sig_key="$(awk '{print $2}' "$HOME/.ssh/id_signing.pub")"
    if ! gh ssh-key list 2>/dev/null | grep -F "$_sig_key" >/dev/null; then
      gh ssh-key add "$HOME/.ssh/id_signing.pub" \
        --type signing \
        --title "$(detect_os)-$(hostname)-signing"
    fi
    unset _sig_key
  else
    log "gh not authed; after 'gh auth login' run: gh ssh-key add ~/.ssh/id_signing.pub --type signing"
  fi
); then
  component_end "git_signing" 0
else
  _rc=$?; component_end "git_signing" "$_rc"; exit "$_rc"
fi

# --- rust ---
component_begin "rust"
if (
  set -e
  install_script rustup https://sh.rustup.rs -y --default-toolchain stable
  [ -f "$HOME/.cargo/env" ] && source "$HOME/.cargo/env"
  rustup target add wasm32-wasip2
  rustup component add rust-analyzer
); then
  component_end "rust" 0
else
  _rc=$?; component_end "rust" "$_rc"; exit "$_rc"
fi

# --- taplo ---
component_begin "taplo"
if (
  set -e
  _install_taplo() (
    local arch checksum installed tmp actual
    case "$(detect_arch)" in
      x86_64) arch=x86_64; checksum=9fd7a2872ea154df61a2c7e9ca69fc19ac08e29f2e2dc2f866e299bdc789c1a1 ;;
      aarch64|arm64) arch=aarch64; checksum=13cd257c1cadb003b40daf82b3fb1451e012e2463b760bdd33df07a07970c604 ;;
      *) error "unsupported arch for Taplo: $(detect_arch)"; exit 1 ;;
    esac
    installed="$HOME/bin/taplo"
    if [ -e "$installed" ] || [ -L "$installed" ]; then
      if [ ! -f "$installed" ] || [ -L "$installed" ]; then
        error "unsafe Taplo binary destination: $installed"
        exit 1
      fi
    fi
    if [ -x "$installed" ] && [ "$(sha256_file "$installed")" = "$checksum" ] && bin_version_matches "$installed" "0.10.0" --version; then
      exit 0
    fi
    ensure_dir "$HOME/bin"
    tmp="$(mktemp "$HOME/bin/.taplo.XXXXXX")"
    trap 'rm -f -- "$tmp"' EXIT
    curl -fsSL "https://github.com/tamasfe/taplo/releases/download/0.10.0/taplo-darwin-${arch}.gz" | gzip -dc > "$tmp"
    actual="$(sha256_file "$tmp")"
    if [ "$actual" != "$checksum" ]; then
      error "checksum mismatch for Taplo"
      exit 1
    fi
    chmod 0755 "$tmp"
    if ! bin_version_matches "$tmp" "0.10.0" --version; then
      error "version mismatch for Taplo"
      exit 1
    fi
    mv -f -- "$tmp" "$installed"
    tmp=""
  )
  _install_taplo
); then
  component_end "taplo" 0
else
  _rc=$?; component_end "taplo" "$_rc"; exit "$_rc"
fi

# --- terraform ---
component_begin "terraform"
if (
  set -e
  add_repo tap hashicorp/tap
  install_package hashicorp/tap/terraform
  install_package terragrunt
); then
  component_end "terraform" 0
else
  _rc=$?; component_end "terraform" "$_rc"; exit "$_rc"
fi

# --- zig ---
component_begin "zig"
if (
  set -e
  _install_zig() (
    local arch checksum zig_dir parent stage archive actual
    case "$(detect_arch)" in
      x86_64) arch=x86_64; checksum=9af07b20319fbd0c92ee46ad23e81d6a782b1aaea2cfb8dcbff35f1d2c7ddbb7 ;;
      aarch64|arm64) arch=aarch64; checksum=75f1bc7a1e9852f17ec9a0c1895f767c4ec56d46bc8a834920eece1d0359dd8d ;;
      *) error "unsupported arch for Zig: $(detect_arch)"; exit 1 ;;
    esac
    zig_dir="$HOME/.local/share/zig"
    if [ -e "$zig_dir" ] || [ -L "$zig_dir" ]; then
      if [ ! -d "$zig_dir" ] || [ -L "$zig_dir" ]; then
        error "unsafe Zig installation destination: $zig_dir"
        exit 1
      fi
    fi
    if [ -x "$zig_dir/zig" ] && [ "$("$zig_dir/zig" version)" = "0.17.1" ]; then
      exit 0
    fi
    parent="$HOME/.local/share"
    ensure_dir "$parent"
    stage="$(mktemp -d "$parent/.zig.XXXXXX")"
    archive="$(mktemp "$parent/.zig-archive.XXXXXX")"
    trap 'rm -rf -- "$stage"; rm -f -- "$archive"' EXIT
    curl -fsSL "https://ziglang.org/download/0.17.1/zig-${arch}-macos-0.17.1.tar.xz" -o "$archive"
    actual="$(sha256_file "$archive")"
    if [ "$actual" != "$checksum" ]; then
      error "checksum mismatch for Zig"
      exit 1
    fi
    tar -xJf "$archive" -C "$stage" --strip-components=1
    if [ ! -x "$stage/zig" ] || [ "$("$stage/zig" version)" != "0.17.1" ]; then
      error "version mismatch for Zig"
      exit 1
    fi
    rm -rf -- "$zig_dir"
    mv -- "$stage" "$zig_dir"
    stage=""
  )
  _install_zig
); then
  component_end "zig" 0
else
  _rc=$?; component_end "zig" "$_rc"; exit "$_rc"
fi

# --- node_fnm ---
component_begin "node_fnm"
if (
  set -e
  install_package unzip
  install_script fnm https://fnm.vercel.app/install --skip-shell --force-install --install-dir "$HOME/.local/share/fnm"
  fnm_bin="$(command -v fnm 2>/dev/null || true)"
  if [ -z "$fnm_bin" ]; then
    fnm_bin="$HOME/.local/share/fnm/fnm"
  fi
  if [ ! -x "$fnm_bin" ]; then
    error "fnm installer completed; fnm unavailable"
    exit 1
  fi
  eval "$("$fnm_bin" env --shell bash)"
  "$fnm_bin" install --lts --use
  "$fnm_bin" default lts-latest
  if ! bin_exists corepack; then
    install_npm_global corepack
  fi
  corepack enable yarn
  corepack install --global yarn@stable
); then
  component_end "node_fnm" 0
else
  _rc=$?; component_end "node_fnm" "$_rc"; exit "$_rc"
fi

# --- claude_code ---
component_begin "claude_code"
if (
  set -e
  export PATH="$HOME/.local/bin:$PATH"
  install_script claude https://claude.ai/install.sh
  install_config_dir "$DIR/config/claude" "$HOME/.claude" "claude" "settings.json"
  install_json_patch "$DIR/config/managed-settings/claude.json" "$HOME/.claude/settings.json" 0600
  install_npm_global --prefix "$HOME/.local" pyright typescript-language-server typescript
  if ! claude plugin marketplace list --json | jq -e 'any(.[]; .name == "claude-plugins-official")' >/dev/null; then
    claude plugin marketplace add anthropics/claude-plugins-official
  fi
  for plugin in gopls-lsp pyright-lsp typescript-lsp; do
    claude plugin install "$plugin@claude-plugins-official" --scope user
    if jq -e --arg plugin "$plugin@claude-plugins-official" '.enabledPlugins[$plugin] == false' "$HOME/.claude/settings.json" >/dev/null; then
      claude plugin enable "$plugin@claude-plugins-official" --scope user
    fi
  done
  if [ -f "$HOME/.claude.json" ] && jq -e '.mcpServers.serena // empty' "$HOME/.claude.json" >/dev/null; then
    claude mcp remove serena -s user
  fi
); then
  component_end "claude_code" 0
else
  _rc=$?; component_end "claude_code" "$_rc"; exit "$_rc"
fi

# --- codex ---
component_begin "codex"
if (
  set -e
  _install_serena() {
    local uv_bin
    uv_bin="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"
    if [ ! -x "$uv_bin" ]; then
      error "_install_serena: uv not found"
      return 1
    fi
    "$uv_bin" tool install --python 3.13 --upgrade --refresh-package serena-agent --from https://github.com/oraios/serena/archive/refs/heads/main.tar.gz serena-agent
    local serena_home="${SERENA_HOME:-$HOME/.serena}"
    if [ ! -f "$serena_home/serena_config.yml" ]; then
      serena init
    fi
    install_config "$DIR/config/serena/serena-symbols.yml" "$serena_home/contexts/dotgen-symbols.yml"
    "$uv_bin" run --no-project --python 3.13 --with ruamel.yaml==0.18.14 python "$DIR/config/serena/configure_serena.py"
  }
  _install_serena
  install_npm_global @openai/codex
  install_config "$DIR/config/codex/AGENTS.md" "${CODEX_HOME:-$HOME/.codex}/AGENTS.md"
  install_config_dir "$DIR/config/codex/skills" "$HOME/.agents/skills" "codex-skills"
  uv run --no-project --python 3.12 --with tomlkit==0.15.3 python "$DIR/config/codex/merge-settings.py" "$DIR/config/managed-settings/codex.json" "${CODEX_HOME:-$HOME/.codex}/config.toml"
); then
  component_end "codex" 0
else
  _rc=$?; component_end "codex" "$_rc"; exit "$_rc"
fi

# --- steps ---
component_begin "steps"
if (
  set -e
  uv_bin="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"
  if [ ! -x "$uv_bin" ]; then
    error "steps: uv not found"
    exit 1
  fi
  if ! bin_exists npm; then
    fnm_bin="$HOME/.local/share/fnm/fnm"
    if [ -x "$fnm_bin" ]; then
      eval "$("$fnm_bin" env --shell bash)"
    fi
  fi
  if ! bin_exists npm; then
    error "steps: npm unavailable; node_fnm must run before Steps installation"
    exit 1
  fi
  install_config_dir "$DIR/config/steps" "$HOME/.local/share/steps" "steps"
  (
    cd "$HOME/.local/share/steps"
    npm ci --omit=dev --ignore-scripts --no-audit --no-fund
  )
  "$uv_bin" tool install --reinstall "$HOME/.local/share/steps"
); then
  component_end "steps" 0
else
  _rc=$?; component_end "steps" "$_rc"; exit "$_rc"
fi

# --- pi_agent ---
component_begin "pi_agent"
if (
  set -e
  install_npm_global @earendil-works/pi-server @earendil-works/pi-client typescript typescript-language-server
  pi_installer_url=https://pi.dev/install.sh
  ensure_dir "$HOME/.pi/agent"
  ensure_dir "$HOME/.config/pi/sandbox"
  ensure_dir "$HOME/.local/bin"

  legacy_pi_launcher="$HOME/.local/bin/pi"
  legacy_pi_signature="pi_bin=\"\$node_bin/pi\""
  if [ -f "$legacy_pi_launcher" ] && [ ! -L "$legacy_pi_launcher" ] \
    && grep -Fq "$legacy_pi_signature" "$legacy_pi_launcher" \
    && grep -Fq "fnm default node installation not found" "$legacy_pi_launcher"; then
    rm -f -- "$legacy_pi_launcher"
  fi

  pi_installer="$(mktemp)"
  trap 'rm -f -- "$pi_installer"' EXIT
  curl -fsSL "$pi_installer_url" -o "$pi_installer"
  node -e '
  const { spawnSync } = require("node:child_process");
  const env = { ...process.env, PATH: process.env.HOME + "/.local/bin:" + process.env.PATH };
  const result = spawnSync("/bin/sh", [process.argv[1]], {
    detached: true,
    env,
    stdio: ["ignore", "inherit", "inherit"],
  });
  if (result.error) {
    console.error(result.error.message);
    process.exit(1);
  }
  if (result.signal) {
    console.error("Pi installer terminated by " + result.signal);
    process.exit(1);
  }
  process.exit(result.status ?? 1);
  ' "$pi_installer"
  rm -f -- "$pi_installer"
  trap - EXIT
  [ -x "$HOME/.local/bin/pi" ] || { error "managed Pi installer did not create ~/.local/bin/pi"; exit 1; }
  [ -f "$HOME/.pi/agent/install/managed-install.json" ] || { error "managed Pi installer did not create its installation marker"; exit 1; }

  install_config_dir "$DIR/config/pi/agent" "$HOME/.pi/agent" "pi-agent" "settings.json"
  install_json_patch "$DIR/config/managed-settings/pi.json" "$HOME/.pi/agent/settings.json" 0600
  install_config "$DIR/config/pi/sandbox/pi-macos.sb" "$HOME/.config/pi/sandbox/pi-macos.sb"
  install -m 0755 "$DIR/config/pi/sandbox/pi-sandbox.sh" "$HOME/.local/bin/pi-sandbox"

  install_config_dir "$DIR/config/pi-angelini" "$HOME/repos/pi-angelini"

  "$HOME/.local/bin/pi" update --extensions

  "$HOME/.local/bin/herdr" integration install pi
); then
  component_end "pi_agent" 0
else
  _rc=$?; component_end "pi_agent" "$_rc"; exit "$_rc"
fi

# --- agent_integrations ---
component_begin "agent_integrations"
if (
  set -e
  if command -v kenn >/dev/null 2>&1; then
    kenn setup agents claude-code codex --hooks || exit $?
  else
    log "Skipping Kenn agent integrations (kenn is not installed)"
  fi
  if command -v rex >/dev/null 2>&1; then
    rex skill setup --agent claude --agent codex --agent pi || exit $?
  else
    log "Skipping Rex agent integrations (rex is not installed)"
  fi
); then
  component_end "agent_integrations" 0
else
  _rc=$?; component_end "agent_integrations" "$_rc"; exit "$_rc"
fi

# --- postgres ---
component_begin "postgres"
if (
  set -e
  install_package postgresql@18
); then
  component_end "postgres" 0
else
  _rc=$?; component_end "postgres" "$_rc"; exit "$_rc"
fi

# --- go_lang ---
component_begin "go_lang"
if (
  set -e
  GO_VERSION="1.27.3"
  GO_DIR="$HOME/.local/share/go"
  if [ ! -d "$GO_DIR" ] || [ ! -x "$GO_DIR/bin/go" ] || [ "$("$GO_DIR/bin/go" version | awk '{print $3}')" != "go$GO_VERSION" ]; then
    log "installing go $GO_VERSION..."
    rm -rf "$GO_DIR"
    ARCH="$(detect_arch)"
    case "$ARCH" in
      x86_64) GO_ARCH="amd64" ;;
      arm64|aarch64) GO_ARCH="arm64" ;;
      *) error "unsupported arch: $ARCH"; return 1 ;;
    esac
    OS_NAME="$(uname -s | tr '[:upper:]' '[:lower:]')"
    download_tar "$GO_DIR" "https://go.dev/dl/go${GO_VERSION}.${OS_NAME}-${GO_ARCH}.tar.gz" 1
  fi

  "$GO_DIR/bin/go" env -w GOTOOLCHAIN="go${GO_VERSION}+auto"

  GOPATH="${GOPATH:-$HOME/go}"

  if ! command -v gopls >/dev/null 2>&1 && [ ! -x "$GOPATH/bin/gopls" ]; then
    log "installing gopls..."
    env GOPATH="$GOPATH" "$GO_DIR/bin/go" install golang.org/x/tools/gopls@latest
  fi
); then
  component_end "go_lang" 0
else
  _rc=$?; component_end "go_lang" "$_rc"; exit "$_rc"
fi

# --- gcloud ---
component_begin "gcloud"
if (
  set -e
  install_cask google-cloud-sdk
); then
  component_end "gcloud" 0
else
  _rc=$?; component_end "gcloud" "$_rc"; exit "$_rc"
fi

# --- aws ---
component_begin "aws"
if (
  set -e
  install_package awscli
  install_config "$DIR/config/aws/config" "$HOME/.aws/config"
); then
  component_end "aws" 0
else
  _rc=$?; component_end "aws" "$_rc"; exit "$_rc"
fi

# --- doppler ---
component_begin "doppler"
if (
  set -e
  install_package gnupg
  if ! brew list --formula --versions doppler >/dev/null 2>&1; then
    brew install --formula homebrew/core/doppler
  fi
); then
  component_end "doppler" 0
else
  _rc=$?; component_end "doppler" "$_rc"; exit "$_rc"
fi

# --- atlas ---
component_begin "atlas"
if (
  set -e
  _install_atlas() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=amd64; checksum=c8cbc5437db05405e9cd710dfa10bc9d392bfb67aaa160614fdd89a97054bac4 ;;
      aarch64|arm64) arch=arm64; checksum=98fee6838472a9d2f90f91453449dae9a5acfdc12c36afefae67625fbf3f10fd ;;
      *) error "unsupported arch for atlas: $(detect_arch)"; return 1 ;;
    esac
    download_bin_sha256 atlas "https://release.ariga.io/atlas/atlas-darwin-${arch}-v0.36.0" "$checksum" "v0.36.0" version
  }
  _install_atlas
); then
  component_end "atlas" 0
else
  _rc=$?; component_end "atlas" "$_rc"; exit "$_rc"
fi

# --- stripe ---
component_begin "stripe"
if (
  set -e
  install_package stripe-cli
); then
  component_end "stripe" 0
else
  _rc=$?; component_end "stripe" "$_rc"; exit "$_rc"
fi

# --- crane ---
component_begin "crane"
if (
  set -e
  install_package crane
); then
  component_end "crane" 0
else
  _rc=$?; component_end "crane" "$_rc"; exit "$_rc"
fi

# --- sshpass ---
component_begin "sshpass"
if (
  set -e
  install_package sshpass
); then
  component_end "sshpass" 0
else
  _rc=$?; component_end "sshpass" "$_rc"; exit "$_rc"
fi

# --- ipmitool ---
component_begin "ipmitool"
if (
  set -e
  install_package ipmitool
); then
  component_end "ipmitool" 0
else
  _rc=$?; component_end "ipmitool" "$_rc"; exit "$_rc"
fi

# --- java ---
component_begin "java"
if (
  set -e
  install_package openjdk@25
); then
  component_end "java" 0
else
  _rc=$?; component_end "java" "$_rc"; exit "$_rc"
fi

# --- fonts ---
component_begin "fonts"
if (
  set -e
  if [ ! -f "$HOME/Library/Fonts/Ubuntu-Regular.ttf" ]; then
    install_cask font-ubuntu
  fi
  if [ ! -f "$HOME/Library/Fonts/UbuntuMonoNerdFont-Regular.ttf" ]; then
    install_cask font-ubuntu-mono-nerd-font
  fi
); then
  component_end "fonts" 0
else
  _rc=$?; component_end "fonts" "$_rc"; exit "$_rc"
fi

# --- xcbeautify ---
component_begin "xcbeautify"
if (
  set -e
  install_package xcbeautify
); then
  component_end "xcbeautify" 0
else
  _rc=$?; component_end "xcbeautify" "$_rc"; exit "$_rc"
fi

# --- ghostty ---
component_begin "ghostty"
if (
  set -e
  install_cask ghostty
  install_config "$DIR/config/ghostty/config" "$HOME/Library/Application Support/com.mitchellh.ghostty/config"
); then
  component_end "ghostty" 0
else
  _rc=$?; component_end "ghostty" "$_rc"; exit "$_rc"
fi

# --- zed ---
component_begin "zed"
if (
  set -e
  install_cask zed
  install_config "$DIR/config/zed/settings.json" "$HOME/.config/zed/settings.json"
  install_config "$DIR/config/zed/keymap.json" "$HOME/.config/zed/keymap.json"
); then
  component_end "zed" 0
else
  _rc=$?; component_end "zed" "$_rc"; exit "$_rc"
fi

# --- orbstack ---
component_begin "orbstack"
if (
  set -e
  install_cask orbstack
); then
  component_end "orbstack" 0
else
  _rc=$?; component_end "orbstack" "$_rc"; exit "$_rc"
fi

# --- zed_host_bridge ---
component_begin "zed_host_bridge"
if (
  set -e
  \
  load_secrets
  zed_bridge_ssh_host=${ZED_HOST_BRIDGE_SSH_HOST:-}
  if [ "${#zed_bridge_ssh_host}" -gt 255 ] || ! [[ "$zed_bridge_ssh_host" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]]; then
    error "ZED_HOST_BRIDGE_SSH_HOST must be an exact SSH alias containing only ASCII letters, digits, dots, and hyphens"
    exit 1
  fi
  \
  _zed_bridge_assert_dir() {
    local directory=$1 parent
    parent="$(dirname "$directory")"
    if [ -L "$directory" ] || { [ -e "$directory" ] && [ ! -d "$directory" ]; }; then
      error "unsafe Zed host bridge directory: $directory"
      return 1
    fi
    if [ ! -e "$directory" ]; then
      if [ ! -d "$parent" ] || [ -L "$parent" ]; then
        error "unsafe Zed host bridge parent directory: $parent"
        return 1
      fi
      mkdir -- "$directory"
    fi
    if [ ! -O "$directory" ]; then
      error "Zed host bridge directory is not owned by the current user: $directory"
      return 1
    fi
  }

  _zed_bridge_safe_dir() {
    local directory=$1 mode=$2
    _zed_bridge_assert_dir "$directory"
    chmod "$mode" "$directory"
  }

  _zed_bridge_install_file() {
    local source=$1 destination=$2 mode=$3 parent staging
    parent="$(dirname "$destination")"
    _zed_bridge_assert_dir "$parent"
    if [ -L "$destination" ] || { [ -e "$destination" ] && { [ ! -f "$destination" ] || [ ! -O "$destination" ]; }; }; then
      error "unsafe Zed host bridge destination: $destination"
      return 1
    fi
    staging="$(mktemp "$parent/.dotgen-zed-host-bridge.XXXXXX")"
    if ! install -m "$mode" "$source" "$staging"; then
      rm -f -- "$staging"
      return 1
    fi
    if [ -L "$destination" ] || { [ -e "$destination" ] && { [ ! -f "$destination" ] || [ ! -O "$destination" ]; }; }; then
      rm -f -- "$staging"
      error "unsafe Zed host bridge destination: $destination"
      return 1
    fi
    mv -f -- "$staging" "$destination"
  }

  _zed_bridge_assert_dir "$HOME"
  _zed_bridge_assert_dir "$HOME/.local"
  _zed_bridge_assert_dir "$HOME/.local/libexec"
  _zed_bridge_safe_dir "$HOME/.local/libexec/dotgen" 0700
  _zed_bridge_install_file "$DIR/config/zed-host-bridge/bridge.mjs" "$HOME/.local/libexec/dotgen/zed-host-bridge.mjs" 0644
  \
  _zed_bridge_install_file "$DIR/config/zed-host-bridge/serve" "$HOME/.local/libexec/dotgen/zed-host-bridge-serve" 0755
  _zed_bridge_assert_dir "${XDG_CONFIG_HOME:-$HOME/.config}"
  _zed_bridge_safe_dir "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen" 0700
  receiver_config="${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/zed-host-bridge.json"
  if [ -L "$receiver_config" ] || { [ -e "$receiver_config" ] && { [ ! -f "$receiver_config" ] || [ ! -O "$receiver_config" ]; }; }; then
    error "unsafe Zed host bridge destination: $receiver_config"
    exit 1
  fi
  install_config_template "$DIR/config/zed-host-bridge/config.json.template" "$receiver_config" 'ZED_HOST_BRIDGE_SSH_HOST' 0600

  _zed_bridge_assert_dir "$HOME/Library"
  _zed_bridge_assert_dir "$HOME/Library/Caches"
  _zed_bridge_assert_dir "$HOME/Library/Logs"
  _zed_bridge_safe_dir "$HOME/Library/Caches/dotgen" 0700
  _zed_bridge_assert_dir "$HOME/Library/LaunchAgents"
  launch_agent="$HOME/Library/LaunchAgents/dev.dotgen.zed-host-bridge.plist"
  _zed_bridge_install_file "$DIR/config/zed-host-bridge/dev.dotgen.zed-host-bridge.plist" "$launch_agent" 0600
  \
  _zed_bridge_safe_dir "$HOME/.ssh" 0700
  _zed_bridge_safe_dir "$HOME/.ssh/config.d" 0700
  ssh_include="$HOME/.ssh/config.d/dotgen-zed-host-bridge.conf"
  if [ -L "$ssh_include" ] || { [ -e "$ssh_include" ] && { [ ! -f "$ssh_include" ] || [ ! -O "$ssh_include" ]; }; }; then
    error "unsafe Zed host bridge SSH include destination: $ssh_include"
    exit 1
  fi
  install_config_template "$DIR/config/zed-host-bridge/ssh.conf.template" "$ssh_include" 'ZED_HOST_BRIDGE_SSH_HOST' 0600
  chmod 0600 "$ssh_include"

  ssh_main="$HOME/.ssh/config"
  managed_include='Include ~/.ssh/config.d/dotgen-zed-host-bridge.conf'
  if [ -L "$ssh_main" ] || { [ -e "$ssh_main" ] && { [ ! -f "$ssh_main" ] || [ ! -O "$ssh_main" ]; }; }; then
    error "unsafe SSH config destination: $ssh_main"
    exit 1
  fi
  ssh_main_staging="$(mktemp "$HOME/.ssh/.dotgen-ssh-config.XXXXXX")"
  managed_node="$HOME/.local/share/fnm/aliases/default/bin/node"
  if [ ! -x "$managed_node" ]; then
    rm -f -- "$ssh_main_staging"
    error "managed Node runtime is missing: $managed_node"
    exit 1
  fi
  "$managed_node" -e '
  const fs = require("node:fs");
  const [src, dst, line] = process.argv.slice(1);
  const data = fs.existsSync(src) ? fs.readFileSync(src) : Buffer.alloc(0);
  const target = Buffer.from(line);
  const kept = [];
  let start = 0;
  for (let i = 0; i < data.length; i += 1) {
    if (data[i] === 10) {
      const body = data.subarray(start, i);
      if (!(body.length === target.length && body.equals(target))) kept.push(data.subarray(start, i + 1));
      start = i + 1;
    }
  }
  if (start < data.length) {
    const body = data.subarray(start);
    if (!(body.length === target.length && body.equals(target))) kept.push(body);
  }
  fs.writeFileSync(dst, Buffer.concat([target, Buffer.from("\n"), ...kept]), { mode: 0o600 });
  ' "$ssh_main" "$ssh_main_staging" "$managed_include"
  chmod 0600 "$ssh_main_staging"
  if [ -L "$ssh_main" ] || { [ -e "$ssh_main" ] && { [ ! -f "$ssh_main" ] || [ ! -O "$ssh_main" ]; }; }; then
    rm -f -- "$ssh_main_staging"
    error "unsafe SSH config destination: $ssh_main"
    exit 1
  fi
  mv -f -- "$ssh_main_staging" "$ssh_main"

  ssh_effective="$(ssh -G "$zed_bridge_ssh_host" 2>/dev/null)" || {
    error "invalid SSH configuration for Zed host bridge alias: $zed_bridge_ssh_host"
    exit 1
  }
  grep -Fqx 'exitonforwardfailure yes' <<< "$ssh_effective" || { error "Zed host bridge ExitOnForwardFailure setting is not effective"; exit 1; }
  grep -E '^remoteforward /home/[^/]+/\.cache/dotgen/zed-host-bridge\.sock .*/Library/Caches/dotgen/zed-host-bridge\.sock$' <<< "$ssh_effective" >/dev/null || {
    error "Zed host bridge RemoteForward setting is not effective"
    exit 1
  }


  launch_domain="gui/$(id -u)"
  launch_label="$launch_domain/dev.dotgen.zed-host-bridge"
  bridge_log="$HOME/Library/Logs/dotgen-zed-host-bridge.log"
  _zed_bridge_launch_failure() {
    error "$1"
    plutil -lint "$launch_agent" >&2 || true
    launchctl print "$launch_label" >&2 || true
    if [ -f "$bridge_log" ]; then
      printf '%s\n' "--- $bridge_log (last 50 lines) ---" >&2
      tail -n 50 "$bridge_log" >&2 || true
    else
      printf '%s\n' "Zed host bridge log does not exist yet: $bridge_log" >&2
    fi
  }
  if launchctl print "$launch_domain" >/dev/null 2>&1; then
    if launchctl print "$launch_label" >/dev/null 2>&1; then
      if ! launchctl bootout --wait "$launch_label"; then
        _zed_bridge_launch_failure "failed to unload Zed host bridge LaunchAgent"
        exit 1
      fi
    fi
    if ! launchctl bootstrap "$launch_domain" "$launch_agent"; then
      _zed_bridge_launch_failure "failed to bootstrap Zed host bridge LaunchAgent"
      exit 1
    fi
    if ! launchctl print "$launch_label" >/dev/null; then
      _zed_bridge_launch_failure "Zed host bridge LaunchAgent is unavailable after bootstrap"
      exit 1
    fi
    bridge_socket="$HOME/Library/Caches/dotgen/zed-host-bridge.sock"
    socket_ready=0
    for ((socket_attempt=0; socket_attempt<50; socket_attempt++)); do
      if [ -S "$bridge_socket" ]; then
        socket_ready=1
        break
      fi
      sleep 0.2
    done
    if [ "$socket_ready" -ne 1 ]; then
      _zed_bridge_launch_failure "Zed host bridge LaunchAgent started without creating its socket"
      exit 1
    fi
    if [ ! -O "$bridge_socket" ]; then
      _zed_bridge_launch_failure "Zed host bridge socket is not owned by the current user"
      exit 1
    fi
    chmod 0600 "$bridge_socket"
  else
    log "Zed host bridge LaunchAgent installed; activation deferred until the next GUI login"
  fi
); then
  component_end "zed_host_bridge" 0
else
  _rc=$?; component_end "zed_host_bridge" "$_rc"; exit "$_rc"
fi

# --- git_setup ---
component_begin "git_setup"
if (
  set -e
  install_config_template "$DIR/config/git/gitconfig" "$HOME/.gitconfig" 'GIT_USER_NAME GIT_USER_EMAIL'
  install_config "$DIR/config/git/gitignore_global" "$HOME/.gitignore_global"
); then
  component_end "git_setup" 0
else
  _rc=$?; component_end "git_setup" "$_rc"; exit "$_rc"
fi

# --- dotfiles_deploy ---
component_begin "dotfiles_deploy"
if (
  set -e
  install_config "$DIR/.bashrc" "$HOME/.bashrc"
  install_config "$DIR/alias.sh" "$HOME/.aliases"
  install_config "$DIR/config/bash/bash_profile" "$HOME/.bash_profile"
  private_dotfiles_installer="$HOME/repos/dotfiles-private/install.sh"
  if [ -r "$private_dotfiles_installer" ]; then
    PATH="$HOME/.local/bin:$(printenv PATH)" bash "$private_dotfiles_installer"
  fi
); then
  component_end "dotfiles_deploy" 0
else
  _rc=$?; component_end "dotfiles_deploy" "$_rc"; exit "$_rc"
fi

log "setup complete"
