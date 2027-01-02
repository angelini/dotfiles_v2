# dotfiles_v2

A Python build system that emits per-environment Bash bundles for fresh-machine bootstrap.

## Artifact policy

Artifacts are built on the owner's macOS machine and transferred directly to each target. They are never uploaded, published, or hosted. Bundles contain personal configuration and should be treated as private. Transfer secrets separately.

## Build on macOS

Keep `dotfiles_v2` and `agent_config` as siblings or set `DOTGEN_AGENT_CONFIG_ROOT` to the agent configuration checkout.

```bash
just build-all          # all envs → dist/<env>/ + dist/<env>.tar.gz
just build debian       # dist/debian/ + dist/debian.tar.gz
just list               # known envs
just clean              # rm -rf dist
```

`just ci` runs the full chain: `lint typecheck test build-all shellcheck`.

`just install <env>` refreshes package metadata and upgrades installed packages before installing components: `apt-get update` and `apt-get upgrade -y` on Debian (including debian-docker), `brew update` and plain `brew upgrade` on macOS, and `pacman -Syu --noconfirm` on CachyOS. Homebrew uses its default checks for self-updating casks; the installer does not enable `--greedy`.

### VM integration tests

VM tests are opt-in and require access to the selected virtualization backend from the macOS shell.

| Recipe | Host requirements |
| --- | --- |
| `just test-vm debian` | `just`, `uv`, and a running OrbStack installation exposing `orb` |
| `just test-vm debian-docker` | `just`, `uv`, `docker`, and a reachable Docker daemon (normally OrbStack on this Mac) |
| `just test-vm macos` | Apple Silicon, `just`, `uv`, `tart`, `sshpass`, `ssh`, `scp`, and the digest-pinned image from `tests/test_vm_integration.py` already present under `~/.tart/cache/OCIs/` |

Check the selected backend from the same unsandboxed shell that will run the test:

```bash
command -v just uv
command -v orb && orb list                    # Debian VM
command -v docker && docker info               # Debian container
command -v tart sshpass ssh scp                # macOS VM
test "$(uname -m)" = arm64
```

A bare `pytest` executable is not required; `uv run pytest` uses the project development dependency.

### Shared Bash secrets

Interactive Bash sessions, including login terminals and interactive SSH sessions, source `${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env` and export all its values. Add shell-compatible assignments there (for example, `EBAY_APP_ID='...'`, `EXA_API_KEY='...'`, `CONTEXT7_API_KEY='...'`, and `GEMINI_API_KEY='...'`); no Bash configuration or key registry change is needed. Keep the file private (`chmod 600`) and trusted: it is sourced as shell code, not parsed as data. Every child command inherits these secrets.

After deploying the updated Bash configuration, open a new terminal or run `source ~/.bashrc` to load edits in an existing interactive shell. Missing or unreadable secrets files are silently skipped. Non-interactive scripts inherit their parent's exported values but do not reload the file; `BASH_ENV` is not configured. The `send-secrets` command still transfers only component-declared keys; additional local keys need separate transfer when required on another host.

### Native Bash and fzf history

Interactive Bash stores plaintext history in `~/.bash_history` with `HISTSIZE=100000`, `HISTFILESIZE=100000`, `HISTCONTROL=ignoreboth`, and `histappend`. Setup creates the file with mode `0600` or tightens an existing regular file without truncating it; unsafe symlink and non-regular paths stop deployment. `ignoreboth` omits commands beginning with a space and immediate duplicates, but it is not secret detection or redaction.

At every prompt, Bash appends new commands with `history -a` and loads peer additions with `history -n`. This gives already-running shells prompt-bound, best-effort sharing; simultaneous writers can still interleave, duplicate, or lose unflushed commands.

