import re
from pathlib import Path

import pytest

from agentshield.gateway.config import GatewayConfigError, load_gateway_config

VALID = """
[[upstreams]]
name = "customers"
url = "http://127.0.0.1:8101/mcp"

[[upstreams]]
name = "payments-eu"
url = "https://payments.internal.example/mcp"
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "agentshield.toml"
    path.write_text(text)
    return path


def test_loads_upstreams(tmp_path: Path) -> None:
    config = load_gateway_config(write(tmp_path, VALID))
    assert [u.name for u in config.upstreams] == ["customers", "payments-eu"]
    assert str(config.upstreams[0].url) == "http://127.0.0.1:8101/mcp"


def test_the_committed_demo_config_is_valid() -> None:
    demo = Path(__file__).parent.parent / "agentshield.toml"
    assert [u.name for u in load_gateway_config(demo).upstreams] == ["customers"]


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(GatewayConfigError, match="gateway config file not found"):
        load_gateway_config(tmp_path / "nope.toml")


def test_invalid_toml(tmp_path: Path) -> None:
    with pytest.raises(GatewayConfigError, match="is not valid TOML"):
        load_gateway_config(write(tmp_path, "[[upstreams]\nname = "))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "upstreams: Field required"),
        ("upstreams = []", "upstreams: List should have at least 1 item"),
        ('[[upstreams]]\nname = "x"\nulr = "http://a/mcp"', "upstreams.0.ulr: Extra inputs are not permitted"),
        ('[[upstreams]]\nname = "x"\nurl = "not a url"', "upstreams.0.url:"),
        ('[[upstreams]]\nname = "x"\nurl = "ftp://a/mcp"', "upstreams.0.url:"),
    ],
)
def test_wrong_values_are_rejected_with_their_location(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(GatewayConfigError, match=re.escape(message)):
        load_gateway_config(write(tmp_path, text))


@pytest.mark.parametrize("name", ["Customers", "my_server", "a__b", "-x", "x-", "1x", "a" * 33])
def test_upstream_names_must_not_break_tool_prefixes(tmp_path: Path, name: str) -> None:
    text = f'[[upstreams]]\nname = "{name}"\nurl = "http://a/mcp"'
    with pytest.raises(GatewayConfigError, match=re.escape("upstreams.0.name")):
        load_gateway_config(write(tmp_path, text))


def test_upstream_names_must_be_unique(tmp_path: Path) -> None:
    text = '[[upstreams]]\nname = "a"\nurl = "http://a/mcp"\n[[upstreams]]\nname = "a"\nurl = "http://b/mcp"'
    with pytest.raises(GatewayConfigError, match=re.escape("upstream names must be unique, repeated: a")):
        load_gateway_config(write(tmp_path, text))
