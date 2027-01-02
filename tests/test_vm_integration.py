from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from dotgen.registry import ENVIRONMENTS
from dotgen.render import build_env
from dotgen.vm import VmBackendUnavailable, VmHandle, vm_session

pytestmark = pytest.mark.vm

# Digest-pinned
# Refresh: `tart pull ghcr.io/cirruslabs/macos-sequoia-base:latest`,
#          capture digest via `tart fqn`, update below.
MACOS_IMAGE = "ghcr.io/cirruslabs/macos-sequoia-base@sha256:cae088989568978bcc9e5caf8eeabd02e68bf3317e765aafd5491a9db8924663"

IMAGES = {
    "debian": "debian:trixie",
    "debian-docker": "dist/debian-docker",
    "macos": MACOS_IMAGE,
}

_DEPLOY_TIMEOUT = {"debian": 900, "debian-docker": 900, "macos": 1800}
_REDEPLOY_TIMEOUT = {"debian": 600, "debian-docker": 600, "macos": 600}


def _deploy_cmd(env_name: str) -> str:
    prefix = 'eval "$(/opt/homebrew/bin/brew shellenv)" && ' if env_name == "macos" else ""
    return f"{prefix}bash /tmp/dotgen/{env_name}/setup.sh deploy"


def _stub_secrets_env(template_path: Path) -> str:
    template = template_path.read_text()
    return template.replace('=""', '="test"')


@pytest.fixture(scope="module", params=list(IMAGES), ids=["debian", "docker", "macos"])
def vm(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, VmHandle]]:
    env_name: str = request.param
    work = tmp_path_factory.mktemp(f"vm-{env_name}")
    build_env(ENVIRONMENTS[env_name], work / env_name)
    assert not (work / env_name / "artifacts").exists()

    image_spec = str(work / env_name) if env_name == "debian-docker" else IMAGES[env_name]

    tar_base = str(work / env_name)
    tar = shutil.make_archive(tar_base, "gztar", root_dir=str(work), base_dir=env_name)

    secrets_template = work / env_name / "config" / "dotgen" / "secrets.env.template"
    secrets_local = work / "secrets.env"
    secrets_local.write_text(_stub_secrets_env(secrets_template))
    if env_name == "debian-docker":
        secrets_template.write_text(secrets_local.read_text())

    try:
        with vm_session(env_name, image_spec) as handle:
            if env_name != "debian-docker":
                handle.prepare_passwordless_sudo()
            handle.push(Path(tar), "/tmp/dotgen.tar.gz")
            handle.push(secrets_local, "/tmp/secrets.env")
            handle.run("mkdir -p /tmp/dotgen && tar xzf /tmp/dotgen.tar.gz -C /tmp/dotgen")
            handle.run('mkdir -p "$HOME/.config/dotgen" && mv /tmp/secrets.env "$HOME/.config/dotgen/secrets.env"')
            handle.run(
                r'''mkdir -p "$HOME/bin" "$HOME/.local/share/stinkpot" "$HOME/.local/state/dotgen/stinkpot"
printf 'dotgen-bash-history-legacy\n' > "$HOME/.bash_history"
printf 'legacy-binary\n' > "$HOME/bin/stinkpot"
printf 'legacy-database\n' > "$HOME/.local/share/stinkpot/history.db"
printf 'legacy-wal\n' > "$HOME/.local/share/stinkpot/history.db-wal"
printf 'legacy-shm\n' > "$HOME/.local/share/stinkpot/history.db-shm"
printf 'legacy-marker\n' > "$HOME/.local/state/dotgen/stinkpot/bash-history-import-v1"
chmod 0600 "$HOME/.bash_history" "$HOME/.local/share/stinkpot/"* "$HOME/.local/state/dotgen/stinkpot/bash-history-import-v1"
chmod 0755 "$HOME/bin/stinkpot"'''
            )
            handle.run(_deploy_cmd(env_name), timeout=_DEPLOY_TIMEOUT[env_name])
            yield env_name, handle
    except VmBackendUnavailable as e:
        pytest.skip(str(e))


