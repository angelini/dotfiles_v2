import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from dotgen.component import Component
from dotgen.components import agent_config as agent_config_module
from dotgen.components import steps as steps_module
from dotgen.components.agent_config import _agent_config_root, managed_settings, pi_models  # pyright: ignore[reportPrivateUsage]
from dotgen.components.atlas import Atlas
from dotgen.components.aws import Aws
from dotgen.components.bash_base import BashBase
from dotgen.components.claude_code import ClaudeCode
from dotgen.components.core_utils import CoreUtils
from dotgen.components.crane import Crane
from dotgen.components.docker import Docker
from dotgen.components.doppler import Doppler
from dotgen.components.dotfiles_deploy import DotfilesDeploy
from dotgen.components.fonts import Fonts
from dotgen.components.fzf_bash_history import FzfBashHistory
from dotgen.components.gcloud import Gcloud
from dotgen.components.gh import Gh
from dotgen.components.ghostty import Ghostty
from dotgen.components.git_setup import GitSetup
from dotgen.components.git_signing import GitSigning
from dotgen.components.go_lang import GoLang
from dotgen.components.helix import Helix
from dotgen.components.herdr import Herdr
from dotgen.components.java import Java
from dotgen.components.kubectl import Kubectl
from dotgen.components.marksman import Marksman
from dotgen.components.node_fnm import NodeFnm
from dotgen.components.orbstack import OrbStack
from dotgen.components.pi_agent import (  # pyright: ignore[reportPrivateUsage]
    _PI_EXTENSION_PACKAGES,
    _PI_GLOBAL_PACKAGES,
    _PI_INSTALLER_URL,
    SANDBOX_HOME_POLICY,
    PiAgent,
    _pi_angelini_root,
)
from dotgen.components.postgres import Postgres
from dotgen.components.python_tools import PythonTools
from dotgen.components.rust import Rust
from dotgen.components.sshpass import Sshpass
from dotgen.components.starship import Starship
from dotgen.components.steps import Steps, _steps_root  # pyright: ignore[reportPrivateUsage]
from dotgen.components.stripe import Stripe
from dotgen.components.taplo import Taplo
from dotgen.components.terraform import Terraform
from dotgen.components.uv import Uv
from dotgen.components.xcbeautify import Xcbeautify
from dotgen.components.zed import Zed
from dotgen.components.zig import Zig
from dotgen.components.zoxide import Zoxide
from dotgen.environment import Environment
from dotgen.fragment import Fragment
from dotgen.registry import ENVIRONMENTS
from dotgen.render import _vendor_dir  # pyright: ignore[reportPrivateUsage]
from dotgen.types import OS, EnvironmentRole, PkgMgr
from dotgen.vendor import BUILD_ARTIFACTS, GIT_ARTIFACTS, NODE_ARTIFACTS, PY_ARTIFACTS, VendorDir


@pytest.fixture(params=list(ENVIRONMENTS.values()), ids=list(ENVIRONMENTS))
def env(request: pytest.FixtureRequest) -> Environment:
    return request.param


@pytest.mark.parametrize(
    "cls",
    [
        BashBase,
        CoreUtils,
        FzfBashHistory,
        GitSetup,
        Helix,
        Herdr,
        Starship,
        Zoxide,
        Kubectl,
        ClaudeCode,
        Uv,
        PythonTools,
        Steps,
        Gh,
        GitSigning,
        PiAgent,
    ],
)
def test_component_render_returns_fragment(env: Environment, cls: type[Component]) -> None:
    frag: Fragment = cls().render(env)
    assert isinstance(frag, Fragment)


@pytest.mark.parametrize("cls", [Rust, Taplo, Marksman, Terraform, Zig, NodeFnm, GoLang, Gcloud, Aws, Doppler, Fonts, Zed, OrbStack, PiAgent])
def test_addon_component_renders_for_supported_oses(cls: type[Component]) -> None:
    for env in ENVIRONMENTS.values():
        comp = cls()
        if comp.applies_to(env):
            assert isinstance(comp.render(env), Fragment)


def test_taplo_installs_for_normal_environments() -> None:
    debian = Taplo().render(ENVIRONMENTS["debian"]).setup
    macos = Taplo().render(ENVIRONMENTS["macos"]).setup
    assert "taplo-linux-${arch}.gz" in debian
    assert "taplo-darwin-${arch}.gz" in macos
    assert "sha256_file" in debian
    assert "sha256_file" in macos
    assert '"0.10.0" --version' in debian
    assert '"0.10.0" --version' in macos
    assert "install_package" not in macos
    assert not Taplo().applies_to(ENVIRONMENTS["debian-docker"])


def test_marksman_installs_for_normal_environments() -> None:
    marksman = Marksman()
    assert marksman.applies_to(ENVIRONMENTS["debian"])
    assert marksman.applies_to(ENVIRONMENTS["macos"])
    assert not marksman.applies_to(ENVIRONMENTS["debian-docker"])

    for env_name in ("debian", "macos"):
        names = [component.name for component in ENVIRONMENTS[env_name].components]
        assert names.count("marksman") == 1
    assert "marksman" not in [component.name for component in ENVIRONMENTS["debian-docker"].components]

    debian = marksman.render(ENVIRONMENTS["debian"]).setup
    assert "marksman-linux-x64" in debian
    assert "marksman-linux-arm64" in debian
    assert "be5098e8213219269c47fc0d916a66fa31ce0602ec967475c722260aabf26087" in debian
    assert "db8e124527f7f8048e3e6c91821b9c52ef173d92c01e47d221bf1337afd962fb" in debian
    assert '"2026-02-08" --version' in debian

    macos = marksman.render(ENVIRONMENTS["macos"]).setup
    assert "marksman-macos" in macos
    assert "6a801c17b5ac0dba69787c5282b3b3bd416e66c96253fae098d311c6bbd1833b" in macos
    assert '"2026-02-08" --version' in macos


def test_terraform_tools_install_for_normal_environments() -> None:
    terraform = Terraform()
    assert terraform.applies_to(ENVIRONMENTS["debian"])
    assert terraform.applies_to(ENVIRONMENTS["macos"])
    assert not terraform.applies_to(ENVIRONMENTS["debian-docker"])

    for env_name in ("debian", "macos"):
        names = [component.name for component in ENVIRONMENTS[env_name].components]
        assert names.count("terraform") == 1
    assert "terraform" not in [component.name for component in ENVIRONMENTS["debian-docker"].components]

    debian = terraform.render(ENVIRONMENTS["debian"]).setup
    assert "https://apt.releases.hashicorp.com trixie main" in debian
    assert "https://apt.releases.hashicorp.com/gpg" in debian
    assert debian.index("update_pkg_index") < debian.index("install_package terraform")
    assert "terragrunt/releases/download/v0.96.1/terragrunt_linux_${arch}" in debian
    assert "513eff2f87e2f5ec84369cc0f9d6c6766b43ca765fec4a3ac3598b933dc3218f" in debian
    assert "5cf6006c99b4d05e03eea1375cf8a591ade8b06a40e804b0b73f89f7589347c3" in debian
    assert '"$checksum" "v0.96.1" --version' in debian

    macos = terraform.render(ENVIRONMENTS["macos"]).setup
    assert "add_repo tap hashicorp/tap" in macos
    assert "install_package hashicorp/tap/terraform" in macos
    assert "install_package terragrunt" in macos


def test_zig_installs_for_normal_environments() -> None:
    debian = Zig().render(ENVIRONMENTS["debian"])
    macos = Zig().render(ENVIRONMENTS["macos"])
    assert "zig-${arch}-linux-0.17.1.tar.xz" in debian.setup
    assert "zig-${arch}-macos-0.17.1.tar.xz" in macos.setup
    assert "sha256_file" in debian.setup
    assert "sha256_file" in macos.setup
    assert 'export PATH="$HOME/.local/share/zig:$PATH"' in debian.bashrc
    assert macos.bashrc == debian.bashrc
    assert "install_package zig" not in macos.setup
    assert not Zig().applies_to(ENVIRONMENTS["debian-docker"])


def test_rust_installs_target_and_analyzer() -> None:
    setup = Rust().render(ENVIRONMENTS["debian"]).setup
    assert "install_script rustup https://sh.rustup.rs" in setup
    assert '[ -f "$HOME/.cargo/env" ] && source "$HOME/.cargo/env"' in setup
    assert "rustup target add wasm32-wasip2" in setup
    assert "rustup component add rust-analyzer" in setup


def _run_tool_setup(tmp_path: Path, setup: str, prelude: str) -> subprocess.CompletedProcess[str]:
    script = tmp_path / "tool-setup.sh"
    script.write_text("set -euo pipefail\n" + prelude + setup)
    return subprocess.run(["bash", str(script)], env={**os.environ, "HOME": str(tmp_path / "home")}, capture_output=True, text=True)


def test_taplo_setup_reuses_verified_binary_without_downloading(tmp_path: Path) -> None:
    binary = tmp_path / "home" / "bin" / "taplo"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/usr/bin/env bash\nprintf 'taplo 0.10.0\\n'\n")
    binary.chmod(0o755)
    marker = tmp_path / "downloaded"
    prelude = f"""\
detect_arch() {{ printf 'x86_64\\n'; }}
sha256_file() {{ printf 'dad2faf6377d2daa4f4fabf459fe7ccfb98a5448f0d4bca8270ca9acb0409bfe\\n'; }}
bin_version_matches() {{ local bin="$1" expected="$2"; shift 2; "$bin" "$@" | grep -qw "$expected"; }}
ensure_dir() {{ mkdir -p "$1"; }}
error() {{ printf '%s\\n' "$*" >&2; }}
curl() {{ touch {shlex.quote(str(marker))}; return 99; }}
"""

    result = _run_tool_setup(tmp_path, Taplo().render(ENVIRONMENTS["debian"]).setup, prelude)

    assert result.returncode == 0, result.stderr
    assert not marker.exists()


def test_zig_setup_reuses_matching_installation_without_downloading(tmp_path: Path) -> None:
    binary = tmp_path / "home" / ".local" / "share" / "zig" / "zig"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/usr/bin/env bash\nprintf '0.17.1\\n'\n")
    binary.chmod(0o755)
    marker = tmp_path / "downloaded"
    prelude = f"""\
install_package() {{ :; }}
detect_arch() {{ printf 'x86_64\\n'; }}
ensure_dir() {{ mkdir -p "$1"; }}
error() {{ printf '%s\\n' "$*" >&2; }}
curl() {{ touch {shlex.quote(str(marker))}; return 99; }}
"""

    result = _run_tool_setup(tmp_path, Zig().render(ENVIRONMENTS["debian"]).setup, prelude)

    assert result.returncode == 0, result.stderr
    assert not marker.exists()


def test_tool_setups_reject_unsafe_managed_destinations(tmp_path: Path) -> None:
    home = tmp_path / "home"
    target = tmp_path / "target"
    target.mkdir()
    taplo = home / "bin" / "taplo"
    taplo.parent.mkdir(parents=True)
    taplo.symlink_to(target)
    prelude = """\
install_package() { :; }
detect_arch() { printf 'x86_64\\n'; }
error() { printf '%s\\n' "$*" >&2; }
"""

    taplo_result = _run_tool_setup(tmp_path, Taplo().render(ENVIRONMENTS["debian"]).setup, prelude)

    assert taplo_result.returncode != 0
    assert "unsafe Taplo binary destination" in taplo_result.stderr

    taplo.unlink()
    zig = home / ".local" / "share" / "zig"
    zig.parent.mkdir(parents=True)
    zig.symlink_to(target, target_is_directory=True)

    zig_result = _run_tool_setup(tmp_path, Zig().render(ENVIRONMENTS["debian"]).setup, prelude)

    assert zig_result.returncode != 0
    assert "unsafe Zig installation destination" in zig_result.stderr


def test_bash_base_l_alias_uses_eza() -> None:
    expected = "alias l='eza --long --all --group-directories-first --git'"
    for environment in ENVIRONMENTS.values():
        assert expected in BashBase().render(environment).alias


def test_bash_base_git_aliases() -> None:
    aliases = BashBase().render(ENVIRONMENTS["debian"]).alias.splitlines()
    expected = {
        "alias gs='git status'",
        "alias gc='git checkout'",
        "alias ga='git commit --amend --no-edit'",
        "alias gpo='git push origin $(git rev-parse --abbrev-ref HEAD)'",
        "alias gpfo='git push origin +$(git rev-parse --abbrev-ref HEAD)'",
        ("alias gl=\"git log --graph --pretty=format:'%Cred%h%Creset %Creset%Cblue%an%Creset %s %Cgreen(%cr)%Cred%d%Creset' --abbrev-commit --date=relative --max-count=25\""),
    }
    assert expected <= set(aliases)


def test_bash_base_macos_changes_shell_and_loads_orbstack() -> None:
    macos = BashBase().render(ENVIRONMENTS["macos"])
    assert 'sudo chsh -s /opt/homebrew/bin/bash "$(whoami)"' in macos.setup
    assert 'eval "$(/opt/homebrew/bin/brew shellenv)"' in macos.bashrc
    assert '[ -r "$HOME/.orbstack/shell/init.bash" ] && source "$HOME/.orbstack/shell/init.bash"' in macos.bashrc
    assert ".orbstack/shell/init.bash" not in BashBase().render(ENVIRONMENTS["debian"]).bashrc
    assert "brew shellenv" not in BashBase().render(ENVIRONMENTS["debian"]).bashrc


