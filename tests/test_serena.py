import json
from pathlib import Path

from ruamel.yaml import YAML

from dotgen.resources.configure_serena import CLAUDE_REMINDER, CODEX_ACTIVATE, configure_hooks, configure_serena


def test_serena_migrates_settings_without_losing_local_state(tmp_path: Path) -> None:
    path = tmp_path / "serena_config.yml"
    path.write_text("# local settings\nagent_interface: REPL\nbase_modes: [interactive, editing]\nprojects: [/work/project]\n")
    configure_serena(path)
    migrated = path.read_text()
    configure_serena(path)
    assert path.read_text() == migrated
    assert "# local settings" in migrated
    assert YAML(typ="safe").load(migrated) == {"agent_interface": "tools", "base_modes": ["interactive"], "projects": ["/work/project"]}


def test_startup_hooks_preserve_unrelated_commands_and_do_not_duplicate(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    local = {"type": "command", "command": "rex session-start"}
    group = {"hooks": [local, {"type": "command", "command": CLAUDE_REMINDER}]}
    path.write_text(json.dumps({"hooks": {"SessionStart": [group]}, "theme": "light"}))
    for _ in range(2):
        configure_hooks(path, codex=False)
    settings = json.loads(path.read_text())
    assert settings == {"hooks": {"SessionStart": [{"hooks": [local]}]}, "theme": "light"}
    for _ in range(2):
        configure_hooks(path, codex=True)
    groups = json.loads(path.read_text())["hooks"]["SessionStart"]
    assert [h["command"] for g in groups for h in g["hooks"]] == [local["command"], CODEX_ACTIVATE]
    assert groups[1]["matcher"] == "startup|resume"


def test_serena_context_leaves_file_operations_to_the_client() -> None:
    path = Path(__file__).parents[1] / "src/dotgen/resources/serena-symbols.yml"
    context = YAML(typ="safe").load(path)
    tools = set(context["fixed_tools"])
    assert {"initial_instructions", "activate_project", "find_symbol", "find_referencing_symbols", "get_symbols_overview"} <= tools
    assert not tools.intersection({"serena_repl", "execute_shell_command", "read_file", "create_text_file", "replace_content", "search_for_pattern"})
    assert context["structured_tool_output"] is False
