from dataclasses import dataclass

from dotgen.environment import Environment
from dotgen.fragment import Fragment


@dataclass(frozen=True)
class AgentIntegrations:
    name: str = "agent_integrations"

    def applies_to(self, env: Environment) -> bool:
        return True

    def render(self, env: Environment) -> Fragment:
        return Fragment(
            setup="""PATH="$HOME/.local/bin:$(printenv PATH)"
uv tool install --upgrade kwt || exit $?
kwt config set worktree.basedir "$HOME/repos/.worktrees" || exit $?
kwt config set layouts.auto_launch_on_add false || exit $?
if command -v kenn >/dev/null 2>&1; then
  kenn setup agents claude-code codex --hooks || exit $?
else
  log "Skipping Kenn agent integrations (kenn is not installed)"
fi
if command -v rex >/dev/null 2>&1; then
  rex skill setup --agent claude --agent codex || exit $?
else
  log "Skipping Rex agent integrations (rex is not installed)"
fi
""",
        )