def test_bash_base_leaves_history_policy_to_dedicated_component_and_preserves_title_status() -> None:
    bashrc = BashBase().render(ENVIRONMENTS["macos"]).bashrc
    for forbidden in ("HISTSIZE", "HISTFILESIZE", "HISTCONTROL", "histappend", "history -a"):
        assert forbidden not in bashrc
    assert "set_win_title" in bashrc
    assert 'return "$status"' in bashrc
    assert "PROMPT_COMMAND" in bashrc


def test_fzf_bash_history_owns_persistent_history_policy() -> None:
    bashrc = FzfBashHistory().render(ENVIRONMENTS["macos"]).bashrc
    for expected in ("HISTFILE=~/.bash_history", "HISTSIZE=100000", "HISTFILESIZE=100000", "HISTCONTROL=ignoreboth", "shopt -s histappend", "history -a", "history -n", "fzf --bash"):
        assert expected in bashrc


def test_core_utils_per_os_fd_token() -> None:
    debian = CoreUtils().render(ENVIRONMENTS["debian"]).setup
    macos = CoreUtils().render(ENVIRONMENTS["macos"]).setup
    assert "fd-find" in debian
    assert " fd " in macos and "fd-find" not in macos


def test_core_utils_install_gnu_coreutils_only_on_macos(env: Environment) -> None:
    packages = shlex.split(CoreUtils().render(env).setup.splitlines()[0])
    assert ("coreutils" in packages) is (env.os is OS.MACOS)


def test_core_utils_include_process_monitors() -> None:
    for environment in ENVIRONMENTS.values():
        setup = CoreUtils().render(environment).setup
        assert " htop " in setup
        assert " btop " in setup


def test_core_utils_include_modern_cli_tools() -> None:
    for environment in ENVIRONMENTS.values():
        setup = CoreUtils().render(environment).setup
        assert " git-delta " in setup
        assert " just " in setup
        assert " eza " in setup
        assert " bat " in setup


def test_core_utils_install_yq_from_pinned_upstream_release() -> None:
    expected = {
        "cachyos": ("yq_linux_${arch}", "8e34fc298390875de416e6a4afcb8cabeceb25d9aa8506c1a2f9353cf702ea5f", "189088da0c6429ec5178dfaab1a114805f6cab0b61b165ab236efedf1d57a71b"),
        "debian": ("yq_linux_${arch}", "8e34fc298390875de416e6a4afcb8cabeceb25d9aa8506c1a2f9353cf702ea5f", "189088da0c6429ec5178dfaab1a114805f6cab0b61b165ab236efedf1d57a71b"),
        "debian-docker": ("yq_linux_${arch}", "8e34fc298390875de416e6a4afcb8cabeceb25d9aa8506c1a2f9353cf702ea5f", "189088da0c6429ec5178dfaab1a114805f6cab0b61b165ab236efedf1d57a71b"),
        "macos": ("yq_darwin_${arch}", "3a812fce205a4d67014fb71b7fa297092210e580df3d8f52dddc2cf3a599c22b", "fee511a181bd8b3e6b7da98842b41973bfac8cd3bcd341ed29a584620b5b2844"),
    }
    for env_name, (asset, amd64_sha256, arm64_sha256) in expected.items():
        setup = CoreUtils().render(ENVIRONMENTS[env_name]).setup
        package_tokens = shlex.split(setup.splitlines()[0])
        assert "yq" not in package_tokens
        assert f"https://github.com/mikefarah/yq/releases/download/v4.54.1/{asset}" in setup
        assert amd64_sha256 in setup
        assert arm64_sha256 in setup
        assert '"v4.54.1" --version' in setup


def test_core_utils_install_protoc_package() -> None:
    debian = CoreUtils().render(ENVIRONMENTS["debian"]).setup
    macos = CoreUtils().render(ENVIRONMENTS["macos"]).setup
    assert "protobuf-compiler" in shlex.split(debian)
    assert "protobuf" in shlex.split(macos)


def test_core_utils_debian_normalizes_binary_names() -> None:
    setup = CoreUtils().render(ENVIRONMENTS["debian"]).setup
    assert "command -v fdfind" in setup
    assert '"$HOME/bin/fd"' in setup
    assert "command -v batcat" in setup
    assert '"$HOME/bin/bat"' in setup
    assert setup.count("link_file ") == 2
    assert "ln -sf" not in setup


def test_git_setup_emits_two_configs() -> None:
    frag = GitSetup().render(ENVIRONMENTS["macos"])
    dests = sorted(c.dest for c in frag.configs)
    assert dests == ["git/gitconfig", "git/gitignore_global"]


def test_git_setup_uses_secret_placeholders() -> None:
    frag = GitSetup().render(ENVIRONMENTS["macos"])
    cfg = next(c for c in frag.configs if c.dest == "git/gitconfig")
    assert "${GIT_USER_NAME}" in cfg.content
    assert "${GIT_USER_EMAIL}" in cfg.content
    assert frag.secrets == frozenset({"GIT_USER_NAME", "GIT_USER_EMAIL"})
    assert "install_config_template " in frag.setup


def test_git_setup_uses_delta_pager() -> None:
    configs = GitSetup().render(ENVIRONMENTS["macos"]).configs
    gitconfig = next(c for c in configs if c.dest == "git/gitconfig").content
    assert "pager = delta" in gitconfig
    assert "diffFilter = delta --color-only" in gitconfig
    assert "light = true" in gitconfig


def test_git_setup_signs_with_ssh_key() -> None:
    cfg = next(c for c in GitSetup().render(ENVIRONMENTS["macos"]).configs if c.dest == "git/gitconfig").content
    assert "format = ssh" in cfg
    assert "signingkey = ~/.ssh/id_signing.pub" in cfg
    assert "gpgsign = true" in cfg


def test_git_setup_ignores_local_agent_state() -> None:
    cfg = next(c for c in GitSetup().render(ENVIRONMENTS["macos"]).configs if c.dest == "git/gitignore_global").content
    for pattern in (".pi/settings.json", ".pi-lens/", ".pi-subagents/", "**/.claude/settings.local.json"):
        assert pattern in cfg


def test_fonts_per_os_packages() -> None:
    macos = Fonts().render(ENVIRONMENTS["macos"]).setup
    debian = Fonts().render(ENVIRONMENTS["debian"]).setup
    cachyos = Fonts().render(ENVIRONMENTS["cachyos"]).setup
    assert 'if [ ! -f "$HOME/Library/Fonts/Ubuntu-Regular.ttf" ]' in macos
    assert 'if [ ! -f "$HOME/Library/Fonts/UbuntuMonoNerdFont-Regular.ttf" ]' in macos
    assert "font-ubuntu" in macos and "font-ubuntu-mono-nerd-font" in macos
    assert "fontconfig" in debian
    assert cachyos == "install_packages fontconfig ttf-ubuntu-font-family ttf-ubuntu-mono-nerd\n"
    assert "curl" not in cachyos and "fc-cache" not in cachyos
    assert Fonts().applies_to(ENVIRONMENTS["debian"])
    assert Fonts().applies_to(ENVIRONMENTS["cachyos"])


def test_git_signing_uploads_via_gh() -> None:
    setup = GitSigning().render(ENVIRONMENTS["macos"]).setup
    assert "ssh-keygen -t ed25519" in setup
    assert "id_signing" in setup
    assert "gh ssh-key add" in setup
    assert "--type signing" in setup


def test_helix_emits_config_and_editor_env(env: Environment) -> None:
    frag = Helix().render(env)
    cfg = next(c for c in frag.configs if c.dest == "helix/config.toml").content
    assert 'theme = "base16_default_light"' in cfg
    assert "true-color = true" in cfg
    assert 'normal = "block"' in cfg
    assert 'select = "underline"' in cfg
    assert "[editor.file-picker]" in cfg
    assert "hidden = false" in cfg
    assert "EDITOR=hx" in frag.bashrc


def test_herdr_is_pinned_managed_and_excludes_docker() -> None:
    herdr = Herdr()
    assert herdr.applies_to(ENVIRONMENTS["debian"])
    assert herdr.applies_to(ENVIRONMENTS["macos"])
    assert herdr.applies_to(ENVIRONMENTS["cachyos"])
    assert not herdr.applies_to(ENVIRONMENTS["debian-docker"])

    expected_assets = {
        "cachyos": (
            "herdr-linux-${arch}",
            "976150a14d490c94b243ea2e1a7eb2dfb67f12e36b182db90936f6728e6aecf4",
            "f55610658e1c2e0d2aaef730b4b2ab885f7f8ba00285ab372bfb14f2e3d5b40d",
        ),
        "debian": (
            "herdr-linux-${arch}",
            "976150a14d490c94b243ea2e1a7eb2dfb67f12e36b182db90936f6728e6aecf4",
            "f55610658e1c2e0d2aaef730b4b2ab885f7f8ba00285ab372bfb14f2e3d5b40d",
        ),
        "macos": (
            "herdr-macos-${arch}",
            "ab50262c8190cd7aa9056d249d255c08c328c3e8716de9cfa29db4f131b8e2c1",
            "a5d4f4d504d8b309c91f811050559300faba31258425f53c50852fc96f6ae574",
        ),
    }
    for env_name, (asset, x86_sha, arm_sha) in expected_assets.items():
        fragment = herdr.render(ENVIRONMENTS[env_name])
        assert f"https://github.com/herdrdev/herdr/releases/download/v0.8.2/{asset}" in fragment.setup
        assert f"x86_64) arch=x86_64; checksum={x86_sha}" in fragment.setup
        assert f"aarch64|arm64) arch=aarch64; checksum={arm_sha}" in fragment.setup
        assert "download_bin_sha256 herdr" in fragment.setup
        assert '"0.8.2" --version' in fragment.setup
        assert 'remote_bin="$HOME/.local/bin/herdr"' in fragment.setup
        assert 'error "unsafe Herdr remote binary destination: $remote_bin"' in fragment.setup
        assert 'link_file "$HOME/bin/herdr" "$remote_bin"' in fragment.setup
        assert 'error "failed to publish Herdr remote binary: $remote_bin"' in fragment.setup
        assert "install_package unzip" in fragment.setup
        assert 'BUN_INSTALL="$HOME/.bun" install_script bun "https://bun.com/install"' in fragment.setup
        assert 'bun_path="$HOME/.bun/bin"' in fragment.setup
        assert 'plugin list --plugin "herdr.collie" --json' in fragment.setup
        assert '.source.owner == "AltanS"' in fragment.setup
        assert '.source.repo == "collie"' in fragment.setup
        assert 'PATH="$bun_path:$PATH" "$remote_bin" plugin install "AltanS/collie" --yes' in fragment.setup
        assert 'error "Bun installer completed; bun unavailable"' in fragment.setup
        assert '"$remote_bin" plugin install "AltanS/collie" --yes' in fragment.setup
        assert "plugin uninstall" not in fragment.setup
        assert 'export BUN_INSTALL="$HOME/.bun"' in fragment.bashrc
        assert 'export PATH="$BUN_INSTALL/bin:$PATH"' in fragment.bashrc
        assert all("collie" not in config.dest.lower() and "collie" not in config.content.lower() for config in fragment.configs)

    debian = herdr.render(ENVIRONMENTS["debian"])
    debian_configs = {config.dest: config for config in debian.configs}
    assert set(debian_configs) == {"herdr/config.toml"}
    assert 'name = "catppuccin-latte"' in debian_configs["herdr/config.toml"].content
    assert "[remote]\nmanage_ssh_config = true" in debian_configs["herdr/config.toml"].content
    assert not any("herd-" in dest for dest in debian_configs)
    assert 'install_config "$DIR/config/herdr/config.toml" "${XDG_CONFIG_HOME:-$HOME/.config}/herdr/config.toml"' in debian.setup
    assert "herd-local" not in debian.setup and "herd-remote" not in debian.setup

    macos = herdr.render(ENVIRONMENTS["macos"])
    macos_configs = {config.dest: config for config in macos.configs}
    cachyos = herdr.render(ENVIRONMENTS["cachyos"])
    cachyos_configs = {config.dest: config for config in cachyos.configs}
    assert set(macos_configs) == {
        "herdr/herd-local",
        "herdr/herd-remote",
        "herdr/local.toml",
        "herdr/remote.toml",
    }
    assert macos_configs["herdr/herd-local"].mode == 0o755
    assert macos_configs["herdr/herd-remote"].mode == 0o755
    assert 'name = "catppuccin-latte"' in macos_configs["herdr/local.toml"].content
    assert "[remote]" not in macos_configs["herdr/local.toml"].content
    assert 'name = "rose-pine-dawn"' in macos_configs["herdr/remote.toml"].content
    assert "[remote]\nmanage_ssh_config = true" in macos_configs["herdr/remote.toml"].content
    assert "herdr/config.toml" not in macos_configs and "herdr/herd-agent" not in macos_configs
    assert cachyos_configs == macos_configs
    assert "herdr/config.toml" not in cachyos_configs
    for source, destination in (
        ("local.toml", "${XDG_CONFIG_HOME:-$HOME/.config}/herdr/local.toml"),
        ("remote.toml", "${XDG_CONFIG_HOME:-$HOME/.config}/herdr/remote.toml"),
    ):
        assert f'install_config "$DIR/config/herdr/{source}" "{destination}"' in macos.setup
        assert f'install_config "$DIR/config/herdr/{source}" "{destination}"' in cachyos.setup
    for launcher in ("herd-local", "herd-remote"):
        install = f'install -m 0755 "$DIR/config/herdr/{launcher}" "$HOME/.local/bin/{launcher}"'
        assert install in macos.setup
        assert install in cachyos.setup
    assert "supacode" not in macos.setup

    for env_name in ("cachyos", "debian", "macos"):
        assert [component.name for component in ENVIRONMENTS[env_name].components].count("herdr") == 1
    assert "herdr" not in [component.name for component in ENVIRONMENTS["debian-docker"].components]