The package-managed standard `fzf --bash` integration supplies `Ctrl-R`, plus its deliberate `Ctrl-T` file picker and `Alt-C` directory picker bindings. `Ctrl-R` starts newest-first with exact newest-preserving deduplication and the current command line as its query; one `--no-sort` is added while retaining fzf's `Ctrl-R` toggle-sort action. A selection replaces or inserts into the command line without submitting it. If fzf is unavailable, shell startup warns once and leaves native `Ctrl-R` unchanged while persistent history and prompt synchronization remain active.

Legacy rollback data is intentionally inert and untouched: `~/bin/stinkpot`, `${XDG_DATA_HOME:-$HOME/.local/share}/stinkpot/history.db` and its `-wal`/`-shm` siblings, and `${XDG_STATE_HOME:-$HOME/.local/state}/dotgen/stinkpot/bash-history-import-v1`. Bash history starts from the existing `~/.bash_history`. Permanent deletion of legacy data is a manual owner action.

## Prepare fresh Debian

The generated setup must run as a regular user with sudo, never as root. From the initial administrative shell, create that user if the Debian installer did not already create one:

```bash
apt-get update
apt-get install -y sudo curl ca-certificates tar gzip openssh-server
adduser <user>
usermod -aG sudo <user>
systemctl enable --now ssh
```

Root is used only for this initial OS preparation. Start a login shell as the deployment user and verify the prerequisites:

```bash
su - <user>
sudo -v
curl --version
tar --version
```

If a sudo-capable user already exists, install the prerequisite packages and skip user creation.

## Deploy Debian from the Mac

Build and transfer the sanitized bundle directly from the Mac, then explicitly send the selected environment's secrets:

```bash
just build debian
scp dist/debian.tar.gz <user>@<host>:
uv run python -m dotgen send-secrets debian <user>@<host> --from-file
ssh <user>@<host>
```

`--from-file` without a path reads `${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env` on the Mac. An explicit file or exported process-environment values can be used instead:

```bash
uv run python -m dotgen send-secrets debian <user>@<host> --from-file ~/path/to/secrets.env
uv run python -m dotgen send-secrets debian <user>@<host> --from-env
```

Values used by `--from-env` must be exported. Only keys declared by components in the selected environment are sent. The command uses the caller's normal OpenSSH configuration and host-key verification, and atomically installs a mode-`0600` `~/.config/dotgen/secrets.env` under a mode-`0700` directory.

Once secrets exist on the target, rebuild, transfer, extract, and deploy in one command:

```bash
just deploy debian <user>@<host>
```

The command replaces any previously extracted `debian/` bundle, allocates a remote TTY for `sudo -v`, and removes the transferred archive after a successful deployment.

Real values never enter `dist/<env>/` or `dist/<env>.tar.gz`. To provision manually or from a password manager instead, extract the bundle and prepare the target file from its sanitized template:

```bash
tar xzf debian.tar.gz
mkdir -p ~/.config/dotgen
chmod 700 ~/.config/dotgen
cp debian/config/dotgen/secrets.env.template ~/.config/dotgen/secrets.env
chmod 600 ~/.config/dotgen/secrets.env
$EDITOR ~/.config/dotgen/secrets.env
```

Populate manual files using single-line `KEY="value"` entries. Git name and email are required; API keys are needed for their corresponding services. Deployment aborts if the file is absent or a required template value is empty.

On Debian, extract the bundle if needed, run it, then start a new login shell:

```bash
tar xzf debian.tar.gz
bash debian/setup.sh deploy
rm debian.tar.gz
exec bash -l
```

The setup preflights non-root execution and sudo authentication before making changes. To install a locally built bundle on the Mac, run `just install macos`.

## Prepare and deploy CachyOS

### Supported target and prerequisites

The supported target is a current rolling CachyOS installation identified by `ID=cachyos` and `ID_LIKE=arch` in `/etc/os-release`, on `x86_64`. The tested release snapshot, kernel, desktop session, Pacman version, and optional Shelly UI version are recorded in [`docs/cachyos/live-validation.md`](docs/cachyos/live-validation.md). Other Arch-derived distributions and CachyOS on other architectures are unsupported.

