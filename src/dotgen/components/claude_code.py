from dataclasses import dataclass

from dotgen.components.agent_config import _agent_config_root, managed_settings  # pyright: ignore[reportPrivateUsage]
from dotgen.environment import Environment
from dotgen.fragment import ConfigFile, Fragment
from dotgen.vendor import VendorDir

_SETUP = r"""export PATH="$HOME/.local/bin:$PATH"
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
                ConfigFile(dest="managed-settings/claude.json", content=managed_settings("claude", target_os=env.os), mode=0o600),
            ),
            vendors=(
                VendorDir(
                    source=_agent_config_root() / "claude",
                    dest="claude",
                    include_globs=("CLAUDE.md", "agents/*.md", "commands/review.md", "hooks/*", "skills/**"),
                ),
            ),
        )
