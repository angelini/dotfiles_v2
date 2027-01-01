"""Open an existing Kata-linked workstream in the selected Rex session."""

import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys


def command(*args, timeout=6):
    home = Path.home()
    rex_bin = home / (
        "Library/Application Support/com.superlogical.rex/RexServer/Versions/"
        "Current/Rex Server.app/Contents/MacOS"
    )
    path = os.pathsep.join([os.environ.get("PATH", os.defpath), str(home / ".local/bin"), str(rex_bin)])
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env={**os.environ, "PATH": path})
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"{args[0]} failed")
    return result.stdout


def open_workstream(session, ref, agent):
    if agent not in ("", "claude", "codex"):
        raise ValueError("Choose claude or codex.")
    ref = ref.strip()
    if not ref:
        raise ValueError("Enter a Kata issue reference.")
    home = Path(os.environ.get("WORKSTREAM_HOME", "~/workstreams")).expanduser().resolve()
    skill = Path.home() / ".agents/skills/workstream/scripts/workstream.py"
    if not skill.is_file():
        skill = Path.home() / ".claude/skills/workstream/scripts/workstream.py"
    if not skill.is_file():
        raise ValueError("Install the workstream skill before opening it in Rex.")
    match = json.loads(command(sys.executable, str(skill), "--state-dir", str(home),
                               "find", "--", ref, timeout=15))
    parent = match["parent_uid"]
    issue_uids = {parent, *match["issue_uids"]}
    if match["handoff"] == "archived":
        raise ValueError(f"{match['workstream']} is archived. Restore it before opening it in Rex.")
    if match["handoff"] == "missing":
        raise ValueError(f"No saved handoff linked to {match['parent']}.")
    directory = Path(match["directory"])
    project = Path.home() / "repos" / directory.parent.name
    if not project.is_dir():
        raise ValueError(f"Primary checkout not found: {project}")

    key = str(directory.relative_to(home))
    label = f"{directory.name} · {agent}"
    legacy_labels = {
        f"{directory.name} · {client} [{issue_uid}]": f"{directory.name} · {client}"
        for issue_uid in issue_uids
        for client in ("codex", "claude")
    }
    legacy_labels.update({f"{directory.name} [{issue_uid}]": f"{directory.name} · codex"
                          for issue_uid in issue_uids})
    with (home / ".rex-open.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        registry = home / ".rex-tabs.json"
        tabs = json.loads(registry.read_text()) if registry.exists() else {}

        def remember(session_id, window_id):
            target = {"session_id": session_id, "window_id": window_id}
            if tabs.get(key) != target:
                tabs[key] = target
                pending = registry.with_suffix(".tmp")
                pending.write_text(json.dumps(tabs) + "\n")
                pending.replace(registry)
            return target

        remembered = {tabs[entry]["window_id"] for entry in issue_uids | {key} if entry in tabs}
        sessions = json.loads(command("rex", "ls", "--json"))["sessions"]
        for target in [session, *(item["session_id"] for item in sessions if item["session_id"] != session)]:
            windows = json.loads(command("rex", "window", "ls", "-s", target, "--json"))
            for window in windows["windows"]:
                window_id = window["window_id"]
                short_label = legacy_labels.get(window["label"])
                if window_id not in remembered and short_label is None:
                    continue
                process = json.loads(command(
                    "rex", "block", "call", "-s", target, "-b", window["focused_block_id"], "process"
                ))
                if process.get("child"):
                    destination = remember(target, window_id)
                    if short_label is not None:
                        command("rex", "window", "rename", "-s", target, window_id, short_label)
                    command("rex", "focus", "-s", target, window_id)
                    print(json.dumps(destination))
                    return
        if not agent:
            print("choose agent")
            return
        binding = shlex.join(["--project", str(project), "--workstream", directory.name, "resume", "--bind"])
        prompt = (
            f"Use the workstream skill and run its script with {binding}. "
            f"Gather brief read-only context from the handoff and current Kata parent {match['parent']}. "
            "The local chat binding is the only authorized write. Do not edit files, save a handoff, "
            "claim or update issues, or begin implementation. Briefly report the current state, "
            "then wait for my instructions."
        )
        launch = [agent]
        if agent == "codex":
            fnm = shutil.which("fnm") or shutil.which(str(Path.home() / ".local/share/fnm/fnm"))
            if fnm:
                launch = [fnm, "exec", "--using", "default", agent]
        else:
            claude = shutil.which(agent) or shutil.which(str(Path.home() / ".local/bin/claude"))
            if not claude:
                raise ValueError("Claude Code executable not found.")
            launch = [claude]
        created = json.loads(command(
            "rex", "window", "new", "-s", session, "-c", str(project),
            "--json", label, "--", *launch, prompt
        ))
        print(json.dumps(remember(session, created["window_id"])))


if __name__ == "__main__":
    try:
        open_workstream(*sys.argv[1:])
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