Run deployment as a regular, sudo-capable user, never as root. The host must provide Pacman, systemd as PID 1, logind and a reachable user manager, cgroup v2, SSH for remote deployment, and `tar`/gzip for bundle extraction. Shelly is installed by the workstation profile for interactive package management, but deployment automation uses Pacman directly. Run the checked-in secret-free preflight:

```bash
bash docs/cachyos/live-preflight.sh
```

The script prints package versions and sanitized PASS/FAIL results, validates subordinate IDs without printing their values, and exits nonzero on a deployment blocker.

Before enabling rootless Docker, an administrator must inspect `/etc/subuid` and `/etc/subgid` and allocate exactly one non-overlapping UID and GID range of at least 65536 IDs to the deployment user. Dotgen validates but never allocates or repairs these ranges:

```bash
id
getsubids "$USER"
cat /etc/subuid
cat /etc/subgid
# Example only; choose unused START-END values after reviewing all allocations.
sudo usermod --add-subuids START-END "$USER"
sudo usermod --add-subgids START-END "$USER"
```

Also inspect rootful Docker before deployment:

```bash
systemctl is-enabled docker.service docker.socket || true
systemctl is-active docker.service docker.socket || true
sudo stat /var/run/docker.sock 2>/dev/null || true
docker context ls 2>/dev/null || true
```

Stop and remediate any active rootful service, root-owned socket, overlapping subordinate IDs, or partial rootless installation manually. Do not bypass the setup checks.

### Package and artifact policy

CachyOS repository packages use explicit `pacman -S --needed --noconfirm` operations, and deployment performs a full `pacman -Syu --noconfirm` rather than a database-only refresh. Dotgen does not install or update AUR packages unattended. Yq, Google Cloud CLI, Doppler, and the rootless Docker launcher use versioned upstream artifacts with pinned SHA-256 digests; Shelly remains available for interactive use. The complete source, version, and verification-command matrix is in [`docs/cachyos/package-sources.md`](docs/cachyos/package-sources.md).

### Build, secrets, transfer, and activation

Build output is `dist/cachyos/` plus `dist/cachyos.tar.gz`:

```bash
just build cachyos
uv run python -m dotgen send-secrets cachyos <user>@<host> --from-file
just deploy cachyos <user>@<host>
```

`send-secrets --from-file` defaults to `${XDG_CONFIG_HOME:-$HOME/.config}/dotgen/secrets.env` on the build host. `--from-file PATH` and `--from-env` work as documented in the Debian procedure. The generated template is `dist/cachyos/config/dotgen/secrets.env.template`; the target file is `~/.config/dotgen/secrets.env`, under a mode-`0700` `~/.config/dotgen` directory and with mode `0600`. It declares `GIT_USER_EMAIL` and `GIT_USER_NAME`.

Never put real values in the bundle, Git, logs, or the live-validation record. For manual transfer, either populate the generated template or securely pull an existing secrets file over SSH. This CachyOS-side command stages the file in the owner-only target directory and publishes it atomically:

```bash
(
  set -e
  install -d -m 0700 ~/.config/dotgen
  tmp="$(mktemp ~/.config/dotgen/.secrets.env.XXXXXX)"
  trap 'rm -f -- "$tmp"' EXIT
  scp <build-host>:~/.config/dotgen/secrets.env "$tmp"
  chmod 0600 "$tmp"
  mv -f -- "$tmp" ~/.config/dotgen/secrets.env
  trap - EXIT
)
```

Then extract and deploy:

```bash
tar xzf cachyos.tar.gz
bash cachyos/setup.sh deploy
rm cachyos.tar.gz
exec bash -l
```

If no existing source file is available, copy `cachyos/config/dotgen/secrets.env.template` to the target path with mode `0600` and fill it locally instead.

The preflight validates the OS identity and Pacman before sudo authentication or mutation. After deployment, start a new login shell; do not assess PATH or shell startup from the old shell.

### CachyOS workstation operation