def _assert_debian_docker(handle: VmHandle) -> None:
    handle.assert_cmd(
        r"""
set -euo pipefail
systemctl is-enabled containerd.service
systemctl is-active containerd.service
systemctl is-enabled docker.socket
systemctl is-active docker.socket
systemctl is-enabled docker.service
systemctl is-active docker.service
[ -S /var/run/docker.sock ]
getent group docker | cut -d: -f4 | tr ',' '\\n' | grep -qx "$USER"
docker --context default info --format '{{json .SecurityOptions}}' | grep -qv rootless
docker compose version
docker buildx version
docker --context default run --rm hello-world
""",
        login=True,
    )


def test_docker_engine(vm: tuple[str, VmHandle]) -> None:
    env_name, handle = vm
    if env_name != "debian":
        pytest.skip("Docker Engine is only full Debian")
    _assert_debian_docker(handle)


def test_core_utils_installed(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    handle.assert_cmd(
        "command -v jq && command -v yq && command -v just && command -v rg && command -v fd && command -v eza && "
        "command -v bat && command -v delta && command -v tree && command -v htop && command -v btop && ast-grep --version",
        login=True,
    )


def test_shared_tooling_installed(vm: tuple[str, VmHandle]) -> None:
    env_name, handle = vm
    cmds = ["command -v kubectl", "command -v helm", "command -v starship", "command -v zoxide", "command -v gh"]
    if env_name != "debian-docker":
        cmds.append('test "$(kwt config get worktree.basedir)" = "$HOME/repos/.worktrees"')
        cmds.extend(["command -v uv", "command -v claude", "command -v terraform", "command -v terragrunt"])
    if env_name == "debian":
        cmds.append('test -x "$HOME/.local/bin/repo-refresh" && test -f "$HOME/.config/systemd/user/timers.target.wants/repo-refresh.timer"')
    handle.assert_cmd(" && ".join(cmds), login=True)


def test_fzf_bash_history_is_deployed_with_standard_bindings(vm: tuple[str, VmHandle]) -> None:
    env_name, handle = vm
    mode_command = "stat -f '%Lp'" if env_name == "macos" else "stat -c '%a'"
    handle.assert_cmd(
        rf"""
set -euo pipefail
command -v fzf
fzf --version | awk '$1 + 0 >= 0.60 {{ found=1 }} END {{ exit !found }}'
[ "$({mode_command} "$HOME/.bash_history")" = 600 ]
grep -Fx 'dotgen-bash-history-legacy' "$HOME/.bash_history"
! grep -Eqi 'tangled.org|stinkpot_install|GOTOOLCHAIN|artifacts/stinkpot' "/tmp/dotgen/{env_name}/setup.sh"
bash --noprofile --norc -ic '
  source "$HOME/.bashrc"
  [ "$HISTFILE" = "$HOME/.bash_history" ]
  [ "$HISTSIZE" = 100000 ]
  [ "$HISTFILESIZE" = 100000 ]
  [ "$HISTCONTROL" = ignoreboth ]
  shopt -q histappend
  [ "$(printf "%s\n" $FZF_CTRL_R_OPTS | grep -o -- "--no-sort" | wc -l | tr -d " ")" = 1 ]
  bind -m emacs-standard -X | grep -F "__fzf_history__"
  bind -m vi-command -X | grep -F "__fzf_history__"
  bind -m vi-insert -X | grep -F "__fzf_history__"
  bind -m emacs-standard -X | grep -F "fzf-file-widget"
  bind -m emacs-standard -s | grep -F "__fzf_cd__"
  declare -f __fzf_history__ | grep -F -- "--bind=ctrl-r:toggle-sort"
'
""",
        login=True,
    )


def test_bash_history_shares_across_processes_and_preserves_concurrent_commands(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    handle.assert_cmd(
        r"""
set -euo pipefail
history_file="$HOME/.bash_history"
command_a="dotgen-history-a-$$"
command_b="dotgen-history-b-$$"
export command_a command_b
bash --noprofile --norc -ic 'source "$HOME/.bashrc"; history -s "$command_a"; __dotgen_history_sync'
bash --noprofile --norc -ic 'source "$HOME/.bashrc"; history -n; history | grep -F "$command_a"'
(
  bash --noprofile --norc -ic 'source "$HOME/.bashrc"; history -s "$command_a-concurrent"; history -a'
) &
(
  bash --noprofile --norc -ic 'source "$HOME/.bashrc"; history -s "$command_b-concurrent"; history -a'
) &
wait
grep -F "$command_a-concurrent" "$history_file"
grep -F "$command_b-concurrent" "$history_file"
""",
        login=True,
    )


def test_helix_installed(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    handle.assert_cmd(
        "command -v hx && grep -Fq 'theme = \"base16_default_light\"' $HOME/.config/helix/config.toml",
        login=True,
    )


def test_git_config_uses_helix_and_delta(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    handle.assert_cmd(
        '[ "$(git config --global --get core.editor)" = hx ] && '
        '[ "$(git config --global --get core.pager)" = delta ] && '
        '[ "$(git config --global --get interactive.diffFilter)" = "delta --color-only" ]'
    )


def test_login_shell_sets_editor_to_hx(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    result = handle.run("echo $EDITOR", login=True)
    assert result.stdout.strip() == "hx", f"EDITOR={result.stdout!r}"


def test_login_shell_loads_kubectl_alias(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    handle.assert_cmd("alias kc", login=True)


def test_javascript_toolchain_installed(vm: tuple[str, VmHandle]) -> None:
    _, handle = vm
    handle.assert_cmd("command -v node && command -v npm && command -v yarn && yarn --version", login=True)


def test_full_addons(vm: tuple[str, VmHandle]) -> None:
    env_name, handle = vm
    if env_name == "debian-docker":
        pytest.skip("Full addons excluded from debian-docker")
    handle.assert_cmd(
        "command -v cargo && command -v fnm && command -v go && command -v aws && command -v gcloud",
        login=True,
    )
    if env_name == "macos":
        handle.assert_cmd("command -v zed", login=True)


def test_ghostty_app_installed(vm: tuple[str, VmHandle]) -> None:
    env_name, handle = vm
    if env_name != "macos":
        pytest.skip("Ghostty is only included on macos")
    handle.assert_cmd('[ -d "/Applications/Ghostty.app" ]')


def test_setup_is_idempotent(vm: tuple[str, VmHandle]) -> None:
    env_name, handle = vm
    sum_cmd = "sha256sum" if env_name != "macos" else "shasum -a 256"
    legacy = (
        ' $HOME/bin/stinkpot "${XDG_DATA_HOME:-$HOME/.local/share}/stinkpot/history.db"'
        ' "${XDG_DATA_HOME:-$HOME/.local/share}/stinkpot/history.db-wal"'
        ' "${XDG_DATA_HOME:-$HOME/.local/share}/stinkpot/history.db-shm"'
        ' "${XDG_STATE_HOME:-$HOME/.local/state}/dotgen/stinkpot/bash-history-import-v1"'
    )
    tracked = f"$HOME/.bashrc $HOME/.aliases $HOME/.gitconfig $HOME/.bash_history{legacy}"
    mtime_cmd = "stat -f '%m'" if env_name == "macos" else "stat -c '%Y'"
    before = handle.run(f"{sum_cmd} {tracked}; {mtime_cmd} $HOME/bin/stinkpot").stdout
    handle.run(_deploy_cmd(env_name), timeout=_REDEPLOY_TIMEOUT[env_name])
    after = handle.run(f"{sum_cmd} {tracked}; {mtime_cmd} $HOME/bin/stinkpot").stdout
    assert before == after, f"second setup.sh run mutated dotfiles\nbefore:\n{before}\nafter:\n{after}"
    if env_name == "debian":
        _assert_debian_docker(handle)
