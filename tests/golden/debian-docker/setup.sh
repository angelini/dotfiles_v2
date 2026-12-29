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

# --- core_utils ---
component_begin "core_utils"
if (
  set -e
  install_packages git git-delta just jq fzf ripgrep rclone fd-find eza bat tree unzip vim htop btop cloc gnupg2 bash-completion bsdmainutils protobuf-compiler
  _install_yq() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=amd64; checksum=8e34fc298390875de416e6a4afcb8cabeceb25d9aa8506c1a2f9353cf702ea5f ;;
      aarch64|arm64) arch=arm64; checksum=189088da0c6429ec5178dfaab1a114805f6cab0b61b165ab236efedf1d57a71b ;;
      *) error "unsupported arch for yq: $(detect_arch)"; return 1 ;;
    esac
    download_bin_sha256 yq "https://github.com/mikefarah/yq/releases/download/v4.54.1/yq_linux_${arch}" "$checksum" "v4.54.1" --version
  }
  _install_yq
  _install_ast_grep() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=x86_64; checksum=10a99323a6318be293dcbc3e4b796a51594153251e0731befe07d6242044b88a ;;
      aarch64|arm64) arch=aarch64; checksum=dd80e9d76ba86a3e4fe038eeaeec1d97392d29db158a69cd1dc2d5e0768d9c48 ;;
      *) error "unsupported arch for ast-grep: $(detect_arch)"; return 1 ;;
    esac
    download_zip_bin_sha256 ast-grep "https://github.com/ast-grep/ast-grep/releases/download/0.51.4/app-${arch}-unknown-linux-musl.zip" "$checksum" ast-grep "0.51.4" --version
  }
  _install_ast_grep
  if bin_exists fdfind && ! bin_exists fd; then
    link_file "$(command -v fdfind)" "$HOME/bin/fd"
  fi
  if bin_exists batcat && ! bin_exists bat; then
    link_file "$(command -v batcat)" "$HOME/bin/bat"
  fi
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

# --- helix ---
component_begin "helix"
if (
  set -e
  _install_helix_linux() {
    local tarch tmp dir
    case "$(detect_arch)" in
      x86_64) tarch=x86_64 ;;
      aarch64|arm64) tarch=aarch64 ;;
      *) error "unsupported arch for helix: $(detect_arch)"; return 1 ;;
    esac
    install_package xz-utils
    tmp="$(mktemp -d)"
    dir="helix-25.07.1-${tarch}-linux"
    curl -fsSL "https://github.com/helix-editor/helix/releases/download/25.07.1/${dir}.tar.xz" \
      | tar -xJ -C "$tmp"
    ensure_dir "$HOME/bin"
    install -m 0755 "$tmp/$dir/hx" "$HOME/bin/hx"
    ensure_dir "$HOME/.config/helix"
    rm -rf "$HOME/.config/helix/runtime"
    cp -R "$tmp/$dir/runtime" "$HOME/.config/helix/runtime"
    rm -rf "$tmp"
  }
  if ! bin_exists hx; then
    _install_helix_linux
  fi
  install_config "$DIR/config/helix/config.toml" "$HOME/.config/helix/config.toml"
); then
  component_end "helix" 0
