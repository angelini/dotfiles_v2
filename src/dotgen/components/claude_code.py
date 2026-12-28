from dataclasses import dataclass
from pathlib import Path

from dotgen.components.agent_config import _agent_config_root, managed_settings  # pyright: ignore[reportPrivateUsage]
from dotgen.environment import Environment
from dotgen.fragment import ConfigFile, Fragment
from dotgen.vendor import VendorDir

_SETUP = r"""export PATH="$HOME/.local/bin:$PATH"
install_script claude https://claude.ai/install.sh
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
_register_serena_mcp() {
  if ! bin_exists claude; then
    return 0
  fi
  if [ -f "$HOME/.claude.json" ] && jq -e '.mcpServers.serena // empty' "$HOME/.claude.json" >/dev/null 2>&1; then
    if jq -e '.mcpServers.serena | .command == "serena" and .args == ["start-mcp-server", "--context", "dotgen-symbols", "--project-from-cwd"]' "$HOME/.claude.json" >/dev/null 2>&1; then
      return 0
    fi
    claude mcp remove serena -s user
  fi
  claude mcp add serena -s user -- serena start-mcp-server --context dotgen-symbols --project-from-cwd
}
install_config_dir "$DIR/config/claude" "$HOME/.claude" "claude" "settings.json"
install_json_patch "$DIR/config/managed-settings/claude.json" "$HOME/.claude/settings.json" 0600
_install_serena
_register_serena_mcp
"""


@dataclass(frozen=True)
class ClaudeCode:
    name: str = "claude_code"

    def applies_to(self, env: Environment) -> bool:
        return True

    def render(self, env: Environment) -> Fragment:
        return Fragment(
            setup=_SETUP,
            configs=(
                ConfigFile(dest="managed-settings/claude.json", content=managed_settings("claude"), mode=0o600),
                *(ConfigFile(dest=f"serena/{name}", content=(Path(__file__).parents[1] / "resources" / name).read_text()) for name in ("serena-symbols.yml", "configure_serena.py")),
            ),
            vendors=(
                VendorDir(
                    source=_agent_config_root() / "claude",
                    dest="claude",
                    include_globs=("CLAUDE.md", "agents/*.md", "commands/review.md", "hooks/*", "skills/**"),
                ),
            ),
        )