@pytest.mark.parametrize("destination_kind", ["directory", "fifo"])
def test_herdr_setup_rejects_unsafe_remote_binary_destination(tmp_path: Path, destination_kind: str) -> None:
    home = tmp_path / "home"
    remote_bin = home / ".local/bin/herdr"
    remote_bin.parent.mkdir(parents=True)
    if destination_kind == "directory":
        remote_bin.mkdir()
    else:
        os.mkfifo(remote_bin)
    config_touched = tmp_path / "config-touched"
    setup = Herdr().render(ENVIRONMENTS["macos"]).setup
    script = tmp_path / "setup.sh"
    script.write_text(
        f"""set -euo pipefail
error() {{ printf '%s\\n' "$*" >&2; }}
detect_arch() {{ printf 'arm64\\n'; }}
download_bin_sha256() {{ :; }}
bin_exists() {{ command -v "$1" >/dev/null 2>&1; }}
install_package() {{ :; }}
install_script() {{ mkdir -p "$HOME/.bun/bin"; printf '#!/usr/bin/env bash\\nexit 0\\n' > "$HOME/.bun/bin/bun"; chmod +x "$HOME/.bun/bin/bun"; }}
ensure_dir() {{ mkdir -p "$1"; }}
link_file() {{ ln -sf "$1" "$2"; }}
install_config() {{ : > "$CONFIG_TOUCHED"; }}
sha256_file() {{ if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d ' ' -f 1; }}
DIR={shlex.quote(str(tmp_path / "bundle"))}
{setup}
"""
    )

    result = subprocess.run(
        ["bash", str(script)],
        check=False,
        capture_output=True,
        text=True,
        env={"HOME": str(home), "CONFIG_TOUCHED": str(config_touched), "PATH": "/usr/bin:/bin"},
    )

    assert result.returncode == 1
    assert "unsafe Herdr remote binary destination" in result.stderr
    assert not config_touched.exists()
    if destination_kind == "directory":
        assert remote_bin.is_dir()
        assert not list(remote_bin.iterdir())
    else:
        assert remote_bin.stat().st_mode & 0o170000 == 0o010000


def test_herdr_setup_does_not_rebuild_installed_collie_plugin(tmp_path: Path) -> None:
    home = tmp_path / "home"
    bun = home / ".bun/bin/bun"
    bun.parent.mkdir(parents=True)
    bun.write_text("#!/usr/bin/env bash\nexit 0\n")
    bun.chmod(0o755)
    fake_herdr = tmp_path / "fake-herdr"
    fake_herdr.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
if [ "$1 $2" = "plugin list" ]; then
  printf '%s\\n' "$PLUGIN_LIST"
elif [ "$1 $2" = "plugin install" ]; then
  : > "$PLUGIN_INSTALL"
else
  exit 2
fi
"""
    )
    fake_herdr.chmod(0o755)
    plugin_install = tmp_path / "plugin-install"
    setup = Herdr().render(ENVIRONMENTS["debian"]).setup
    script = tmp_path / "setup.sh"
    script.write_text(
        f"""set -euo pipefail
error() {{ printf '%s\\n' "$*" >&2; }}
detect_arch() {{ printf 'x86_64\\n'; }}
download_bin_sha256() {{ mkdir -p "$HOME/bin"; install -m 0755 "$FAKE_HERDR" "$HOME/bin/herdr"; }}
bin_exists() {{ command -v "$1" >/dev/null 2>&1; }}
install_package() {{ :; }}
install_script() {{ :; }}
ensure_dir() {{ mkdir -p "$1"; }}
link_file() {{ ln -sf "$1" "$2"; }}
install_config() {{ :; }}
DIR={shlex.quote(str(tmp_path / "bundle"))}
{setup}
"""
    )
    plugin_list = json.dumps(
        {
            "result": {
                "plugins": [
                    {
                        "plugin_id": "herdr.collie",
                        "source": {"kind": "github", "owner": "AltanS", "repo": "collie"},
                    }
                ]
            }
        }
    )

    result = subprocess.run(
        ["bash", str(script)],
        check=False,
        capture_output=True,
        text=True,
        env={
            "HOME": str(home),
            "FAKE_HERDR": str(fake_herdr),
            "PLUGIN_INSTALL": str(plugin_install),
            "PLUGIN_LIST": plugin_list,
            "PATH": "/usr/bin:/bin",
        },
    )

    assert result.returncode == 0, result.stderr
    assert not plugin_install.exists()


@pytest.mark.parametrize("env_name", ["macos", "cachyos"])
@pytest.mark.parametrize(
    ("launcher", "args", "expected_args", "config_name"),
    [
        ("herd-local", [], ["--session", "local"], "local.toml"),
        ("herd-local", ["custom-name"], ["--session", "custom-name"], "local.toml"),
        ("herd-remote", ["workbox"], ["--remote", "workbox"], "remote.toml"),
    ],
)
def test_herdr_launchers_execute_managed_binary(env_name: str, tmp_path: Path, launcher: str, args: list[str], expected_args: list[str], config_name: str) -> None:
    config = next(c for c in Herdr().render(ENVIRONMENTS[env_name]).configs if c.dest == f"herdr/{launcher}")
    home = tmp_path / "home"
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    herdr = bin_dir / "herdr"
    herdr.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$HERDR_ARGS"\nprintf "%s\\n" "$HERDR_CONFIG_PATH" > "$HERDR_CONFIG"\n')
    herdr.chmod(0o755)
    script = tmp_path / launcher
    script.write_text(config.content)
    script.chmod(config.mode)
    args_file = tmp_path / "args"
    config_file = tmp_path / "config"
    xdg_config = tmp_path / "xdg"
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(xdg_config),
        "HERDR_ARGS": str(args_file),
        "HERDR_CONFIG": str(config_file),
        "PATH": "/usr/bin:/bin",
    }

    result = subprocess.run([script, *args], check=False, capture_output=True, text=True, env=env)

    assert result.returncode == 0, result.stderr
    assert args_file.read_text().splitlines() == expected_args
    assert config_file.read_text().strip() == str(xdg_config / "herdr" / config_name)


@pytest.mark.parametrize("env_name", ["macos", "cachyos"])
@pytest.mark.parametrize(
    ("launcher", "args", "usage"),
    [
        ("herd-local", [""], "usage: herd-local [session-name]"),
        ("herd-local", ["-bad"], "usage: herd-local [session-name]"),
        ("herd-local", ["one", "two"], "usage: herd-local [session-name]"),
        ("herd-remote", [], "usage: herd-remote <ssh-config-host>"),
        ("herd-remote", [""], "usage: herd-remote <ssh-config-host>"),
        ("herd-remote", ["-bad"], "usage: herd-remote <ssh-config-host>"),
        ("herd-remote", ["one", "two"], "usage: herd-remote <ssh-config-host>"),
    ],
)
def test_herdr_launchers_reject_invalid_arguments(env_name: str, tmp_path: Path, launcher: str, args: list[str], usage: str) -> None:
    config = next(c for c in Herdr().render(ENVIRONMENTS[env_name]).configs if c.dest == f"herdr/{launcher}")
    script = tmp_path / launcher
    script.write_text(config.content)
    script.chmod(config.mode)

    result = subprocess.run([script, *args], check=False, capture_output=True, text=True, env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})

    assert result.returncode == 2
    assert usage in result.stderr


@pytest.mark.parametrize("env_name", ["macos", "cachyos"])
@pytest.mark.parametrize("launcher", ["herd-local", "herd-remote"])
@pytest.mark.parametrize("binary_kind", ["missing", "directory", "non-executable"])
def test_herdr_launchers_reject_invalid_managed_binary(env_name: str, tmp_path: Path, launcher: str, binary_kind: str) -> None:
    config = next(c for c in Herdr().render(ENVIRONMENTS[env_name]).configs if c.dest == f"herdr/{launcher}")
    home = tmp_path / "home"
    binary = home / ".local/bin/herdr"
    binary.parent.mkdir(parents=True)
    if binary_kind == "directory":
        binary.mkdir()
    elif binary_kind == "non-executable":
        binary.write_text("not executable\n")
    script = tmp_path / launcher
    script.write_text(config.content)
    script.chmod(config.mode)
    args = ["workbox"] if launcher == "herd-remote" else []

    result = subprocess.run([script, *args], check=False, capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"})

    assert result.returncode == 1
    assert f"{launcher}: managed Herdr binary is missing or invalid" in result.stderr


def test_starship_emits_config_and_init() -> None:
    frag = Starship().render(ENVIRONMENTS["macos"])
    assert any(c.dest == "starship/starship.toml" for c in frag.configs)
    assert "starship init bash" in frag.bashrc
    assert 'install_config "$DIR/config/starship/starship.toml" "${XDG_CONFIG_HOME:-$HOME/.config}/starship.toml"' in frag.setup
    cfg = next(c for c in frag.configs if c.dest == "starship/starship.toml").content
    assert 'format = "$hostname$directory$git_branch$git_status$kubernetes$line_break$character"' in cfg
    assert "[hostname]" in cfg
    assert "ssh_only = true" in cfg
    assert 'format = "[$hostname]($style) "' in cfg
    assert 'style = "bold blue"' in cfg
    assert "add_newline = true" in cfg
    assert "[kubernetes]" in cfg
    assert "context_pattern" in cfg
    for disabled in ("[gcloud]", "[aws]", "[docker_context]", "[dotnet]"):
        assert disabled in cfg


@pytest.mark.parametrize("env_name", list(ENVIRONMENTS))
@pytest.mark.parametrize("arch", ["x86_64", "aarch64", "arm64"])
def test_platform_tool_installers(tmp_path: Path, env_name: str, arch: str) -> None:
    env = ENVIRONMENTS[env_name]
    prelude = f"""\
detect_arch() {{ printf '%s\\n' {shlex.quote(arch)}; }}
install_package() {{ printf 'package %s\\n' "$1"; }}
install_packages() {{ for package in "$@"; do install_package "$package"; done; }}
download_bin_sha256() {{ printf 'binary %s %s %s %s %s\\n' "$@"; }}
download_tar_bin_sha256() {{ printf 'archive %s %s %s %s %s %s\\n' "$@"; }}
add_repo() {{ printf 'repo %s\\n' "$*"; }}
update_pkg_index() {{ :; }}
"""
    components = (Atlas(), Stripe(), Crane(), Sshpass(), Java(), Xcbeautify())
    setup = "".join(component.render(env).setup for component in components if component.applies_to(env))
    result = _run_tool_setup(tmp_path, setup, prelude)
    assert result.returncode == 0, result.stderr
    asset_os = "darwin" if env.os is OS.MACOS else "linux"
    asset_arch = "amd64" if arch == "x86_64" else "arm64"
    assert f"binary atlas https://release.ariga.io/atlas/atlas-{asset_os}-{asset_arch}-v0.36.0 " in result.stdout
    assert " v0.36.0 version\n" in result.stdout
    assert "package sshpass\n" in result.stdout
    if env.os is OS.MACOS:
        assert "package stripe-cli\n" in result.stdout
        assert "package xcbeautify\n" in result.stdout
        assert "package openjdk@25\n" in result.stdout
    else:
        stripe_arch = "x86_64" if arch == "x86_64" else "arm64"
        assert f"archive stripe https://github.com/stripe/stripe-cli/releases/download/v1.55.6/stripe_1.55.6_linux_{stripe_arch}.tar.gz " in result.stdout
        assert "xcbeautify" not in result.stdout
        if env.os is OS.DEBIAN:
            assert "https://packages.adoptium.net/artifactory/deb trixie main" in result.stdout
            assert "package temurin-25-jdk\n" in result.stdout
        else:
            assert "package jdk25-openjdk\n" in result.stdout
    if env.role is EnvironmentRole.CONTAINER:
        assert "crane" not in result.stdout
    elif env.os is OS.DEBIAN:
        crane_arch = "x86_64" if arch == "x86_64" else "arm64"
        assert f"archive crane https://github.com/google/go-containerregistry/releases/download/v0.22.1/go-containerregistry_Linux_{crane_arch}.tar.gz " in result.stdout
    else:
        assert "package crane\n" in result.stdout


@pytest.mark.parametrize(
    ("env_name", "java_home"),
    [
        ("macos", "/opt/testbrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home"),
        ("cachyos", "/usr/lib/jvm/java-25-openjdk"),
        ("debian", "/usr/lib/jvm/temurin-25-jdk-amd64"),
        ("debian-docker", "/usr/lib/jvm/temurin-25-jdk-amd64"),
    ],
)
def test_java_shell_selects_java_25(tmp_path: Path, env_name: str, java_home: str) -> None:
    prelude = """\