else
  _rc=$?; component_end "helix" "$_rc"; exit "$_rc"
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
  install_package unzip
  _kube_arch() {
    case "$(detect_arch)" in
      x86_64) echo amd64 ;;
      aarch64|arm64) echo arm64 ;;
      *) error "unsupported arch: $(detect_arch)"; return 1 ;;
    esac
  }
  _kubectx_arch() {
    case "$(detect_arch)" in
      x86_64) echo x86_64 ;;
      aarch64|arm64) echo arm64 ;;
      *) error "unsupported arch: $(detect_arch)"; return 1 ;;
    esac
  }
  _kubie_arch() {
    case "$(detect_arch)" in
      x86_64) echo amd64 ;;
      aarch64|arm64) echo arm64 ;;
      *) error "unsupported arch: $(detect_arch)"; return 1 ;;
    esac
  }
  _install_kubectl_linux() {
    local arch
    arch="$(_kube_arch)"
    download_bin kubectl "https://dl.k8s.io/release/v1.35.11/bin/linux/${arch}/kubectl" "v1.35.11" version --client
  }
  _install_helm_linux() {
    local arch
    arch="$(_kube_arch)"
    download_tar_bin helm "https://get.helm.sh/helm-v4.3.2-linux-${arch}.tar.gz" "linux-${arch}/helm" "v4.3.2" version --template '{{.Version}}'
  }
  _install_k9s_linux() {
    local arch
    arch="$(_kube_arch)"
    download_tar_bin k9s "https://github.com/derailed/k9s/releases/download/v0.51.0/k9s_Linux_${arch}.tar.gz" "k9s" "v0.51.0" version --short
  }
  _install_kubectx_linux() {
    local arch
    arch="$(_kubectx_arch)"
    download_tar_bin kubectx "https://github.com/ahmetb/kubectx/releases/download/v0.11.0/kubectx_v0.11.0_linux_${arch}.tar.gz" "kubectx" "v0.11.0" --version
  }
  _install_kubens_linux() {
    local arch
    arch="$(_kubectx_arch)"
    download_tar_bin kubens "https://github.com/ahmetb/kubectx/releases/download/v0.11.0/kubens_v0.11.0_linux_${arch}.tar.gz" "kubens" "v0.11.0" --version
  }
  _install_kubie_linux() {
    local arch
    arch="$(_kubie_arch)"
    download_bin kubie "https://github.com/sbstp/kubie/releases/download/v0.28.0/kubie-linux-${arch}" "0.28.0" --version
  }
  _install_k0sctl_linux() {
    local arch checksum
    arch="$(_kube_arch)"
    case "$arch" in
      amd64) checksum="bd5cd9125c93d8d30c33f7b2f3693fed0d74140a248d433dad74f2b7015295b5" ;;
      arm64) checksum="3632072361f3e83dde9b34f83eea49673d3bfe84763cf361edc3aec7209231a6" ;;
    esac
    download_bin_sha256 k0sctl "https://github.com/k0sproject/k0sctl/releases/download/v0.33.1/k0sctl-linux-${arch}" "$checksum" "v0.33.1" version
  }
  _install_kubectl_linux
  _install_cnpg_linux() {
    local arch asset_arch checksum
    arch="$(_kube_arch)"
    case "$arch" in
      amd64) asset_arch=x86_64; checksum="a926584a2506f2beff624af03d22eb742d6227e259e364e603ea2f88a791a507" ;;
      arm64) asset_arch=arm64; checksum="2882241ec1e2ba8ed32a7a3735de278adb34349b570729b8bb867eedc1f57e64" ;;
    esac
    download_tar_bin_sha256 kubectl-cnpg "https://github.com/cloudnative-pg/cloudnative-pg/releases/download/v1.30.2/kubectl-cnpg_1.30.2_linux_${asset_arch}.tar.gz" "$checksum" kubectl-cnpg "{Version:1.30.2" version
  }
  _install_cnpg_linux
  _install_kubelogin_linux() {
    local arch checksum
    arch="$(_kube_arch)"
    case "$arch" in
      amd64) checksum="9e8baeb4905d35a301304af2548324997add512fe94ab20e65993d167212bf85" ;;
      arm64) checksum="669c2d3bcc6766351ad5a7b03971792b4e7a55117b335a12d9858d43a525d9dc" ;;
    esac
    download_zip_bin_sha256 kubectl-oidc_login "https://github.com/int128/kubelogin/releases/download/v1.36.4/kubelogin_linux_${arch}.zip" "$checksum" kubelogin "v1.36.4" --version
  }
  _install_kubelogin_linux
  _install_helm_linux
  _install_k9s_linux
  _install_kubectx_linux
  _install_kubens_linux
  _install_kubie_linux
  _install_k0sctl_linux
  _install_talosctl_linux() {
    local arch checksum
    arch="$(_kube_arch)"
    case "$arch" in
      amd64) checksum="c6c9552b0e5f767352c595fa1c0af4f186f697488646872955057d23990a66c4" ;;
      arm64) checksum="5b7119f9cc68c1e6dcd394564208a9ae417c5cc9e8e2585fa173082e53f5e6d7" ;;
    esac
    download_bin_sha256 talosctl "https://github.com/siderolabs/talos/releases/download/v1.14.2/talosctl-linux-${arch}" "$checksum" "v1.14.2" version --client --short
  }
  _install_talosctl_linux
  _install_talosctl_oidc_linux() {
    local arch checksum
    arch="$(_kube_arch)"
    case "$arch" in
      amd64) checksum="776a34039accd196222bcfa5b1dcd428677f5faf4d48df74da3143a384e3130b" ;;
      arm64) checksum="491c9af5e6e7b3adff1191da25d7fabcb78fd73012ba8b091112a7272ebf6540" ;;
    esac
    download_bin_sha256 talosctl-oidc "https://github.com/qjoly/talosctl-oidc/releases/download/v0.1.2/talosctl-oidc-linux-${arch}" "$checksum" "v0.1.2" version
  }
  _install_talosctl_oidc_linux
  _install_argocd_linux() {
    local arch checksum
    arch="$(_kube_arch)"
    case "$arch" in
      amd64) checksum="3750cd7ed2a2ef05c640344b86f29aa99c9783e847c8f326c81e3900ad39412b" ;;
      arm64) checksum="04a7b681d6c5eec193159705c5556114f8cba98abada4c17c3991124065e1964" ;;
    esac
    download_bin_sha256 argocd "https://github.com/argoproj/argo-cd/releases/download/v3.6.3/argocd-linux-${arch}" "$checksum" "v3.6.3+b4accc4" version --client --short
  }
  _install_argocd_linux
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

