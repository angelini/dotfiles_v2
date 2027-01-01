"""Open an existing Kata-linked workstream in the selected Rex session."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys


def command(*args, missing_ok=False):
    home = Path.home()
    rex_bin = home / (
        "Library/Application Support/com.superlogical.rex/RexServer/Versions/"
        "Current/Rex Server.app/Contents/MacOS"
    )
    path = os.pathsep.join([os.environ.get("PATH", os.defpath), str(home / ".local/bin"), str(rex_bin)])
    result = subprocess.run(args, capture_output=True, text=True, timeout=6, env={**os.environ, "PATH": path})
    if missing_ok and result.returncode == 4:
        return None
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"{args[0]} failed")
    return result.stdout


def resolve_issue(ref):
    if "#" in ref:
        return ref, json.loads(command("kata", "show", "--json", "--", ref))
    projects = json.loads(command("kata", "projects", "list", "--json"))["projects"]
    refs = [f"{project['name']}#{ref}" for project in projects]

    def lookup(qualified):
        result = command("kata", "show", "--json", "--", qualified, missing_ok=True)
        return qualified, result

    with ThreadPoolExecutor() as pool:
        matches = [(qualified, result) for qualified, result in pool.map(lookup, refs) if result]
    if not matches:
        raise ValueError(f"No Kata issue found for {ref}.")
    if len(matches) != 1:
        choices = ", ".join(qualified for qualified, _ in matches)
        raise ValueError(f"Use a qualified Kata reference: {choices}.")
    qualified, result = matches[0]
    return qualified, json.loads(result)


def open_workstream(session, ref, agent):
    if agent not in ("", "claude", "codex"):
        raise ValueError("Choose claude or codex.")
    ref = ref.strip()
    if not ref:
        raise ValueError("Enter a Kata issue reference.")
    ref, issue = resolve_issue(ref)
    uid = issue["issue"]["uid"]
    parent = next(
        (link["to"]["uid"] for link in issue["links"] or []
         if link["type"] == "parent" and link["from"]["uid"] == uid),
        uid,
    )
    home = Path(os.environ.get("WORKSTREAM_HOME", "~/workstreams")).expanduser()
    matches = set()
    for base in (home, home / ".state"):
        for association in base.glob("*/*/kata.json"):
            if association.parent.parent.name.startswith("."):
                continue
            if json.loads(association.read_text())["uid"] in (uid, parent):
                matches.add(home / association.parent.parent.name / association.parent.name)
    if len(matches) != 1:
        raise ValueError(f"Expected one local workstream linked to {ref}; found {len(matches)}.")
    directory = matches.pop()
    if (directory / ".archived").exists():
        raise ValueError(f"{directory.name} is archived. Restore it before opening it in Rex.")
    if not (directory / "current.md").is_file():
        raise ValueError(f"No saved handoff in {directory}.")
    project = Path.home() / "repos" / directory.parent.name
    if not project.is_dir():
        raise ValueError(f"Primary checkout not found: {project}")

    key = str(directory.relative_to(home))
    label = f"{directory.name} · {agent}"
    legacy_labels = {
        f"{directory.name} · {client} [{issue_uid}]": f"{directory.name} · {client}"
        for issue_uid in {uid, parent}
        for client in ("codex", "claude")
    }
    legacy_labels.update({f"{directory.name} [{issue_uid}]": f"{directory.name} · codex"
                          for issue_uid in {uid, parent}})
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

        remembered = {tabs[entry]["window_id"] for entry in (key, parent, uid) if entry in tabs}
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
            f"Gather brief read-only context from the handoff and current Kata issue {ref}. "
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
