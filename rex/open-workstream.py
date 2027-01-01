"""Open or prepare a Kata workstream in the selected Rex session."""

import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from urllib.parse import urlsplit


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


def launch_agent(session, project, label, agent, prompt):
    launch = [agent]
    if agent == "codex":
        fnm = shutil.which("fnm") or shutil.which(str(Path.home() / ".local/share/fnm/fnm"))
        if fnm:
            launch = [fnm, "exec", "--using", "default", agent]
    elif agent == "claude":
        claude = shutil.which(agent) or shutil.which(str(Path.home() / ".local/bin/claude"))
        if not claude:
            raise ValueError("Claude Code executable not found.")
        launch = [claude]
    else:
        raise ValueError("Choose claude or codex.")
    created = json.loads(command(
        "rex", "window", "new", "-s", session, "-c", str(project),
        "--json", label, "--", *launch, prompt
    ))
    return {"session_id": session, "window_id": created["window_id"]}


def find_workstream(home, ref):
    skill = Path.home() / ".agents/skills/workstream/scripts/workstream.py"
    if not skill.is_file():
        skill = Path.home() / ".claude/skills/workstream/scripts/workstream.py"
    if not skill.is_file():
        raise ValueError("Install the workstream skill before using it in Rex.")
    return json.loads(command(sys.executable, str(skill), "--state-dir", str(home),
                              "find", "--", ref, timeout=15))


def workstream_home():
    return Path(os.environ.get("WORKSTREAM_HOME", "~/workstreams")).expanduser().resolve()


def track_workstream(session, issue, project="", agent=""):
    issue = issue.strip()
    if issue.startswith("https://"):
        url = urlsplit(issue)
        parts = url.path.split("/")
        if url.netloc != "linear.app" or parts[1:3] != ["limrun", "issue"] or len(parts) < 4:
            raise ValueError("Enter a Limrun Linear issue URL or ID.")
        issue = parts[3]
    issue = issue.upper()
    if not re.fullmatch(r"LIM-[0-9]+", issue):
        raise ValueError("Enter a Limrun Linear issue URL or ID.")
    try:
        match = find_workstream(workstream_home(), issue)
    except ValueError as error:
        if str(error) != f"workstream: No Kata issue found for {issue}.":
            raise
        match = None
    if match and match["handoff"] == "archived":
        raise ValueError(f"{match['workstream']} is archived. Restore it before opening it in Rex.")
    if match and match["handoff"] == "active":
        print(json.dumps({"status": "open", "issue": issue, "workstream": match["workstream"]}))
        return

    linked_repo = match["repository"] if match else None
    default_project = Path.home() / "repos" / (linked_repo or "limrun")
    if not project or not agent:
        print(json.dumps({"status": "setup", "issue": issue, "project": str(default_project)}))
        return
    project = Path(command("git", "-C", str(Path(project).expanduser()),
                           "rev-parse", "--show-toplevel").strip())
    if linked_repo and project.name != linked_repo:
        raise ValueError(f"{issue} is linked to the {linked_repo} checkout.")
    prompt = (
        f"Use the workstream skill to track Linear issue {issue} in Kata. "
        f"The selected primary checkout is {shlex.quote(str(project))}. "
        "Read the Linear ticket and comments, check for existing Kata work, use workstream track "
        "to set up the parent and initial handoff, and create independently verifiable Kata steps if needed. "
        "Leave the chat unbound, leave tasks unclaimed, and wait after reporting the workstream and Kata refs."
    )
    if match and match["workstream"]:
        prompt += f" Use the existing workstream slug {shlex.quote(match['workstream'])}."
    print(json.dumps(launch_agent(session, project, f"Track {issue} · {agent}", agent, prompt)))


def open_workstream(session, ref, agent):
    if agent not in ("", "claude", "codex"):
        raise ValueError("Choose claude or codex.")
    ref = ref.strip()
    if not ref:
        raise ValueError("Enter a Kata issue reference.")
    home = workstream_home()
    match = find_workstream(home, ref)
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
        created = launch_agent(session, project, label, agent, prompt)
        print(json.dumps(remember(session, created["window_id"])))


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["--track"]:
            track_workstream(*sys.argv[2:])
        else:
            open_workstream(*sys.argv[1:])
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