The workstation profile installs Ghostty as `ghostty`, Zed desktop integration with the `zeditor` CLI, Ubuntu and Ubuntu Mono Nerd fonts, and XDG configuration under `${XDG_CONFIG_HOME:-$HOME/.config}`.

CachyOS uses native rootless Docker rather than OrbStack. Dotgen installs Docker, Compose, Buildx, RootlessKit, slirp4netns, fuse-overlayfs, shadow, and iptables from the configured repositories. It downloads the version-pinned upstream Moby `dockerd-rootless.sh` with a pinned SHA-256 digest, installs a managed user service at `~/.config/systemd/user/docker.service`, and removes the obsolete `docker-rootless-extras` AUR package when present. Dotgen also installs `~/.config/systemd/user/docker.service.d/10-dotgen-socket-mode.conf`, enables the user service, creates and selects the explicit `rootless` context, and requires the canonical `unix:///run/user/$UID/docker.sock` to be owned by the deployment user with mode `0600`.

Verify Docker without sudo:

```bash
systemctl is-enabled docker.service docker.socket
systemctl is-active docker.service docker.socket
systemctl --user is-enabled docker.service
systemctl --user is-active docker.service
docker context show
docker context inspect rootless
docker info
docker compose version
docker buildx version
docker run --rm hello-world
stat -c '%U %a %F %n' "/run/user/$UID/docker.sock"
```

The system units must be masked/inactive; `docker context show` must be `rootless`; `docker info` must report rootless security, cgroup v2, and `overlayfs`, `overlay2`, or `fuse-overlayfs`. Docker Engine 29 fresh installations use the containerd image store, whose default snapshotter reports `overlayfs`.

### Composition and recovery boundaries

The CachyOS workstation includes the shared CLI and language toolchain, Claude Code, Codex, fonts, Ghostty, Zed, and native rootless Docker.

Dotgen intentionally refuses to delete or guess through ambiguous state. Manual remediation is required for conflicting or partial Docker markers, rootful units/sockets or storage, invalid subordinate-ID allocations, unsafe/symlinked managed paths, and failed user-manager prerequisites. It does not delete `/var/lib/docker`, `/var/lib/containerd`, `~/.local/share/docker`, Podman state, unrelated SSH configuration, or application caches. Preserve and inspect state before changing it, then rerun the same reviewed bundle twice. The reusable verification checklist is in [`docs/cachyos/live-validation.md`](docs/cachyos/live-validation.md).

## Docker Engine on full Debian

The full `debian` environment installs standard Docker Engine on Debian 13 Trixie. It uses Docker's official repository and installs `docker-ce`, the CLI, `containerd.io`, Buildx, and Compose. The installer enables the system `containerd.service`, `docker.socket`, and `docker.service`, then adds the deployment account to the `docker` group. Start a new login session after installation so group membership takes effect.

Docker socket access grants root-equivalent control of this host. Run agents requiring Docker inside a host or VM whose trust boundary permits that access. The installer does not remove Docker images, containers, or volumes.

Verify from a fresh login session:

```bash
systemctl is-active containerd.service docker.socket docker.service
docker context show
docker info
docker compose version
docker buildx version
docker run --rm hello-world
```

The context should be `default`; `docker info` should connect to `/var/run/docker.sock` and should not report rootless mode. The `debian-docker` environment remains a minimal container image and does not install an engine.

## Layout

- `src/dotgen/` — package
  - `types.py`, `fragment.py`, `component.py`, `environment.py` — core types
  - `shim.py` — per-OS bash function library (`install_package`, `add_repo`, `download_bin`, …)
  - `render.py` — fragment merge + file emit
  - `bash.py` — quoting/section helpers
  - `components/<name>.py` — each `@dataclass(frozen=True)` implementing `Component`
  - `resources/` — static files copied into generated bundles
- `tests/golden/<env>/` — pinned bundle snapshots; refresh with `UPDATE_GOLDEN=1 just test`

