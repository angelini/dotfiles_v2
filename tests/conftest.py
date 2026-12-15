from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture(scope="module", autouse=True)
def agent_config_source(request: pytest.FixtureRequest) -> Iterator[Path]:
    source = Path(__file__).resolve().parent / "fixtures" / "vendor_src" / "build" / "agent-config"
    with pytest.MonkeyPatch.context() as monkeypatch:
        if request.node.get_closest_marker("vm") is None:
            monkeypatch.setenv("DOTGEN_AGENT_CONFIG_ROOT", str(source))
        yield source
