from dotgen.component import Component
from dotgen.components.agent_integrations import AgentIntegrations
from dotgen.components.atlas import Atlas
from dotgen.components.aws import Aws
from dotgen.components.bash_base import BashBase
from dotgen.components.claude_code import ClaudeCode
from dotgen.components.codex import Codex
from dotgen.components.core_utils import CoreUtils
from dotgen.components.crane import Crane
from dotgen.components.docker import Docker
from dotgen.components.doppler import Doppler
from dotgen.components.dotfiles_deploy import DotfilesDeploy
from dotgen.components.fonts import Fonts
from dotgen.components.fzf_bash_history import FzfBashHistory
from dotgen.components.gcloud import Gcloud
from dotgen.components.gh import Gh
from dotgen.components.ghostty import Ghostty
from dotgen.components.git_setup import GitSetup
from dotgen.components.git_signing import GitSigning
from dotgen.components.go_lang import GoLang
from dotgen.components.helix import Helix
from dotgen.components.herdr import Herdr
from dotgen.components.ipmitool import Ipmitool
from dotgen.components.java import Java
from dotgen.components.kubectl import Kubectl
from dotgen.components.marksman import Marksman
from dotgen.components.node_fnm import NodeFnm
from dotgen.components.orbstack import OrbStack
from dotgen.components.pi_agent import PiAgent
from dotgen.components.postgres import Postgres
from dotgen.components.python_tools import PythonTools
from dotgen.components.rust import Rust
from dotgen.components.shellcheck import Shellcheck
from dotgen.components.sshpass import Sshpass
from dotgen.components.starship import Starship
from dotgen.components.steps import Steps
from dotgen.components.stripe import Stripe
from dotgen.components.taplo import Taplo
from dotgen.components.terraform import Terraform
from dotgen.components.uv import Uv
from dotgen.components.xcbeautify import Xcbeautify
from dotgen.components.zed import Zed
from dotgen.components.zed_host_bridge import ZedHostBridge
from dotgen.components.zig import Zig
from dotgen.components.zoxide import Zoxide
from dotgen.environment import Environment
from dotgen.types import OS, EnvironmentRole, PkgMgr

_CORE_CLI: tuple[Component, ...] = (
    BashBase(),
    CoreUtils(),
    FzfBashHistory(),
    Herdr(),
    Helix(),
    Marksman(),
    Starship(),
    Shellcheck(),
    Zoxide(),
    Kubectl(),
    Uv(),
    PythonTools(),
    Gh(),
    GitSigning(),
    Rust(),
    Taplo(),
    Terraform(),
    Zig(),
    NodeFnm(),
    ClaudeCode(),
    Codex(),
    Steps(),
    PiAgent(),
    AgentIntegrations(),
    Postgres(),
    GoLang(),
    Gcloud(),
    Aws(),
    Doppler(),
    Atlas(),
    Stripe(),
    Crane(),
    Sshpass(),
    Ipmitool(),
    Java(),
)

_SHARED: tuple[Component, ...] = _CORE_CLI + (Fonts(),)

_DEBIAN_FULL: tuple[Component, ...] = (Docker(),)

_MACOS_GUI: tuple[Component, ...] = (Ghostty(), Zed(), OrbStack())

_DOCKER_SKIP = {
    "agent_integrations",
    "crane",
    "fonts",
    "git_signing",
    "aws",
    "gcloud",
    "rust",
    "taplo",
    "terraform",
    "zig",
    "go_lang",
    "python_tools",
    "claude_code",
    "codex",
    "postgres",
    "doppler",
    "herdr",
    "marksman",
}

# GitSetup depends on Gh. ZedHostBridge depends on NodeFnm and, on workstation receivers, Zed.
_LAST: tuple[Component, ...] = (ZedHostBridge(), GitSetup(), DotfilesDeploy())

ENVIRONMENTS: dict[str, Environment] = {
    "debian": Environment(
        "debian",
        OS.DEBIAN,
        PkgMgr.APT,
        EnvironmentRole.SERVER,
        components=_SHARED + _DEBIAN_FULL + _LAST,
    ),
    "debian-docker": Environment(
        "debian-docker",
        OS.DEBIAN,
        PkgMgr.APT,
        EnvironmentRole.CONTAINER,
        components=tuple(c for c in _SHARED if c.name not in _DOCKER_SKIP) + tuple(c for c in _LAST if c.name != "zed_host_bridge"),
    ),
    "macos": Environment(
        "macos",
        OS.MACOS,
        PkgMgr.BREW,
        EnvironmentRole.WORKSTATION,
        components=_SHARED + (Xcbeautify(),) + _MACOS_GUI + _LAST,
    ),
    "cachyos": Environment(
        "cachyos",
        OS.CACHYOS,
        PkgMgr.PACMAN,
        EnvironmentRole.WORKSTATION,
        components=_CORE_CLI + (Fonts(), Ghostty(), Zed(), Docker(), ZedHostBridge(), GitSetup(), DotfilesDeploy()),
    ),
}