## Add a new environment

Register it in `src/dotgen/registry.py`:

```python
ENVIRONMENTS["alpine"] = Environment(
    "alpine",
    OS.ALPINE,
    PkgMgr.APK,
    components=_SHARED + _LAST,
)
```

`OS.ALPINE` / `PkgMgr.APK` need adding to `types.py`, plus an entry in `_SHIMS` in `shim.py` implementing the full shim contract.

## Add a new component

1. Create `src/dotgen/components/foo.py`:

   ```python
   from dataclasses import dataclass

   from dotgen.environment import Environment
   from dotgen.fragment import Fragment


   @dataclass(frozen=True)
   class Foo:
       name: str = "foo"

       def applies_to(self, env: Environment) -> bool:
           return True

       def render(self, env: Environment) -> Fragment:
           return Fragment(setup="install_package foo\n")
   ```

2. Append `Foo()` to `_SHARED` or an environment-specific tuple in `src/dotgen/registry.py`.
3. Refresh goldens: `UPDATE_GOLDEN=1 just test`. Review the diff.

## Default component composition

`Postgres` and the Terraform tooling are part of the full shared CLI profile, so normal Debian, macOS, and CachyOS deployments install PostgreSQL, Terraform, and Terragrunt by default. Debian installs Terraform from HashiCorp's APT repository and a checksum-pinned Terragrunt binary; macOS uses the documented Homebrew formulas; CachyOS uses the standard `terraform` package plus the same pinned Linux Terragrunt asset. The smaller `debian-docker` environment excludes these and other development toolchains through `_DOCKER_SKIP`.

The Kubernetes component installs `kubectl-cnpg` (available as `kubectl cnpg`), `kubectl-oidc_login` (the `kubelogin` plugin), and `talosctl-oidc` on all environments. macOS uses Homebrew; Debian and CachyOS use pinned, SHA-256-verified release assets for these plugins. The Talos client is pinned to v0.1.2 because the newer v0.1.3 release has no downloadable binaries. Cluster access also requires the appropriate OIDC provider, cluster configuration, and user credentials; this repository only installs the local clients.

## Local dev loop

```bash
just lint               # ruff
just typecheck          # ty
just test               # pytest (90 tests)
just fmt                # ruff format
```

`tests/test_shellcheck.py` runs `shellcheck` against every emitted bundle; skipped if shellcheck is not installed.

The Codex installer merges the supplied managed settings into `${CODEX_HOME:-$HOME/.codex}/config.toml`, preserving unmanaged settings and comments. The merge writes atomically with mode `0600` and refuses symlink destinations or ancestors and malformed TOML.

The installer deploys bundled Codex skills to `~/.agents/skills`. It updates managed files, removes retired managed files, and preserves unrelated local skills.

### Claude Code language servers

Full profiles install the official `gopls-lsp`, `pyright-lsp`, and `typescript-lsp` plugins at user scope. The Go component installs `gopls`. The Claude component installs Pyright, TypeScript, and the TypeScript language server via npm, and removes the legacy user-scoped Serena MCP registration. Start a fresh Claude session after deployment.

### Serena for Codex

The Codex component installs Serena from upstream `main` with Python 3.13, deploys the [symbol tools context](src/dotgen/resources/serena-symbols.yml), and configures the tools interface. It merges the MCP registration from `agent_config/settings/codex.managed.json` and the conditional startup and resume hook. The installer also removes the retired Claude reminder hook.

Each checkout selects its own language servers in `.serena/project.yml` or `.serena/project.local.yml`. For Limrun, include `go`, `python`, and `typescript` in `language_servers`. These files stay local to the checkout.

### Automatic checkout refresh

Edit `~/.config/repo-refresh` to list primary checkouts, one absolute or home-relative path per line. Lines starting with `#` are comments. Setup seeds the list with `repos/deploy-production` and `repos/deploy-non-prod` and preserves later edits.