brew() { printf '/opt/testbrew/opt/openjdk@25\\n'; }
dpkg() { printf 'amd64\\n'; }
"""
    result = _run_tool_setup(
        tmp_path,
        Java().render(ENVIRONMENTS[env_name]).bashrc + 'printf "%s\\n%s\\n" "$JAVA_HOME" "${PATH%%:*}"\n',
        prelude,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [java_home, f"{java_home}/bin"]


def test_container_omits_image_tools_and_local_clusters() -> None:
    env = ENVIRONMENTS["debian-docker"]
    fragments = [component.render(env) for component in env.components if component.applies_to(env)]
    setup = "".join(fragment.setup for fragment in fragments)
    bashrc = "".join(fragment.bashrc for fragment in fragments)
    assert "download_bin kubectl" in setup
    assert "download_tar_bin helm" in setup
    assert "kind-linux" not in setup
    assert "_install_kind_linux" not in setup
    assert "kind completion bash" not in bashrc
    assert "crane" not in setup
    assert "install_packages docker" not in setup
    assert "orbstack" not in setup


def test_kubectl_per_os_branching() -> None:
    macos = Kubectl().render(ENVIRONMENTS["macos"]).setup
    debian = Kubectl().render(ENVIRONMENTS["debian"]).setup
    cachyos = Kubectl().render(ENVIRONMENTS["cachyos"]).setup
    assert "install_packages kubectl kubectl-cnpg helm" in macos
    assert "_install_helm_linux" not in macos
    assert "add_repo" not in debian
    assert "_install_kubectl_linux" in debian
    assert "_install_cnpg_linux" in debian
    assert "_install_cnpg_linux" in cachyos
    assert "_install_helm_linux" in debian
    assert "_install_k9s_linux" in debian
    assert "_install_kubectx_linux" in debian
    assert "_install_kubens_linux" in debian
    assert "_install_k0sctl_linux" in debian
    assert "install_package unzip" in debian
    assert "_install_kubelogin_linux" in debian
    assert "_install_talosctl_oidc_linux" in debian
    assert 'download_bin kubectl "https://dl.k8s.io/release/v1.35.11/bin/linux/${arch}/kubectl" "v1.35.11" version --client' in debian
    assert (
        'download_tar_bin_sha256 kubectl-cnpg "https://github.com/cloudnative-pg/cloudnative-pg/releases/download/v1.30.2/'
        'kubectl-cnpg_1.30.2_linux_${asset_arch}.tar.gz" "$checksum" kubectl-cnpg "{Version:1.30.2" version'
    ) in debian
    assert "a926584a2506f2beff624af03d22eb742d6227e259e364e603ea2f88a791a507" in debian
    assert "2882241ec1e2ba8ed32a7a3735de278adb34349b570729b8bb867eedc1f57e64" in debian
    assert 'download_tar_bin helm "https://get.helm.sh/helm-v4.3.2-linux-${arch}.tar.gz" "linux-${arch}/helm" "v4.3.2" version --template \'{{.Version}}\'' in debian
    assert 'download_tar_bin k9s "https://github.com/derailed/k9s/releases/download/v0.51.0/k9s_Linux_${arch}.tar.gz" "k9s" "v0.51.0" version --short' in debian
    assert "releases/latest" not in debian
    assert 'download_tar_bin kubectx "https://github.com/ahmetb/kubectx/releases/download/v0.11.0/kubectx_v0.11.0_linux_${arch}.tar.gz" "kubectx" "v0.11.0" --version' in debian
    assert 'download_tar_bin kubens "https://github.com/ahmetb/kubectx/releases/download/v0.11.0/kubens_v0.11.0_linux_${arch}.tar.gz" "kubens" "v0.11.0" --version' in debian
    assert 'download_bin kubie "https://github.com/sbstp/kubie/releases/download/v0.28.0/kubie-linux-${arch}" "0.28.0" --version' in debian
    assert 'download_bin_sha256 k0sctl "https://github.com/k0sproject/k0sctl/releases/download/v0.33.1/k0sctl-linux-${arch}" "$checksum" "v0.33.1" version' in debian
    assert "bd5cd9125c93d8d30c33f7b2f3693fed0d74140a248d433dad74f2b7015295b5" in debian
    assert "3632072361f3e83dde9b34f83eea49673d3bfe84763cf361edc3aec7209231a6" in debian
    assert 'download_bin_sha256 kind "https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-${arch}" "$checksum" "v0.33.0" version' in debian
    assert "install_packages kubectl kubectl-cnpg helm k9s kubectx kubie kind k0sproject/tap/k0sctl" in macos
    assert "argocd kubelogin qjoly/tap/talosctl-oidc" in macos
    assert 'download_zip_bin_sha256 kubectl-oidc_login "https://github.com/int128/kubelogin/releases/download/v1.36.4/kubelogin_linux_${arch}.zip" "$checksum" kubelogin "v1.36.4" --version' in debian
    assert 'download_bin_sha256 talosctl-oidc "https://github.com/qjoly/talosctl-oidc/releases/download/v0.1.2/talosctl-oidc-linux-${arch}" "$checksum" "v0.1.2" version' in debian
    assert "kubie generate-completion" in Kubectl().render(ENVIRONMENTS["debian"]).bashrc
    assert "kind completion bash" in Kubectl().render(ENVIRONMENTS["debian"]).bashrc
    aliases = Kubectl().render(ENVIRONMENTS["macos"]).alias
    assert "alias kca=" not in aliases
    assert "alias kcn='kubectl ns'" in aliases
    assert "alias kcr=" not in aliases
    assert 'kubectl -n "${ns}" get secret "${secret}" -o json' in aliases
    assert "@base64d" in aliases


def test_gcloud_retains_selected_public_helpers() -> None:
    aliases = Gcloud().render(ENVIRONMENTS["macos"]).alias
    assert "alias gcp='gcloud config configurations activate default'" in aliases
    assert "get_project_roles()" in aliases
    assert "get_sa_bindings()" in aliases


def test_claude_code_settings() -> None:
    frag = ClaudeCode().render(ENVIRONMENTS["macos"])
    assert {config.dest for config in frag.configs} == {"managed-settings/claude.json"}
    cfg = frag.configs[0]
    assert cfg.mode == 0o600
    assert '"includeCoAuthoredBy": false' in cfg.content
    assert '"defaultMode": "auto"' in cfg.content
    assert '"skipAutoPermissionPrompt": true' in cfg.content
    assert '"skipWorkflowUsageWarning": true' in cfg.content
    assert '"theme": "light"' in cfg.content
    assert '"tui": "fullscreen"' in cfg.content
    assert '"SessionStart"' in cfg.content
    assert "~/.claude/hooks/serena-reminder.sh" in cfg.content


def test_claude_code_setup_installs_serena_via_uv_tool() -> None:
    setup = ClaudeCode().render(ENVIRONMENTS["macos"]).setup
    assert setup.count('install_config_dir "$DIR/config/claude" "$HOME/.claude" "claude" "settings.json"') == 1
    assert setup.count('install_json_patch "$DIR/config/managed-settings/claude.json" "$HOME/.claude/settings.json" 0600') == 1
    assert 'install_config "$DIR/config/claude/settings.json" "$HOME/.claude/settings.json"' not in setup
    assert 'install_config "$DIR/config/claude/CLAUDE.md"' not in setup
    assert 'install_config "$DIR/config/claude/hooks/serena-reminder.sh"' not in setup
    assert "chmod" not in setup
    assert "tool install --from https://github.com/oraios/serena/archive/refs/heads/main.tar.gz serena-agent" in setup
    assert "claude mcp list" not in setup
    assert "jq -e '.mcpServers.serena // empty'" in setup
    assert "claude mcp add serena -s user -- serena start-mcp-server --context claude-code --project-from-cwd" in setup


def test_uv_precedes_every_consumer() -> None:
    for env in ENVIRONMENTS.values():
        names = [c.name for c in env.components]
        assert names.count("uv") == 1
        assert names.count("steps") == 1
        assert names.index("uv") < names.index("steps") < names.index("pi_agent")
        for consumer in ("python_tools", "claude_code"):
            if consumer in names:
                assert names.index("uv") < names.index(consumer)


def test_uv_owns_installer_and_shell_path() -> None:
    for env in ENVIRONMENTS.values():
        fragment = Uv().render(env)
        assert fragment.setup == "install_script uv https://astral.sh/uv/install.sh\n"
        assert fragment.bashrc == '[ -f "$HOME/.local/bin/env" ] && source "$HOME/.local/bin/env"\n'


def test_python_tools_per_os_build_deps() -> None:
    debian = PythonTools().render(ENVIRONMENTS["debian"]).setup
    cachyos = PythonTools().render(ENVIRONMENTS["cachyos"]).setup
    macos = PythonTools().render(ENVIRONMENTS["macos"]).setup
    assert "build-essential" in debian
    assert "python3-yaml" in debian
    assert "python-yaml" in cachyos
    assert "install_packages" not in macos
    assert 'python_user_site="$(python3 -m site --user-site)"' in macos
    assert 'python3 -m pip install --target "$python_user_site" PyYAML' in macos
    for setup in (debian, cachyos, macos):
        assert "python3 -c 'import yaml'" in setup
        assert "install_script uv" not in setup
        assert 'uv_bin="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"' in setup
        assert '[ ! -x "$uv_bin" ]' in setup
        assert '"$uv_bin" tool install python-lsp-server' in setup
        assert '"$uv_bin" tool install ruff' in setup
        assert '"$uv_bin" tool install pyflakes' in setup


def test_go_lang_has_no_macos_package_dependency() -> None:
    assert GoLang().applies_to(ENVIRONMENTS["debian"])
    assert GoLang().applies_to(ENVIRONMENTS["macos"])
    macos = GoLang().render(ENVIRONMENTS["macos"]).setup
    assert 'GO_VERSION="1.27.3"' in macos
    assert "mercurial" not in macos
    assert "install_packages" not in macos


def test_aws_emits_config_with_secure_mode() -> None:
    frag = Aws().render(ENVIRONMENTS["macos"])
    cfg = next(c for c in frag.configs if c.dest == "aws/config")
    assert cfg.mode == 0o600
    assert "[default]" in cfg.content


def test_environment_component_distribution() -> None:
    debian_names = {c.name for c in ENVIRONMENTS["debian"].components}
    macos_names = {c.name for c in ENVIRONMENTS["macos"].components}
    shared_names = {
        "bash_base",
        "core_utils",
        "fzf_bash_history",
        "herdr",
        "helix",
        "starship",
        "zoxide",
        "kubectl",
        "uv",
        "python_tools",
        "claude_code",
        "steps",
        "gh",
        "git_signing",
        "rust",
        "terraform",
        "node_fnm",
        "go_lang",
        "gcloud",
        "aws",
        "doppler",
        "fonts",
    }
    assert shared_names.issubset(debian_names & macos_names)
    assert {"ghostty", "zed", "orbstack"}.isdisjoint(debian_names)
    assert {"ghostty", "zed", "orbstack"}.issubset(macos_names)
    assert "supacode" not in debian_names | macos_names
    assert "node_fnm" in {c.name for c in ENVIRONMENTS["debian-docker"].components}


def test_cachyos_core_profile_is_explicit_ordered_and_renderable() -> None:
    cachyos = ENVIRONMENTS["cachyos"]
    expected = [
        "bash_base",
        "core_utils",
        "fzf_bash_history",
        "herdr",
        "helix",
        "marksman",
        "starship",
        "shellcheck",
        "zoxide",
        "kubectl",
        "uv",
        "python_tools",
        "claude_code",
        "gh",
        "git_signing",
        "rust",
        "taplo",
        "terraform",
        "zig",
        "node_fnm",
        "codex",
        "steps",
        "pi_agent",
        "postgres",
        "go_lang",
        "gcloud",
        "aws",
        "doppler",
        "atlas",
        "stripe",
        "crane",
        "sshpass",
        "ipmitool",
        "java",
        "fonts",
        "ghostty",
        "zed",
        "docker",
        "zed_host_bridge",
        "git_setup",
        "dotfiles_deploy",
    ]

    assert cachyos.os is OS.CACHYOS
    assert cachyos.pkg_mgr is PkgMgr.PACMAN
    assert cachyos.role is EnvironmentRole.WORKSTATION
    assert [component.name for component in cachyos.components] == expected
    assert len(expected) == len(set(expected))
    assert {"fonts", "ghostty", "zed"}.issubset(expected)
    assert {"docker", "zed_host_bridge"}.issubset(expected)
    assert "orbstack" not in expected
    for component in cachyos.components:
        assert component.applies_to(cachyos), component.name
        assert isinstance(component.render(cachyos), Fragment), component.name


def test_cachyos_component_sources_and_linux_assets() -> None:
    cachyos = ENVIRONMENTS["cachyos"]
    core_setup = CoreUtils().render(cachyos).setup
    assert " fd " in core_setup
    assert " shelly" in core_setup
    assert "fd-find" not in core_setup
    assert Gh().render(cachyos).setup.startswith("install_package github-cli\n")
    gcloud = Gcloud().render(cachyos)
    assert "google-cloud-cli_594.0.1.orig_${asset_arch}.tar.gz" in gcloud.setup
    assert "asset_arch=aarch64" in gcloud.setup
    assert "45360f50daf7eaa6f0b0fa4aad10a13f5268e1bdf18424fa58475e09967d7481" in gcloud.setup
    assert ".dotgen-archive-sha256" in gcloud.setup
    assert "remove_packages google-cloud-cli" in gcloud.setup
    assert "$HOME/.local/share/google-cloud-sdk/path.bash.inc" in gcloud.bashrc
    doppler = Doppler().render(cachyos).setup
    assert "doppler_3.77.0_linux_${doppler_arch}.tar.gz" in doppler
    assert "92587cb89c2ff82fc2ddec2b2a9f275ff320994a44e16cd9310b55a429a82084" in doppler
    assert "remove_packages doppler-cli-bin" in doppler
    assert Aws().render(cachyos).setup.startswith("install_package aws-cli-v2\n")
    assert Postgres().render(cachyos).setup == "install_package postgresql\n"
    assert Terraform().render(cachyos).setup.startswith("install_package terraform\n")
    assert "install_package xz" in Helix().render(cachyos).setup
    assert "install_package xz" in Zig().render(cachyos).setup

    for component in (Marksman(), Taplo(), Zig(), Herdr()):
        cachyos_setup = component.render(cachyos).setup
        debian_setup = component.render(ENVIRONMENTS["debian"]).setup
        for digest in re.findall(r"\b[0-9a-f]{64}\b", cachyos_setup):
            assert digest in debian_setup
        assert "linux" in cachyos_setup.lower()


def test_cachyos_pi_is_linux_only_and_herdr_is_workstation_profile() -> None:
    cachyos = ENVIRONMENTS["cachyos"]
    pi = PiAgent().render(cachyos)
    assert pi.setup.startswith("install_package bubblewrap\n")
    assert '"$HOME/.local/bin/herdr" integration install pi' in pi.setup
    assert "pi-macos.sb" not in pi.setup
    assert "pi/sandbox/pi-macos.sb" not in {config.dest for config in pi.configs}
    sandbox = next(config.content for config in pi.configs if config.dest == "pi/sandbox/pi-sandbox.sh")
    assert "docker.sock" not in sandbox

    herdr = Herdr().render(cachyos)
    assert {config.dest for config in herdr.configs} == {
        "herdr/herd-local",
        "herdr/herd-remote",
        "herdr/local.toml",
        "herdr/remote.toml",
    }
    assert "herd-local" in herdr.setup
    assert "herd-remote" in herdr.setup


def test_doppler_is_full_only_and_renders_per_os() -> None:
    doppler = Doppler()
    assert doppler.applies_to(ENVIRONMENTS["debian"])
    assert doppler.applies_to(ENVIRONMENTS["macos"])
    assert not doppler.applies_to(ENVIRONMENTS["debian-docker"])

    for env_name in ("debian", "macos"):
        names = [component.name for component in ENVIRONMENTS[env_name].components]
        assert names.count("doppler") == 1
    assert "doppler" not in [component.name for component in ENVIRONMENTS["debian-docker"].components]

    debian = doppler.render(ENVIRONMENTS["debian"]).setup
    assert "install_packages apt-transport-https ca-certificates curl gnupg" in debian
    assert "add_repo apt doppler-cli" in debian
    assert "https://packages.doppler.com/public/cli/deb/debian any-version main" in debian
    assert "https://packages.doppler.com/public/cli/gpg.DE2A7741A397C129.key" in debian
    assert debian.index("update_pkg_index") < debian.index("install_package doppler")

    macos = doppler.render(ENVIRONMENTS["macos"]).setup
    assert "install_package gnupg" in macos
    assert "brew list --formula --versions doppler" in macos
    assert "brew install --formula homebrew/core/doppler" in macos


def test_container_provider_is_explicit_and_ordered_before_final_deployers() -> None:
    docker = Docker()
    assert docker.applies_to(ENVIRONMENTS["debian"])
    assert docker.applies_to(ENVIRONMENTS["cachyos"])
    assert not docker.applies_to(ENVIRONMENTS["debian-docker"])
    assert not docker.applies_to(ENVIRONMENTS["macos"])
    assert "docker" not in [component.name for component in ENVIRONMENTS["debian-docker"].components]

    providers = {"debian": "docker", "cachyos": "docker", "macos": "orbstack"}
    for env_name, provider in providers.items():
        names = [component.name for component in ENVIRONMENTS[env_name].components]
        assert names.count(provider) == 1
        assert len({"docker", "orbstack"} & set(names)) == 1
        assert names.index(provider) < names.index("git_setup") < names.index("dotfiles_deploy")
    assert [component.name for component in ENVIRONMENTS["debian"].components][-4:] == ["docker", "zed_host_bridge", "git_setup", "dotfiles_deploy"]
    assert [component.name for component in ENVIRONMENTS["cachyos"].components][-4:] == [
        "docker",
        "zed_host_bridge",
        "git_setup",
        "dotfiles_deploy",
    ]

    with pytest.raises(ValueError, match="unsupported"):
        docker.render(ENVIRONMENTS["macos"])


def test_docker_render_contract() -> None:
    frag = Docker().render(ENVIRONMENTS["debian"])
    assert frag.setup and not frag.alias and not frag.bashrc and not frag.configs and not frag.vendors and not frag.secrets
    setup = frag.setup
    for token in (
        "https://download.docker.com/linux/debian/gpg",
        "Types: deb",
        "URIs: https://download.docker.com/linux/debian",
        "Suites: trixie",
        "Components: stable",
        "Signed-By: /etc/apt/keyrings/docker.asc",
        "add_repo apt-deb822 docker",
        "remove_packages docker.io docker-compose docker-doc podman-docker containerd runc",
        "update_pkg_index",
        "apt-get install -y --no-install-recommends",
        "docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin",
        "sudo systemctl enable --now containerd.service docker.socket docker.service",
        'sudo usermod -aG docker "$user"',
    ):
        assert token in setup
    for forbidden in (
        "brew install",
        "--force",
        "groupadd",
        "dockerd-rootless-setuptool.sh",
        "service_mask docker.service",
        "systemctl --user enable --now docker.service",
        "rm -rf /var/lib/docker",
        "rm -rf /var/lib/containerd",
        "export DOCKER_HOST",
    ):
        assert forbidden not in setup
    sandbox = next(c for c in PiAgent().render(ENVIRONMENTS["debian"]).configs if c.dest == "pi/sandbox/pi-sandbox.sh").content
    assert "docker.sock" not in sandbox
    assert '--bind "$runtime_dir"' not in sandbox
    assert "DOCKER_HOST" not in sandbox and "DOCKER_CONTEXT" not in sandbox

    cachyos_fragment = Docker().render(ENVIRONMENTS["cachyos"])
    cachyos = cachyos_fragment.setup
    for token in (
        "install_packages docker docker-compose docker-buildx rootlesskit slirp4netns fuse-overlayfs shadow iptables",
        "download_script_sha256 dockerd-rootless.sh",
        "remove_packages docker-rootless-extras",
        "service_mask docker.service docker.socket",
        "dockerd-rootless.sh",
        "systemctl --user enable --now docker.service",
        "context create rootless",
        "unix://$runtime/docker.sock",
        "ExecStartPost=/usr/bin/chmod 0600 %t/docker.sock",
        "docker compose version",
        "docker buildx version",
        "{{.Driver}}",
    ):
        assert token in cachyos
    for forbidden in ("add_repo", "install_aur_package", "apt-get", "brew ", "--force", "usermod", "groupadd", "tcp://", "/var/lib/docker", "/var/lib/containerd"):
        assert forbidden not in cachyos
    service = next(config for config in cachyos_fragment.configs if config.dest == "docker/docker.service")
    assert "ExecStart=%h/bin/dockerd-rootless.sh" in service.content
    assert service.content.index("StartLimitIntervalSec=60s") < service.content.index("[Service]")
    assert "WantedBy=default.target" in service.content


def test_ghostty_supported_workstations_emit_shared_config_and_os_install() -> None:
    ghostty = Ghostty()
    assert ghostty.applies_to(ENVIRONMENTS["macos"])
    assert ghostty.applies_to(ENVIRONMENTS["cachyos"])
    assert not ghostty.applies_to(ENVIRONMENTS["debian"])
    frag = ghostty.render(ENVIRONMENTS["macos"])
    cachyos = ghostty.render(ENVIRONMENTS["cachyos"])
    cfg = next(c for c in frag.configs if c.dest == "ghostty/config").content
    assert next(c for c in cachyos.configs if c.dest == "ghostty/config").content == cfg
    assert "theme = Tomorrow" in cfg
    assert "background-opacity = 1" in cfg
    assert "background-blur = false" in cfg
    assert "unfocused-split-opacity = 1" in cfg
    assert "shell-integration-features = ssh-env,ssh-terminfo" in cfg
    assert "scrollback-limit = 100_000_000" in cfg
    assert "keybind = shift+enter=text:\\x0a" in cfg
    assert "install_cask ghostty" in frag.setup
    assert "Library/Application Support/com.mitchellh.ghostty" in frag.setup
    assert cachyos.setup.startswith("install_package ghostty\n")
    assert "bin_exists ghostty" in cachyos.setup
    assert "${XDG_CONFIG_HOME:-$HOME/.config}/ghostty/config" in cachyos.setup
    assert "install_cask" not in cachyos.setup and "Library/" not in cachyos.setup


def test_workstation_components_use_role_and_concrete_os() -> None:
    cachyos_workstation = Environment("custom-cachyos", OS.CACHYOS, PkgMgr.PACMAN, EnvironmentRole.WORKSTATION)
    cachyos_server = Environment("custom-cachyos-server", OS.CACHYOS, PkgMgr.PACMAN, EnvironmentRole.SERVER)
    debian_workstation = Environment("custom-debian-workstation", OS.DEBIAN, PkgMgr.APT, EnvironmentRole.WORKSTATION)
    cachyos_container = Environment("custom-cachyos-container", OS.CACHYOS, PkgMgr.PACMAN, EnvironmentRole.CONTAINER)

    for component in (Ghostty(), Zed()):
        assert component.applies_to(cachyos_workstation)
        assert not component.applies_to(cachyos_server)
        assert not component.applies_to(debian_workstation)

    herdr = Herdr()
    assert {config.dest for config in herdr.render(cachyos_workstation).configs} == {
        "herdr/herd-local",
        "herdr/herd-remote",
        "herdr/local.toml",
        "herdr/remote.toml",
    }
    assert {config.dest for config in herdr.render(cachyos_server).configs} == {"herdr/config.toml"}
    assert not herdr.applies_to(cachyos_container)


@pytest.mark.parametrize(
    ("component", "message"),
    [
        (Ghostty(), "Ghostty package installed without ghostty CLI"),
        (Zed(), "Zed package installed without zeditor CLI"),
    ],
)
def test_cachyos_gui_components_fail_before_config_when_cli_is_missing(tmp_path: Path, component: Component, message: str) -> None:
    config_touched = tmp_path / "config-touched"
    setup = component.render(ENVIRONMENTS["cachyos"]).setup
    script = tmp_path / f"{component.name}.sh"
    script.write_text(
        f"""set -euo pipefail
