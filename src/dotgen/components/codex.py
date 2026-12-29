from dataclasses import dataclass
from pathlib import Path

from dotgen.components.agent_config import _agent_config_root, managed_settings  # pyright: ignore[reportPrivateUsage]
from dotgen.environment import Environment
from dotgen.fragment import ConfigFile, Fragment
from dotgen.vendor import VendorDir

_SERENA_SETUP = r"""_install_serena() {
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
"""


@dataclass(frozen=True)
class Codex:
    name: str = "codex"

    def applies_to(self, env: Environment) -> bool:
        return True

    def render(self, env: Environment) -> Fragment:
        return Fragment(
            setup=_SERENA_SETUP + "install_npm_global @openai/codex\n"
            'install_config "$DIR/config/codex/AGENTS.md" "${CODEX_HOME:-$HOME/.codex}/AGENTS.md"\n'
            'install_config_dir "$DIR/config/codex/skills" "$HOME/.agents/skills" "codex-skills"\n'
            'uv run --no-project --python 3.12 --with tomlkit==0.15.3 python "$DIR/config/codex/merge-settings.py" '
            '"$DIR/config/managed-settings/codex.json" "${CODEX_HOME:-$HOME/.codex}/config.toml"\n',
            configs=(
                *(ConfigFile(dest=f"serena/{name}", content=(Path(__file__).parents[1] / "resources" / name).read_text()) for name in ("serena-symbols.yml", "configure_serena.py")),
                ConfigFile(dest="codex/AGENTS.md", content=(_agent_config_root() / "codex" / "AGENTS.md").read_text()),
                ConfigFile(dest="managed-settings/codex.json", content=managed_settings("codex"), mode=0o600),
                ConfigFile(dest="codex/merge-settings.py", content=(Path(__file__).parents[1] / "resources" / "merge_codex_settings.py").read_text()),
            ),
            vendors=(
                VendorDir(
                    source=_agent_config_root() / "codex" / "skills",
                    dest="codex/skills",
                    exclude_dirs=frozenset({"supacode-cli"}),
                ),
            ),
        )
