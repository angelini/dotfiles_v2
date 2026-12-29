import json
import os
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from dotgen.components.codex import Codex
from dotgen.registry import ENVIRONMENTS
from dotgen.render import build_env

SCRIPT = Path(__file__).parents[1] / "src/dotgen/resources/merge_codex_settings.py"


@pytest.mark.parametrize("env_name", ["macos", "debian", "cachyos"])
def test_codex_bundle_installs_and_updates_instructions_and_skills(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env_name: str) -> None:
    root = tmp_path.resolve()
    source = root / "agent-config"
    settings = source / "settings" / "codex.managed.json"
    settings.parent.mkdir(parents=True)
    managed = {"model": "fixture-model"}
    settings.write_text(json.dumps(managed))
    skill = source / "codex" / "skills" / "fixture-skill"
    skill.mkdir(parents=True)
    instructions = source / "codex" / "AGENTS.md"
    instructions.write_text("fixture instructions\n")
    (skill / "SKILL.md").write_text("fixture skill\n")
    helper = skill / "scripts" / "helper.sh"
    helper.parent.mkdir()
    helper.write_text("#!/bin/bash\nexit 0\n")
    helper.chmod(0o755)
    excluded_skill = source / "codex" / "skills" / "supacode-cli"
    excluded_skill.mkdir()
    (excluded_skill / "SKILL.md").write_text("must not deploy\n")
    (source / "codex" / "auth.json").write_text("must not deploy\n")
    monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(source))
    env = replace(ENVIRONMENTS[env_name], components=(Codex(),))
    bundle = root / "bundle"
    build_env(env, bundle)
    assert json.loads((bundle / "config" / "managed-settings" / "codex.json").read_text()) == managed
    assert not (bundle / "config" / "codex" / "auth.json").exists()
    assert not (bundle / "config" / "codex" / "skills" / "supacode-cli").exists()

    home = root / "home"
    live = home / ".agents" / "skills"
    local_skill = live / "local" / "SKILL.md"
    local_skill.parent.mkdir(parents=True)
    local_skill.write_text("keep local skill\n")
    install = [line for line in Codex().render(env).setup.splitlines() if line.startswith(("install_config ", "install_config_dir "))]
    command = 'set -euo pipefail\nsource "$DIR/os_shim.sh"\n' + "\n".join(install)
    codex_home = home / "codex-config"
    process_env = {**os.environ, "HOME": str(home), "CODEX_HOME": str(codex_home), "DIR": str(bundle), "XDG_STATE_HOME": str(root / "state")}
    for _ in range(2):
        subprocess.run(["bash", "-c", command], env=process_env, check=True, capture_output=True, text=True)
        assert (codex_home / "AGENTS.md").read_text() == "fixture instructions\n"
        assert (live / "fixture-skill" / "SKILL.md").read_text() == "fixture skill\n"
        assert (live / "fixture-skill" / "scripts" / "helper.sh").stat().st_mode & 0o111
        assert local_skill.read_text() == "keep local skill\n"
        assert not (live / "supacode-cli").exists()
    (skill / "SKILL.md").write_text("updated skill\n")
    instructions.write_text("updated instructions\n")
    helper.unlink()
    build_env(env, bundle)
    subprocess.run(["bash", "-c", command], env=process_env, check=True, capture_output=True, text=True)
    assert (codex_home / "AGENTS.md").read_text() == "updated instructions\n"
    assert (live / "fixture-skill" / "SKILL.md").read_text() == "updated skill\n"
    assert not (live / "fixture-skill" / "scripts" / "helper.sh").exists()
    assert local_skill.read_text() == "keep local skill\n"


def test_codex_settings_merge_preserves_state_and_comments(tmp_path: Path) -> None:
    managed = {"model": "fixture-model", "preferences": {"limit": 5, "enabled": True}}
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps(managed))
    destination = tmp_path / "config.toml"
    destination.write_text('# My model\nmodel = "local-model"\n[preferences]\nlimit = 1\nlabel = "local label"\n[mcp_servers.local]\ncommand = "local-server"\n')
    for _ in range(2):
        subprocess.run([sys.executable, str(SCRIPT), str(patch), str(destination)], check=True)
        content = destination.read_text()
        assert "# My model" in content
        assert tomllib.loads(content) == {
            "model": "fixture-model",
            "preferences": {"limit": 5, "enabled": True, "label": "local label"},
            "mcp_servers": {"local": {"command": "local-server"}},
        }
        assert destination.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("existing", [None, "invalid = [", "model = 1\nmodel = 2\n"])
def test_codex_settings_creation_and_invalid_toml(tmp_path: Path, existing: str | None) -> None:
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"model": "fixture-model"}))
    destination = tmp_path / "nested/config.toml"
    if existing is not None:
        destination.parent.mkdir()
        destination.write_text(existing)
    result = subprocess.run([sys.executable, str(SCRIPT), str(patch), str(destination)], capture_output=True)
    if existing is None:
        assert result.returncode == 0, result.stderr
        assert tomllib.loads(destination.read_text()) == {"model": "fixture-model"}
    else:
        assert result.returncode != 0
        assert destination.read_text() == existing


def test_codex_settings_reject_symlink(tmp_path: Path) -> None:
    patch = tmp_path / "patch.json"
    patch.write_text("{}")
    real = tmp_path / "real.toml"
    real.write_text('model = "original"\n')
    link = tmp_path / "config.toml"
    link.symlink_to(real)
    result = subprocess.run([sys.executable, str(SCRIPT), str(patch), str(link)], capture_output=True)
    assert result.returncode != 0
    assert real.read_text() == 'model = "original"\n'
