from dataclasses import dataclass

from dotgen.bash import argv
from dotgen.environment import Environment
from dotgen.fragment import Fragment
from dotgen.types import OS

_BUILD_DEPS: dict[OS, tuple[str, ...]] = {
    OS.CACHYOS: ("gcc", "make", "pkgconf", "openssl", "libffi", "python-yaml"),
    OS.DEBIAN: ("build-essential", "libssl-dev", "libffi-dev", "python3-yaml"),
    OS.MACOS: (),
}

_MACOS_PYYAML = """\
if ! python3 -c 'import yaml' >/dev/null 2>&1; then
  # Homebrew's externally managed Python rejects pip install --user.
  python_user_site="$(python3 -m site --user-site)"
  python3 -m pip install --target "$python_user_site" PyYAML
fi
"""

_INSTALL = """\
uv_bin="$(command -v uv 2>/dev/null || echo "$HOME/.local/bin/uv")"
if [ ! -x "$uv_bin" ]; then
  error "python_tools: uv not found"
  exit 1
fi
"$uv_bin" tool install python-lsp-server
"$uv_bin" tool install ruff
"$uv_bin" tool install pyflakes
"""


@dataclass(frozen=True)
class PythonTools:
    name: str = "python_tools"

    def applies_to(self, env: Environment) -> bool:
        return True

    def render(self, env: Environment) -> Fragment:
        deps = _BUILD_DEPS[env.os]
        body = ""
        if deps:
            body += argv("install_packages", *deps) + "\n"
        if env.os is OS.MACOS:
            body += _MACOS_PYYAML
        body += "python3 -c 'import yaml'\n"
        body += _INSTALL
        return Fragment(setup=body)
