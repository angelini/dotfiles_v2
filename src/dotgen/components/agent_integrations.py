import plistlib
from dataclasses import dataclass
from pathlib import Path

from dotgen.environment import Environment
from dotgen.fragment import ConfigFile, Fragment
from dotgen.types import OS

_REFRESH_SETUP = """install_config "$DIR/config/repo-refresh/command" "$HOME/.local/bin/repo-refresh" || exit $?
chmod 755 "$HOME/.local/bin/repo-refresh" || exit $?
if [ ! -e "$HOME/.config/repo-refresh" ]; then
  install_config "$DIR/config/repo-refresh/repos" "$HOME/.config/repo-refresh" || exit $?
fi
"""

_SYSTEMD_SETUP = """units="$HOME/.config/systemd/user"
for unit in repo-refresh.service repo-refresh.timer; do
  install_config "$DIR/config/repo-refresh/$unit" "$units/$unit" || exit $?
done
if systemctl --user show-environment >/dev/null 2>&1; then
  systemctl --user daemon-reload || exit $?
  systemctl --user enable --now repo-refresh.timer || exit $?
else
  ensure_dir "$units/timers.target.wants" || exit $?
  ln -sfn ../repo-refresh.timer "$units/timers.target.wants/repo-refresh.timer" || exit $?
  log "Enabled repo-refresh.timer for the next user session"
fi
"""

_SERVICE = """[Unit]
Description=Fast-forward configured Git checkouts

[Service]
Type=oneshot
ExecStart=%h/.local/bin/repo-refresh
"""

_TIMER = """[Unit]
Description=Refresh Git checkouts every five minutes

[Timer]
OnActiveSec=1s
OnUnitActiveSec=5min
AccuracySec=1s

[Install]
WantedBy=timers.target
"""

_LAUNCHD_SETUP = """label=local.repo-refresh
plist="$HOME/Library/LaunchAgents/$label.plist"
ensure_dir "$HOME/Library/LaunchAgents" || exit $?
plutil -insert Program -string "$HOME/.local/bin/repo-refresh" -o "$plist" "$DIR/config/repo-refresh/agent.plist" || exit $?
domain="gui/$(id -u)"
if launchctl print "$domain" >/dev/null 2>&1; then
  if launchctl print "$domain/$label" >/dev/null 2>&1; then
    launchctl bootout "$domain/$label" || exit $?
  fi
  launchctl bootstrap "$domain" "$plist" || exit $?
fi
"""


@dataclass(frozen=True)
class AgentIntegrations:
    name: str = "agent_integrations"

    def applies_to(self, env: Environment) -> bool:
        return True

    def render(self, env: Environment) -> Fragment:
        base = Fragment(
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

        if env.os == OS.MACOS:
            agent = {
                "Label": "local.repo-refresh",
                "ProgramArguments": ["repo-refresh", "--log"],
                "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
                "RunAtLoad": True,
                "StartInterval": 300,
            }
            setup = _LAUNCHD_SETUP
            scheduler = (ConfigFile(dest="repo-refresh/agent.plist", content=plistlib.dumps(agent).decode()),)
        else:
            setup = _SYSTEMD_SETUP
            scheduler = (
                ConfigFile(dest="repo-refresh/repo-refresh.service", content=_SERVICE),
                ConfigFile(dest="repo-refresh/repo-refresh.timer", content=_TIMER),
            )
        return base.merge(
            Fragment(
                setup=_REFRESH_SETUP + setup,
                configs=(
                    ConfigFile(dest="repo-refresh/command", content=(Path(__file__).parents[1] / "resources/repo-refresh").read_text()),
                    ConfigFile(
                        dest="repo-refresh/repos",
                        content="""# One checkout per line, absolute or relative to home
repos/deploy-production
repos/deploy-non-prod
""",
                    ),
                    *scheduler,
                ),
            )
        )