# --- gh ---
component_begin "gh"
if (
  set -e
  add_repo apt githubcli "deb [signed-by=/etc/apt/keyrings/githubcli.gpg] https://cli.github.com/packages stable main" "https://cli.github.com/packages/githubcli-archive-keyring.gpg"
  update_pkg_index
  install_package gh
  install_config "$DIR/config/gh/config.yml" "$HOME/.config/gh/config.yml"
  gh extension install github/gh-stack
); then
  component_end "gh" 0
else
  _rc=$?; component_end "gh" "$_rc"; exit "$_rc"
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
  install_package bubblewrap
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
); then
  component_end "pi_agent" 0
else
  _rc=$?; component_end "pi_agent" "$_rc"; exit "$_rc"
fi

# --- atlas ---
component_begin "atlas"
if (
  set -e
  _install_atlas() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=amd64; checksum=d88aae186a55e5893c318f3b11c838a3372adf4dac1e2fd3bc7d2b55944c5797 ;;
      aarch64|arm64) arch=arm64; checksum=bb8a22a08ccd9a6cb93f0a16205b7bbeb067dd7fec1f60227c687d8de93d6088 ;;
      *) error "unsupported arch for atlas: $(detect_arch)"; return 1 ;;
    esac
    download_bin_sha256 atlas "https://release.ariga.io/atlas/atlas-linux-${arch}-v0.36.0" "$checksum" "v0.36.0" version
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
  _install_stripe_linux() {
    local arch checksum
    case "$(detect_arch)" in
      x86_64) arch=x86_64; checksum=1759a13a0c48f15e11979696df7b5958a73a8e6c1b92bea2a3ccb73ea97d5854 ;;
      aarch64|arm64) arch=arm64; checksum=a676e88cf1dd87351f9d7f907446b9d79ca832ff3b9ba1c178687923e7d05001 ;;
      *) error "unsupported arch for stripe: $(detect_arch)"; return 1 ;;
    esac
    download_tar_bin_sha256 stripe \
      "https://github.com/stripe/stripe-cli/releases/download/v1.55.6/stripe_1.55.6_linux_${arch}.tar.gz" \
      "$checksum" stripe "1.55.6" version
  }
  _install_stripe_linux
); then
  component_end "stripe" 0
else
  _rc=$?; component_end "stripe" "$_rc"; exit "$_rc"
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
  install_packages ca-certificates curl gnupg
  add_repo apt adoptium "deb [signed-by=/etc/apt/keyrings/adoptium.gpg] https://packages.adoptium.net/artifactory/deb trixie main" "https://packages.adoptium.net/artifactory/api/gpg/key/public"
  update_pkg_index
  install_package temurin-25-jdk
); then
  component_end "java" 0
else
  _rc=$?; component_end "java" "$_rc"; exit "$_rc"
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