install_package() {{ :; }}
bin_exists() {{ return 1; }}
error() {{ printf '%s\\n' "$*" >&2; }}
install_config() {{ : > "$CONFIG_TOUCHED"; }}
DIR={shlex.quote(str(tmp_path / "bundle"))}
{setup}
"""
    )

    result = subprocess.run(
        ["bash", str(script)],
        check=False,
        capture_output=True,
        text=True,
        env={"HOME": str(tmp_path / "home"), "CONFIG_TOUCHED": str(config_touched), "PATH": "/usr/bin:/bin"},
    )

    assert result.returncode == 1
    assert message in result.stderr
    assert not config_touched.exists()


def test_gh_emits_config_in_every_env() -> None:
    for env_name in ("debian", "macos"):
        frag = Gh().render(ENVIRONMENTS[env_name])
        assert any(c.dest == "gh/config.yml" for c in frag.configs)
        assert "co: pr checkout" in next(c for c in frag.configs if c.dest == "gh/config.yml").content


def test_gh_per_os_install() -> None:
    debian = Gh().render(ENVIRONMENTS["debian"]).setup
    macos = Gh().render(ENVIRONMENTS["macos"]).setup
    assert "add_repo apt githubcli" in debian and "install_package gh" in debian
    assert "install_package gh" in macos and "add_repo" not in macos
    for setup in (debian, macos):
        assert "gh extension install github/gh-stack" in setup


def test_zed_supported_workstations_emit_valid_os_keymaps_and_shared_settings() -> None:
    zed = Zed()
    debian_names = {c.name for c in ENVIRONMENTS["debian"].components}
    assert "zed" not in debian_names
    assert zed.applies_to(ENVIRONMENTS["macos"])
    assert zed.applies_to(ENVIRONMENTS["cachyos"])

    rendered = {name: zed.render(ENVIRONMENTS[name]) for name in ("macos", "cachyos")}
    for fragment in rendered.values():
        assert sorted(c.dest for c in fragment.configs) == ["zed/keymap.json", "zed/settings.json"]
        for config in fragment.configs:
            json.loads(config.content)

    macos_settings = next(c for c in rendered["macos"].configs if c.dest == "zed/settings.json").content
    cachyos_settings = next(c for c in rendered["cachyos"].configs if c.dest == "zed/settings.json").content
    assert cachyos_settings == macos_settings
    assert '"cli_default_open_behavior": "new_window"' in macos_settings
    assert '"diff_view_style": "unified"' in macos_settings
    assert '"buffer_font_family": ".ZedMono"' in macos_settings
    assert '"**/deploy/helm/templates/**/*.yaml"' in macos_settings

    macos_keymap = json.loads(next(c for c in rendered["macos"].configs if c.dest == "zed/keymap.json").content)
    cachyos_keymap = json.loads(next(c for c in rendered["cachyos"].configs if c.dest == "zed/keymap.json").content)
    assert macos_keymap[0]["bindings"] == {"cmd-w": "editor::ToggleFocus"}
    assert cachyos_keymap[0]["bindings"] == {"super-w": "editor::ToggleFocus"}
    assert "cmd-" not in json.dumps(cachyos_keymap)

    assert "install_cask zed" in rendered["macos"].setup
    cachyos_setup = rendered["cachyos"].setup
    assert cachyos_setup.startswith("install_package zed\n")
    assert "bin_exists zeditor" in cachyos_setup
    assert "${XDG_CONFIG_HOME:-$HOME/.config}/zed/settings.json" in cachyos_setup
    assert "install_cask" not in cachyos_setup


def test_orbstack_macos_only_and_installs_cask() -> None:
    assert OrbStack().applies_to(ENVIRONMENTS["macos"])
    assert not OrbStack().applies_to(ENVIRONMENTS["debian"])
    assert OrbStack().render(ENVIRONMENTS["macos"]).setup == "install_cask orbstack\n"


def test_install_script_used_for_curl_installers() -> None:
    expected = {
        "starship": "install_script starship https://starship.rs/install.sh -y",
        "rust": "install_script rustup https://sh.rustup.rs -y --default-toolchain stable",
        "node_fnm": 'install_script fnm https://fnm.vercel.app/install --skip-shell --force-install --install-dir "$HOME/.local/share/fnm"',
        "claude_code": "install_script claude https://claude.ai/install.sh",
    }
    renders = {
        "starship": Starship().render(ENVIRONMENTS["macos"]).setup,
        "rust": Rust().render(ENVIRONMENTS["macos"]).setup,
        "node_fnm": NodeFnm().render(ENVIRONMENTS["macos"]).setup,
        "claude_code": ClaudeCode().render(ENVIRONMENTS["macos"]).setup,
    }
    for name, expected_line in expected.items():
        body = renders[name]
        assert expected_line in body, f"{name} missing install_script call"
        assert "curl " not in body, f"{name} still has raw curl invocation"


def test_node_fnm_activates_and_defaults_latest_lts_during_setup() -> None:
    frag = NodeFnm().render(ENVIRONMENTS["debian"])
    assert 'fnm_bin="$(command -v fnm 2>/dev/null || true)"' in frag.setup
    assert 'fnm_bin="$HOME/.local/share/fnm/fnm"' in frag.setup
    assert "exit 1" in frag.setup
    assert 'eval "$("$fnm_bin" env --shell bash)"' in frag.setup
    assert '"$fnm_bin" install --lts --use' in frag.setup
    assert '"$fnm_bin" default lts-latest' in frag.setup
    assert "install_npm_global corepack" in frag.setup
    assert "corepack enable yarn" in frag.setup
    assert "corepack install --global yarn@stable" in frag.setup
    assert 'eval "$(fnm env --use-on-cd --shell bash)"' in frag.bashrc


def test_dotfiles_deploy_emits_bashrc_alias_install_and_private_overlay() -> None:
    for env in ENVIRONMENTS.values():
        fragment = DotfilesDeploy().render(env)
        assert 'install_config "$DIR/.bashrc" "$HOME/.bashrc"' in fragment.setup
        assert 'install_config "$DIR/alias.sh" "$HOME/.aliases"' in fragment.setup
        assert 'private_dotfiles_installer="$HOME/repos/dotfiles-private/install.sh"' in fragment.setup
        assert '[ -r "$private_dotfiles_installer" ]' in fragment.setup
        assert 'PATH="$HOME/.local/bin:$(printenv PATH)" bash "$private_dotfiles_installer"' in fragment.setup
        assert fragment.alias == '[ -r "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/private-aliases.sh" ] && source "${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/private-aliases.sh"\n'


def test_dotfiles_deploy_sets_macos_login_locale() -> None:
    macos_profile = DotfilesDeploy().render(ENVIRONMENTS["macos"]).configs[0].content
    debian_profile = DotfilesDeploy().render(ENVIRONMENTS["debian"]).configs[0].content

    assert macos_profile.startswith('export LANG="${LANG:-en_US.UTF-8}"\n')
    assert "export LANG=" not in debian_profile


@pytest.mark.parametrize("env_name", ENVIRONMENTS)
def test_dotfiles_deploy_refreshes_private_overlay_with_local_starship(tmp_path: Path, env_name: str) -> None:
    home = tmp_path / "home"
    bundle = tmp_path / "bundle"
    for relative in (".bashrc", "alias.sh", "config/bash/bash_profile"):
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{relative}\n")

    public_starship = home / ".config/starship.toml"
    public_starship.parent.mkdir(parents=True)
    public_starship.write_text("add_newline = true\n")

    starship = home / ".local/bin/starship"
    starship.parent.mkdir(parents=True)
    starship.write_text("#!/usr/bin/env bash\nexit 0\n")
    starship.chmod(0o755)

    private_installer = home / "repos/dotfiles-private/install.sh"
    private_installer.parent.mkdir(parents=True)
    private_installer.write_text(
        '#!/usr/bin/env bash\nset -euo pipefail\ncommand -v starship >/dev/null\ngrep -Fq \'add_newline = true\' "${XDG_CONFIG_HOME:-$HOME/.config}/starship.toml"\n: > "$HOME/private-installer-ran"\n'
    )

    setup = DotfilesDeploy().render(ENVIRONMENTS[env_name]).setup
    script = f'set -euo pipefail\nDIR=$1\ninstall_config() {{ mkdir -p "$(dirname "$2")"; cp "$1" "$2"; }}\n{setup}'
    result = subprocess.run(
        ["/bin/bash", "-c", script, "_", str(bundle)],
        check=False,
        capture_output=True,
        text=True,
        env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
    )

    assert result.returncode == 0, result.stderr
    assert (home / "private-installer-ran").is_file()


def test_dotfiles_deploy_runs_last_in_every_env() -> None:
    for env in ENVIRONMENTS.values():
        assert env.components[-1].name == "dotfiles_deploy", f"{env.name}: dotfiles_deploy must run last"


def test_postgres_renders_per_os() -> None:
    for env_name in ("debian", "macos"):
        env = ENVIRONMENTS[env_name]
        frag = Postgres().render(env)
        assert frag.bashrc and "PATH" in frag.bashrc
    mac = Postgres().render(ENVIRONMENTS["macos"]).setup
    deb = Postgres().render(ENVIRONMENTS["debian"]).setup
    assert "install_package postgresql@18" in mac
    assert "add_repo apt pgdg" in deb and "postgresql-18" in deb


def test_pi_agent_setup() -> None:
    frag = PiAgent().render(ENVIRONMENTS["macos"])
    npm_lines = [line for line in frag.setup.splitlines() if line.startswith("install_npm_global ")]
    assert len(npm_lines) == 1
    assert shlex.split(npm_lines[0]) == ["install_npm_global", *_PI_GLOBAL_PACKAGES]
    assert _PI_GLOBAL_PACKAGES == (
        "@earendil-works/pi-server",
        "@earendil-works/pi-client",
        "typescript",
        "typescript-language-server",
    )
    assert "@earendil-works/pi-coding-agent" not in npm_lines[0]
    assert not set(_PI_EXTENSION_PACKAGES) & set(_PI_GLOBAL_PACKAGES)
    assert "npm uninstall" not in frag.setup
    assert "pi-web-access" not in npm_lines[0]
    pi_config_install = 'install_config_dir "$DIR/config/pi/agent" "$HOME/.pi/agent" "pi-agent" "settings.json"'
    herdr_integration_install = '"$HOME/.local/bin/herdr" integration install pi'
    assert f"pi_installer_url={_PI_INSTALLER_URL}" in frag.setup
    assert 'curl -fsSL "$pi_installer_url" -o "$pi_installer"' in frag.setup
    assert 'spawnSync("/bin/sh", [process.argv[1]]' in frag.setup
    assert "detached: true" in frag.setup
    assert 'legacy_pi_signature="pi_bin=\\"\\$node_bin/pi\\""' in frag.setup
    assert 'grep -Fq "$legacy_pi_signature"' in frag.setup
    assert 'managed-install.json" ]' in frag.setup
    assert pi_config_install in frag.setup
    assert herdr_integration_install in frag.setup
    assert frag.setup.index("managed-install.json") < frag.setup.index(pi_config_install) < frag.setup.index(herdr_integration_install)
    assert herdr_integration_install in PiAgent().render(ENVIRONMENTS["debian"]).setup
    assert herdr_integration_install not in PiAgent().render(ENVIRONMENTS["debian-docker"]).setup
    assert 'install_json_patch "$DIR/config/managed-settings/pi.json" "$HOME/.pi/agent/settings.json" 0600' in frag.setup
    assert 'install -m 0755 "$DIR/config/pi/launcher/pi.sh" "$HOME/.local/bin/pi"' not in frag.setup
    assert 'install -m 0755 "$DIR/config/pi/sandbox/pi-sandbox.sh" "$HOME/.local/bin/pi-sandbox"' in frag.setup
    assert "pi-unsafe" not in frag.setup
    assert '"$HOME/.local/bin/pi" update\n' not in frag.setup
    extension_update = '"$HOME/.local/bin/pi" update --extensions'
    assert frag.setup.count(extension_update) == 1
    assert frag.setup.index(pi_config_install) < frag.setup.index(extension_update)
    assert "GEMINI_API_KEY" in frag.secrets
    assert "GOOGLE_CLOUD_PROJECT" not in frag.secrets
    assert "GOOGLE_CLOUD_LOCATION" not in frag.secrets
    assert "EXA_API_KEY" in frag.secrets
    assert "CONTEXT7_API_KEY" in frag.secrets
    settings = next(cf for cf in frag.configs if cf.dest == "managed-settings/pi.json")
    assert settings.mode == 0o600
    configured_extensions = tuple(source.removeprefix("npm:") for source in json.loads(settings.content)["packages"] if source.startswith("npm:"))
    assert configured_extensions == _PI_EXTENSION_PACKAGES
    assert '"defaultModel": "gpt-6.1-sol"' in settings.content
    assert '"defaultThinkingLevel": "high"' in settings.content
    assert "openai/gpt-6.1-sol" in settings.content
    assert "openai/gpt-6.1-terra" in settings.content
    assert "lastChangelogVersion" not in settings.content
    assert "npm:@plannotator/pi-extension" not in settings.content
    assert "npm:pi-simplify" not in settings.content
    assert "npm:@dreki-gg/pi-context7" in settings.content
    assert "npm:@spences10/pi-lsp" in settings.content
    assert "npm:pi-edit-hooks" in settings.content
    assert "pi-lens" not in settings.content
    assert "npm:@juicesharp/rpiv-btw" in settings.content
    assert "npm:@vanillagreen/pi-web-tools" in settings.content
    assert "npm:pi-web-access" not in settings.content
    assert '"~/repos/pi-angelini"' in settings.content
    assert '"~/.local/share/steps"' in settings.content
    assert "install_npm_global ~/repos/pi-angelini" not in frag.setup
    assert 'install_config_dir "$DIR/config/pi-angelini" "$HOME/repos/pi-angelini"' in frag.setup
    dests = {cf.dest for cf in frag.configs}
    assert dests == {
        "managed-settings/pi.json",
        "pi/agent/models.json",
        "pi/agent/web-search.json",
        "pi/sandbox/pi-sandbox.sh",
        "pi/sandbox/pi-macos.sb",
    }
    assert not [d for d in dests if d.startswith("pi-angelini/")]
    agent_vendor, angelini_vendor = frag.vendors
    assert agent_vendor.source == _agent_config_root() / "pi" / "agent"
    assert agent_vendor.dest == "pi/agent"
    assert agent_vendor.include_globs[:2] == (
        "AGENTS.md",
        "agents/**",
    )
    assert "skills/**" not in agent_vendor.include_globs
    assert angelini_vendor.source == _pi_angelini_root()
    assert angelini_vendor.dest == "pi-angelini"
    assert angelini_vendor.exclude_dirs == GIT_ARTIFACTS | NODE_ARTIFACTS | PY_ARTIFACTS | frozenset({".pi-lens", ".pi-subagents", ".serena", "dist"})
    assert angelini_vendor.exclude_globs == ("package-lock.json", "pi-system-audit-plan.md", "*.test.ts")


def test_pi_agent_setup_migrates_legacy_launcher_noninteractively(tmp_path: Path) -> None:
    home = tmp_path / "home"
    bin_dir = home / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    legacy_launcher = bin_dir / "pi"
    legacy_launcher.write_text('#!/usr/bin/env bash\nnode_bin="$HOME/.local/share/fnm/aliases/default/bin"\npi_bin="$node_bin/pi"\necho \'fnm default node installation not found\'\n')
    legacy_launcher.chmod(0o755)

    fake_installer = tmp_path / "install-pi.sh"
    fake_installer.write_text(
        "#!/bin/sh\n"
        'test ! -e "$HOME/.local/bin/pi"\n'
        'mkdir -p "$HOME/.local/bin" "$HOME/.pi/agent/install"\n'
        'printf \'{"kind":"pi-managed-install"}\\n\' > "$HOME/.pi/agent/install/managed-install.json"\n'
        "cat > \"$HOME/.local/bin/pi\" <<'PI'\n"
        "#!/bin/sh\n"
        'printf \'%s\\n\' "$*" >> "$HOME/pi-calls"\n'
        "PI\n"
        'chmod 0755 "$HOME/.local/bin/pi"\n'
    )

    setup = PiAgent().render(ENVIRONMENTS["debian-docker"]).setup
    script = tmp_path / "setup.sh"
    script.write_text(
        "set -euo pipefail\n"
        'DIR="$1"\n'
        'FAKE_PI_INSTALLER="$2"\n'
        "install_package() { :; }\n"
        'install_npm_global() { printf \'%s\\n\' "$*" > "$HOME/npm-packages"; }\n'
        'ensure_dir() { mkdir -p "$1"; }\n'
        "install_config_dir() { :; }\n"
        "install_json_patch() { :; }\n"
        "install_config() { :; }\n"
        "install() { :; }\n"
        'curl() { cp "$FAKE_PI_INSTALLER" "${@: -1}"; }\n'
        "error() { printf '%s\\n' \"$*\" >&2; }\n"
        f"{setup}\n"
    )

    subprocess.run(["bash", str(script), str(tmp_path), str(fake_installer)], check=True, env={**os.environ, "HOME": str(home)})

    assert legacy_launcher.is_file()
    assert (home / ".pi/agent/install/managed-install.json").is_file()
    assert (home / "npm-packages").read_text().split() == list(_PI_GLOBAL_PACKAGES)
    assert "@earendil-works/pi-coding-agent" not in (home / "npm-packages").read_text()
    assert (home / "pi-calls").read_text() == "update --extensions\n"


def test_history_paths_remain_hidden_from_pi() -> None:
    assert ".local/share/stinkpot" in SANDBOX_HOME_POLICY.hidden_dirs
    assert ".bash_history" in SANDBOX_HOME_POLICY.hidden_files


def test_pi_agent_sandbox_aliases() -> None:
    frag = PiAgent().render(ENVIRONMENTS["macos"])
    assert 'if [ "${1-}" = update ]' in frag.alias
    assert 'pi-unsafe "$@"' in frag.alias
    assert 'pi-sandbox "$@"' in frag.alias
    assert '"$HOME/.local/bin/pi" "$@"' in frag.alias


def test_pi_agent_uses_upstream_managed_launcher() -> None:
    frag = PiAgent().render(ENVIRONMENTS["debian"])
    assert not [cf for cf in frag.configs if cf.dest == "pi/launcher/pi.sh"]
    assert _PI_INSTALLER_URL in frag.setup
    assert "node -e" in frag.setup
    assert 'PATH: process.env.HOME + "/.local/bin:" + process.env.PATH' in frag.setup


def test_pi_agent_bubblewrap_linux_only() -> None:
    assert "install_package bubblewrap" in PiAgent().render(ENVIRONMENTS["debian"]).setup
    assert "install_package bubblewrap" not in PiAgent().render(ENVIRONMENTS["macos"]).setup


def test_pi_agent_sandbox_configs() -> None:
    frag = PiAgent().render(ENVIRONMENTS["macos"])
    script = next(cf for cf in frag.configs if cf.dest == "pi/sandbox/pi-sandbox.sh")
    profile = next(cf for cf in frag.configs if cf.dest == "pi/sandbox/pi-macos.sb")
    models = next(cf for cf in frag.configs if cf.dest == "pi/agent/models.json")
    assert script.mode == 0o755
    assert script.content.count('"DOTGEN_PI_SANDBOX=1"') == 2
    assert ".doppler" in SANDBOX_HOME_POLICY.readonly_dirs
    assert ".doppler" not in SANDBOX_HOME_POLICY.hidden_dirs
    assert {
        ".ssh",
        ".gnupg",
        ".aws",
        ".azure",
        ".config/dotgen",
        ".kube",
    } <= set(SANDBOX_HOME_POLICY.hidden_dirs)
    assert ".config/gcloud" in SANDBOX_HOME_POLICY.hidden_dirs
    assert ".config/gcloud/application_default_credentials.json" not in SANDBOX_HOME_POLICY.readonly_files
    assert ".config/gh/hosts.yml" in SANDBOX_HOME_POLICY.readonly_files
    assert ".config/gh/hosts.yml" not in SANDBOX_HOME_POLICY.hidden_files
    assert ".local/share/stinkpot" in SANDBOX_HOME_POLICY.hidden_dirs
    assert ".local/share/stinkpot" not in SANDBOX_HOME_POLICY.hidden_files
    assert ".bash_history" in SANDBOX_HOME_POLICY.hidden_files
    assert ".local/share" in SANDBOX_HOME_POLICY.writable_dirs
    assert ".pi-lens" in SANDBOX_HOME_POLICY.writable_dirs
    assert {
        ".docker/config.json",
        ".config/git/credentials",
        ".config/helm/registry/config.json",
        ".config/helm/repositories.yaml",
        ".git-credentials",
        ".netrc",
        ".npmrc",
        ".pypirc",
        ".cargo/credentials",
        ".cargo/credentials.toml",
    } <= set(SANDBOX_HOME_POLICY.hidden_files)

    for path in SANDBOX_HOME_POLICY.writable_dirs:
        assert f'--bind "$HOME/{path}" "$HOME/{path}"' in script.content
        sbpl = f'(subpath (string-append (param "HOME") "/{path}"))'
        assert profile.content.count(sbpl) == 2
    for path in SANDBOX_HOME_POLICY.readonly_dirs:
        assert f'--ro-bind "$HOME/{path}" "$HOME/{path}"' in script.content
        sbpl = f'(subpath (string-append (param "HOME") "/{path}"))'
        assert profile.content.count(sbpl) == 2
    for path in SANDBOX_HOME_POLICY.readonly_files:
        assert f'--ro-bind-try "$HOME/{path}" "$HOME/{path}"' in script.content
        sbpl = f'(literal (string-append (param "HOME") "/{path}"))'
        assert profile.content.count(sbpl) == 2
    for path in SANDBOX_HOME_POLICY.hidden_dirs:
        assert f'--tmpfs "$HOME/{path}"' in script.content
        sbpl = f'(subpath (string-append (param "HOME") "/{path}"))'
        assert profile.content.count(sbpl) == 1
    for path in SANDBOX_HOME_POLICY.hidden_files:
        assert f'--ro-bind /dev/null "$HOME/{path}"' in script.content
        sbpl = f'(literal (string-append (param "HOME") "/{path}"))'
        assert profile.content.count(sbpl) == 1

    assert 'jiti_cache="$HOME/.pi-sandbox-cache/jiti"' in script.content
    assert script.content.count('"JITI_FS_CACHE=1"') == 2
    assert "_start_signing_agent" in script.content
    assert 'private_key="$HOME/.ssh/id_signing"' in script.content
    assert "trap _cleanup_signing_agent EXIT" in script.content
    assert script.content.count('"SSH_AUTH_SOCK=$SSH_AUTH_SOCK"') == 2
    assert script.content.count('"GIT_CONFIG_COUNT=1"') == 2
    assert script.content.count('"GIT_CONFIG_KEY_0=user.signingKey"') == 2
    assert script.content.count('"GIT_CONFIG_VALUE_0=key::$_SIGNING_PUBLIC_KEY"') == 2
    assert '--ro-bind "$_SIGNING_AGENT_DIR" "$_SIGNING_AGENT_DIR"' in script.content
    assert '--ro-bind "$HOME/.ssh"' not in script.content
    assert "refusing symlinked Jiti cache directory" in script.content
    assert 'herdr_clipboard_images="/tmp/herdr-clipboard-images-$(id -u)"' in script.content
    assert "refusing symlinked Herdr clipboard image directory" in script.content
    assert 'owner="$(stat -c %u "$path")"' in script.content
    assert '--ro-bind "$herdr_clipboard_images" "$herdr_clipboard_images"' in script.content
    assert 'resolv_conf="$(readlink -f /etc/resolv.conf)"' in script.content
    assert 'resolv_conf_dir="${resolv_conf%/*}"' in script.content
    assert '--dir "$resolv_conf_dir"' in script.content
    assert '--ro-bind "$resolv_conf" "$resolv_conf"' in script.content
    assert script.content.index("--ro-bind /etc /etc") < script.content.index('--ro-bind "$resolv_conf" "$resolv_conf"')
    assert 'chmod 0700 "$cache_parent"' in script.content
    assert 'chmod 0700 "$cache"' in script.content
    clipboard_bind = '--ro-bind "$herdr_clipboard_images" "$herdr_clipboard_images"'
    jiti_bind = '--bind "$jiti_cache" /tmp/jiti'
    assert script.content.index("--tmpfs /tmp") < script.content.index(clipboard_bind) < script.content.index(jiti_bind)
    assert script.content.index('herdr_clipboard_images="$(_prepare_herdr_clipboard_images "$herdr_clipboard_images")"') < script.content.rindex("env -i")
    assert script.content.index('jiti_cache="$(_prepare_jiti_cache "$jiti_cache")"') < script.content.rindex("env -i")
    assert 'transformers_cache="$memory_dir/transformers-cache"' in script.content
    assert 'transformers_cache_target="$HOME/.pi/agent/npm/node_modules/@xenova/transformers/.cache"' in script.content
    assert 'transformers_cache_target="$(npm root -g)' not in script.content
    fnm_bind = '--ro-bind "$HOME/.local/share/fnm" "$HOME/.local/share/fnm"'
    cache_bind = '--bind "$transformers_cache" "$transformers_cache_target"'
    assert script.content.index(fnm_bind) < script.content.index(cache_bind)
    assert '-D "TRANSFORMERS_CACHE=$transformers_cache_target"' in script.content
    assert '-D "HOME_PARENT=$(dirname "$HOME")"' in script.content
    assert 'tmpdir="$(_resolve_path "${TMPDIR:-/tmp}")"' in script.content
    assert '"TMPDIR=$tmpdir"' in script.content
    assert '-D "TMPDIR=$tmpdir"' in script.content
    assert '(literal (param "HOME_PARENT"))' in profile.content
    assert '(subpath (param "HOME"))' in profile.content
    assert '(subpath (param "TMPDIR"))' in profile.content
    assert '(allow file-read-data file-test-existence file-write-data\n  (subpath "/dev/fd"))' in profile.content
    assert '(subpath (param "TRANSFORMERS_CACHE"))' in profile.content
    assert 'runtime_dir="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"' in script.content
    assert '--ro-bind-try "$runtime_dir/fnm_multishells" "$runtime_dir/fnm_multishells"' in script.content
    assert '--setenv XDG_RUNTIME_DIR "$runtime_dir"' in script.content
    assert "--unshare-net" not in script.content
    assert "(allow network*)" in profile.content
    assert '(literal "/private/var/run/mDNSResponder")' in profile.content
    assert '(literal "/etc")' in profile.content
    assert '(literal "/var")' in profile.content
    assert 'bin="${FNM_DIR:-$HOME/.local/share/fnm}/aliases/default/bin"' in script.content
    assert 'node_bin="$(_fnm_default_bin)"' in script.content
    assert 'pi_bin="${PI_SANDBOX_EXECUTABLE:-$HOME/.local/bin/pi}"' in script.content
    assert script.content.index('pi_bin="${PI_SANDBOX_EXECUTABLE') < script.content.index('PATH="$node_bin:$PATH"')
    assert 'pi_bin="$(command -v pi)"' not in script.content
    assert '"$pi_bin" "$@"' in script.content
    assert "GEMINI_API_KEY=${GEMINI_API_KEY:-}" in script.content
    assert "GCP_PROJECT_ID" not in script.content
    assert "GOOGLE_CLOUD_PROJECT" not in script.content
    assert "GOOGLE_CLOUD_LOCATION" not in script.content
    assert "EXA_API_KEY=${EXA_API_KEY:-}" in script.content
    assert "CONTEXT7_API_KEY=${CONTEXT7_API_KEY:-}" in script.content
    for variable in ("HERDR_ENV", "HERDR_PANE_ID", "HERDR_SOCKET_PATH", "HERDR_BIN_PATH"):
        assert script.content.count(f'"{variable}=${{{variable}:-}}"') == 2
    assert "__SANDBOX_" not in script.content
    assert "__MACOS_" not in profile.content
    parsed_models = json.loads(models.content)
    google = parsed_models["providers"]["my-google"]
    assert google["api"] == "google-generative-ai"
    assert google["apiKey"] == "$GEMINI_API_KEY"
    assert google["models"][0]["id"] == "gemini-3.8-flash"


_VENDOR_SRC = Path(__file__).parent / "fixtures" / "vendor_src"
_AGENT_CONFIG_SRC = _VENDOR_SRC / "build" / "agent-config"
_STEPS_SRC = _VENDOR_SRC / "build" / "steps"


def _vendored(v: VendorDir, out: Path) -> dict[str, bytes]:
    _vendor_dir(v, out)
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def test_steps_root_override_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOTGEN_STEPS_ROOT", "/fixture/steps")
    assert _steps_root() == Path("/fixture/steps")
    monkeypatch.delenv("DOTGEN_STEPS_ROOT")
    assert _steps_root() == Path(steps_module.__file__).resolve().parents[4] / "steps"


def test_steps_component_vendors_and_installs_one_source_tree(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    source = tmp_path / "source"
    shutil.copytree(_STEPS_SRC, source)
    ignored_package = source / "node_modules" / "ignored" / "package.json"
    ignored_package.parent.mkdir(parents=True)
    ignored_package.write_text('{"name":"must-not-be-vendored"}\n')
    monkeypatch.setenv("DOTGEN_STEPS_ROOT", str(source))
    fragment = Steps().render(ENVIRONMENTS["macos"])

    assert fragment.setup.count('install_config_dir "$DIR/config/steps" "$HOME/.local/share/steps" "steps"') == 1
    assert fragment.setup.count('"$uv_bin" tool install --reinstall "$HOME/.local/share/steps"') == 1
    assert fragment.setup.count("npm ci --omit=dev --ignore-scripts --no-audit --no-fund") == 1
    assert "--force" not in fragment.setup
    assert 'uv_bin="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"' in fragment.setup
    assert '[ ! -x "$uv_bin" ]' in fragment.setup
    assert 'fnm_bin="$HOME/.local/share/fnm/fnm"' in fragment.setup
    assert 'eval "$("$fnm_bin" env --shell bash)"' in fragment.setup
    assert 'error "steps: npm unavailable; node_fnm must run before Steps installation"' in fragment.setup
    assert fragment.setup.index('install_config_dir "$DIR/config/steps"') < fragment.setup.index("npm ci") < fragment.setup.index('"$uv_bin" tool install')
    assert len(fragment.vendors) == 1
    vendor = fragment.vendors[0]
    assert vendor.source == source
    assert vendor.dest == "steps"
    assert vendor.include_globs == (
        "pyproject.toml",
        "README.md",
        "package.json",
        "package-lock.json",
        "src/**",
        "skills/**",
        "agents/**",
        "extensions/**",
    )
    assert vendor.exclude_dirs == GIT_ARTIFACTS | PY_ARTIFACTS | BUILD_ARTIFACTS | frozenset({"node_modules"})
    assert not vendor.exclude_globs
    assert set(_vendored(vendor, tmp_path / "vendored")) == {
        "README.md",
        "agents/steps-pipeline/scout.md",
        "extensions/steps-pipeline.ts",
        "package-lock.json",
        "package.json",
        "pyproject.toml",
        "skills/handoff/SKILL.md",
        "src/steps/cli.py",
    }


def test_agent_config_root_override_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", "/fixture/agent-config")
    assert _agent_config_root() == Path("/fixture/agent-config")
    monkeypatch.delenv("DOTGEN_AGENT_CONFIG_ROOT")
    assert _agent_config_root() == Path(agent_config_module.__file__).resolve().parents[4] / "agent_config"


def test_managed_settings_uses_override_and_canonicalizes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = tmp_path / "agent-config"
    settings = root / "settings"
    settings.mkdir(parents=True)
    (settings / "claude.managed.json").write_text('{"z":1,"nested":{"b":2,"a":1}}')
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(root))

    assert managed_settings("claude") == '{\n  "nested": {\n    "a": 1,\n    "b": 2\n  },\n  "z": 1\n}\n'


def test_pi_models_uses_agent_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = tmp_path / "agent-config"
    models = root / "pi" / "agent" / "models.json"
    models.parent.mkdir(parents=True)
    models.write_text('{"providers":{"google-vertex":{"api":"google-vertex"}}}')
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(root))

    assert json.loads(pi_models()) == {"providers": {"google-vertex": {"api": "google-vertex"}}}


@pytest.mark.parametrize("content", ["{bad", "[]", "null", '"value"', "{}\n{}\n", '{"value":NaN}', '{"value":Infinity}', '{"value":-Infinity}'])
def test_managed_settings_rejects_invalid_content(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content: str) -> None:
    root = tmp_path / "agent-config"
    path = root / "settings" / "claude.managed.json"
    path.parent.mkdir(parents=True)
    path.write_text(content)
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(root))

    with pytest.raises(ValueError, match="managed settings") as exc_info:
        managed_settings("claude")
    assert str(path) in str(exc_info.value)


def test_managed_settings_missing_patch_names_source(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = tmp_path / "agent-config"
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(root))

    with pytest.raises(FileNotFoundError) as exc_info:
        managed_settings("claude")
    assert exc_info.value.filename == str(root / "settings" / "claude.managed.json")


def test_agent_config_components_share_disjoint_filtered_namespaces(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(_AGENT_CONFIG_SRC))
    claude = ClaudeCode().render(ENVIRONMENTS["macos"])
    pi = PiAgent().render(ENVIRONMENTS["macos"])
    claude_vendor = next(vendor for vendor in claude.vendors if vendor.dest == "claude")
    pi_vendor = next(vendor for vendor in pi.vendors if vendor.dest == "pi/agent")

    assert claude_vendor.source == _AGENT_CONFIG_SRC / "claude"
    assert claude_vendor.dest == "claude"
    assert claude_vendor.include_globs == ("CLAUDE.md", "agents/*.md", "commands/review.md", "hooks/*", "skills/**")
    assert pi_vendor.source == _AGENT_CONFIG_SRC / "pi" / "agent"
    assert pi_vendor.dest == "pi/agent"
    assert pi_vendor.include_globs[:2] == (
        "AGENTS.md",
        "agents/**",
    )
    assert "skills/**" not in pi_vendor.include_globs
    assert set(_vendored(claude_vendor, tmp_path / "claude")) == {
        "CLAUDE.md",
        "agents/reviewer.md",
        "commands/review.md",
        "hooks/fixture-hook.sh",
        "skills/fixture/SKILL.md",
    }
    assert set(_vendored(pi_vendor, tmp_path / "pi")) == {
        "AGENTS.md",
        "agents/reviewer.md",
    }
    assert "README.md" not in _vendored(claude_vendor, tmp_path / "claude-again")
    assert "extensions/context7/cache/generated.json" not in _vendored(pi_vendor, tmp_path / "pi-again")
    assert len(claude.vendors) == 1
    assert {config.dest for config in claude.configs} == {"managed-settings/claude.json"}
    claude_settings = claude.configs[0]
    assert claude_settings.mode == 0o600
    managed_claude = json.loads(claude_settings.content)
    assert managed_claude["permissions"]["defaultMode"] == "auto"
    assert managed_claude["skipAutoPermissionPrompt"] is True
    assert managed_claude["skipWorkflowUsageWarning"] is True
    assert managed_claude["theme"] == "light"
    assert managed_claude["tui"] == "fullscreen"
    assert {config.dest for config in pi.configs if config.dest.startswith("pi/agent/")} == {
        "pi/agent/models.json",
        "pi/agent/web-search.json",
    }
    pi_settings = next(config for config in pi.configs if config.dest == "managed-settings/pi.json")
    assert pi_settings.mode == 0o600
    managed_pi = json.loads(pi_settings.content)
    assert managed_pi["defaultModel"] == "gpt-6.1-sol"
    assert managed_pi["defaultThinkingLevel"] == "high"
    assert "openai/gpt-6.1-terra" in managed_pi["enabledModels"]
    assert managed_pi["theme"] == "light"
    angelini = next(vendor for vendor in pi.vendors if vendor.dest == "pi-angelini")
    assert angelini.source == _pi_angelini_root()
    assert len(pi.vendors) == 2


def test_agent_config_components_fail_clearly_for_missing_namespaces(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    root = tmp_path / "missing-agent-config"
    (root / "settings").mkdir(parents=True)
    (root / "settings" / "claude.managed.json").write_text("{}\n")
    (root / "settings" / "pi.managed.json").write_text("{}\n")
    models = root / "pi" / "agent" / "models.json"
    models.parent.mkdir(parents=True)
    models.write_text("{}\n")
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(root))
    claude_vendors = ClaudeCode().render(ENVIRONMENTS["macos"]).vendors
    pi_vendor = next(vendor for vendor in PiAgent().render(ENVIRONMENTS["macos"]).vendors if vendor.dest == "pi/agent")
    models.unlink()
    models.parent.rmdir()
    (root / "pi").rmdir()
    for vendor in (*claude_vendors, pi_vendor):
        with pytest.raises(FileNotFoundError, match=f"vendor source not found: {vendor.source}"):
            _vendor_dir(vendor, tmp_path / vendor.dest)


def test_vendor_deny_list_prunes_artifacts(tmp_path: Path) -> None:
    v = VendorDir(
        source=_VENDOR_SRC,
        dest="fx",
        exclude_dirs=GIT_ARTIFACTS | NODE_ARTIFACTS | PY_ARTIFACTS | BUILD_ARTIFACTS,
    )

    assert set(_vendored(v, tmp_path / "out")) == {
        "README.md",
        "logo.bin",
        "run.sh",
        "secrets.env",
        "pkg/index.ts",
        "pkg/foo.test.ts",
    }


def test_vendor_prunes_dir_names_by_glob() -> None:
    v = VendorDir(source=_VENDOR_SRC, dest="fx", exclude_dirs=PY_ARTIFACTS)

    assert v.prunes_dir("thing.egg-info")
    assert v.prunes_dir("__pycache__")
    assert not v.prunes_dir("thing")


def test_vendor_exclude_globs_match_basename_and_path(tmp_path: Path) -> None:
    v = VendorDir(
        source=_VENDOR_SRC,
        dest="fx",
        exclude_globs=("*.test.ts", "package-lock.json", "build/**"),
    )

    assert set(_vendored(v, tmp_path / "out")) == {
        ".gitignore",
        "README.md",
        "logo.bin",
        "run.sh",
        "secrets.env",
        "pkg/index.ts",
        "pkg/thing.egg-info",
        "pkg/build/inner.js",
        "pkg/node_modules/dep.js",
    }


def test_vendor_allow_list_mode_applies_deny_rules_on_top(tmp_path: Path) -> None:
    v = VendorDir(
        source=_VENDOR_SRC,
        dest="fx",
        exclude_globs=("*.test.ts", "build/**"),
        include_globs=("pkg/**", "README.md"),
    )

    kept = set(_vendored(v, tmp_path / "out"))

    assert kept == {
        "README.md",
        "pkg/index.ts",
        "pkg/package-lock.json",
        "pkg/thing.egg-info",
        "pkg/build/inner.js",
        "pkg/node_modules/dep.js",
    }
    assert "secrets.env" not in kept


def test_vendor_preserves_exec_bit(tmp_path: Path) -> None:
    out = tmp_path / "out"

    _vendor_dir(VendorDir(source=_VENDOR_SRC, dest="fx"), out)

    assert (out / "run.sh").stat().st_mode & 0o777 == 0o755
    assert (out / "README.md").stat().st_mode & 0o777 == 0o644


def test_vendor_forces_mode_when_not_preserving(tmp_path: Path) -> None:
    out = tmp_path / "out"

    _vendor_dir(VendorDir(source=_VENDOR_SRC, dest="fx", preserve_modes=False), out)

    assert (out / "run.sh").stat().st_mode & 0o777 == 0o644


def test_vendor_copies_binary_bytes(tmp_path: Path) -> None:
    out = tmp_path / "out"

    _vendor_dir(VendorDir(source=_VENDOR_SRC, dest="fx"), out)

    copied = (out / "logo.bin").read_bytes()
    assert copied == (_VENDOR_SRC / "logo.bin").read_bytes()
    assert b"\x00" in copied


def test_vendor_missing_source_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        _vendor_dir(VendorDir(source=tmp_path / "nope", dest="fx"), tmp_path / "out")


def test_vendor_prunes_excluded_dirs_before_descent(tmp_path: Path) -> None:
    src = tmp_path / "src"
    (src / "node_modules" / "deep").mkdir(parents=True)
    (src / "node_modules" / "deep" / "dep.js").write_text("dep\n")
    (src / "keep.txt").write_text("keep\n")
    blocked = src / "node_modules"
    blocked.chmod(0o000)
    out = tmp_path / "out"
    try:
        _vendor_dir(VendorDir(source=src, dest="fx", exclude_dirs=NODE_ARTIFACTS), out)
    finally:
        blocked.chmod(0o755)

    assert {p.name for p in out.rglob("*")} == {"keep.txt"}


def test_vendor_unreadable_source_dir_raises(tmp_path: Path) -> None:
    src = tmp_path / "src"
    (src / "realdir").mkdir(parents=True)
    (src / "realdir" / "important.ts").write_text("important\n")
    (src / "keep.txt").write_text("keep\n")
    blocked = src / "realdir"
    blocked.chmod(0o000)
    try:
        with pytest.raises(PermissionError):
            _vendor_dir(VendorDir(source=src, dest="fx"), tmp_path / "out")
    finally:
        blocked.chmod(0o755)


def test_vendor_creates_dest_dir_when_filter_selects_nothing(tmp_path: Path) -> None:
    out = tmp_path / "out"

    _vendor_dir(VendorDir(source=_VENDOR_SRC, dest="fx", include_globs=("no-such-path/**",)), out)

    assert out.is_dir()
    assert list(out.iterdir()) == []


def test_fragment_merge_concatenates_vendors() -> None:
    a = VendorDir(source=_VENDOR_SRC, dest="a")
    b = VendorDir(source=_VENDOR_SRC, dest="b")

    assert Fragment().merge(Fragment()).vendors == ()
    assert Fragment(vendors=(a,)).merge(Fragment()).vendors == (a,)
    assert Fragment().merge(Fragment(vendors=(b,))).vendors == (b,)
    assert Fragment(vendors=(a,)).merge(Fragment(vendors=(b,))).vendors == (a, b)