Run `repo-refresh` manually or let the scheduler run it every five minutes during your user session. It fast-forwards clean primary checkouts on `main` to `origin/main`. It skips linked worktrees, other branches, local changes and unpublished commits. A skipped or failed checkout gives a nonzero exit status while other checkouts continue.

- macOS uses the `local.repo-refresh` LaunchAgent. See `~/Library/Logs/repo-refresh.log` for the latest scheduled run.
- Debian and CachyOS use a systemd user timer. Check `systemctl --user status repo-refresh.timer` and `journalctl --user -u repo-refresh.service`. Setup enables the timer for the next login if the user manager is unavailable. The Debian Docker profile skips this job.

### Kenn-managed agent integrations

Full profiles configure Kenn and Rex after installing the coding agents. Each integration runs only when its CLI is on the setup script's PATH. Install the Kenn apps and Rex separately, then rerun setup to connect them.

Dotgen runs `kenn setup agents claude-code codex --hooks` to connect installed Kenn apps, and `rex skill setup --agent claude --agent codex` to install Rex's skills and supported hooks. The Debian Docker profile skips this step.

Kenn manages user-scoped MCP registrations for Agentsview, Kata, Roborev, Msgvault, Docbank, and Kenn Forge in Codex and Claude Code. It also manages hooks from Agentsview, Kata, Roborev, and Kenn Forge, plus Codex hook trust records for those hooks. Kenn installs skills from Agentsview, Msgvault, and Roborev for both clients and the Agentsview conversation search agent for Claude Code.

Kenn maintains these entries and files when dotgen reruns its installer. Dotgen manages its own settings, hooks, and installed files, including the Codex Serena registration and startup hook.

### Rex-managed agent integrations

`rex skill setup` owns these user-scoped files and hook entries:

| Path | Rex-managed content |
| --- | --- |
| `~/.claude/skills/rex/SKILL.md` | Claude Code skill |
| `~/.agents/skills/rex/SKILL.md` | Shared skill used by Codex |
| `~/.claude/settings.json` | Rex `SessionStart` hook |
| `${CODEX_HOME:-$HOME/.codex}/hooks.json` | Rex `SessionStart` hook |

Rex respects `CLAUDE_CONFIG_DIR` for the Claude paths. Codex owns approval of the Rex hook through `/hooks`.

Keep the Rex skill files out of the dotgen overlays and leave the Rex hook entries to its installer. The overlays preserve unmanaged skill files, the Claude settings patch leaves the hook keys intact, and Serena's hook setup preserves other startup commands. Rex application configuration, including `~/.config/rex/init.lua`, lives outside these overlays. Run `rex skill status` to check the installed skills and hooks.

To enable the workstream palette actions, add the following to your Rex `init.lua`
and run `rex config reload`.

```lua
dofile(os.getenv("HOME") .. "/repos/dotfiles_v2/rex/kata-workstream.lua")
```

Install the current workstream skill for Rex to use its lookup. In the command
palette (⌘⇧P on macOS), use **Open Kata Workstream…** with a Kata reference such as `Dev Env#abcd` or a Limrun
Linear ID such as `LIM-1253`. A short Kata ID such as `abcd` also works when it
identifies a single issue across projects. The top-level Kata parent needs one linked local workstream
with a saved handoff. The action switches to its existing tab across sessions
on the connected Rex server regardless of which agent is running. If no tab is running, it offers
Claude Code or Codex and opens your choice in the primary checkout under `~/repos` with a prompt
to resume and bind the workstream. Archived workstreams must be restored first.
Tab titles show the workstream and agent. Opening the parent or one of its children
reuses the workstream's tab. Workstream-to-tab associations live in
`.rex-tabs.json` under the local workstream state directory.

Use **Track Linear Issue in Kata…** with a Limrun ID or issue URL to prepare new
work. Choose the primary checkout and agent. The agent reads the ticket, sets up
the Kata parent and local handoff, and reports the result with tasks ready to
pick up. If there is already an active handoff, Rex offers to open it.
