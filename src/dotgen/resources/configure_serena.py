"""Update Serena settings and startup hooks without replacing user-owned configuration."""

import io
import json
import os
import tempfile
from pathlib import Path

from ruamel.yaml import YAML

CLAUDE_REMINDER = "~/.claude/hooks/serena-reminder.sh"
CODEX_ACTIVATE = "serena-hooks activate --client=codex"


def save(path: Path, content: str) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to replace symlink {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        stream.write(content)
    os.replace(stream.name, path)


def configure_serena(path: Path) -> None:
    yaml = YAML()
    yaml.preserve_quotes = True
    settings = yaml.load(path)
    modes = settings.get("base_modes") or []
    if settings.get("agent_interface") == "tools" and "editing" not in modes:
        return
    settings["agent_interface"] = "tools"
    # The stock editing prompt instructs clients to call tools omitted from our context.
    if "editing" in modes:
        modes.remove("editing")
    output = io.StringIO()
    yaml.dump(settings, output)
    save(path, output.getvalue())


def configure_hooks(path: Path, *, codex: bool) -> None:
    settings = json.loads(path.read_text()) if path.exists() else {}
    groups = settings.setdefault("hooks", {}).setdefault("SessionStart", [])
    commands = [hook.get("command") for group in groups for hook in group["hooks"]]
    if codex:
        if CODEX_ACTIVATE in commands:
            return
        hook = {"type": "command", "command": CODEX_ACTIVATE, "statusMessage": "Activating Serena project", "timeout": 5}
        groups.append({"matcher": "startup|resume", "hooks": [hook]})
    else:
        if CLAUDE_REMINDER not in commands:
            return
        for group in groups:
            group["hooks"] = [hook for hook in group["hooks"] if hook.get("command") != CLAUDE_REMINDER]
        groups[:] = [group for group in groups if group["hooks"]]
        if not groups:
            del settings["hooks"]["SessionStart"]
        if not settings["hooks"]:
            del settings["hooks"]
    save(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    home = Path.home()
    configure_serena(Path(os.environ.get("SERENA_HOME", home / ".serena")) / "serena_config.yml")
    configure_hooks(home / ".claude/settings.json", codex=False)
    configure_hooks(Path(os.environ.get("CODEX_HOME", home / ".codex")) / "hooks.json", codex=True)
