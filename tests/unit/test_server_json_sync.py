"""Regression tests for MCP registry server.json sync."""

from __future__ import annotations

import json
import runpy
import re
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_JSON = REPO_ROOT / "server.json"
PYPROJECT = REPO_ROOT / "pyproject.toml"
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync_server_json.py"


def _project_version() -> str:
    in_project = False
    for line in PYPROJECT.read_text().splitlines():
        stripped = line.strip()
        if stripped == "[project]":
            in_project = True
            continue
        if in_project and stripped.startswith("["):
            break
        if in_project:
            match = re.fullmatch(r'version\s*=\s*"([^"]+)"', stripped)
            if match:
                return match.group(1)
    raise AssertionError("pyproject.toml has no [project] version")


def _server_json() -> dict:
    return json.loads(SERVER_JSON.read_text())


def _sync_data(data: dict, version: str = "1.2.3"):
    return runpy.run_path(str(SYNC_SCRIPT))["_sync_data"](data, version)


def test_server_json_versions_match_pyproject():
    """Remote Registry metadata version must track the project version."""
    expected = _project_version()
    data = _server_json()

    assert data["version"] == expected


def test_server_json_is_remote_only():
    """The Registry contract advertises HTTP, not an installable package."""
    data = _server_json()

    assert "packages" not in data
    assert data["remotes"]


def test_sync_server_json_script_exists():
    """CI and release should call a reusable script, not duplicate JSON edits."""
    assert SYNC_SCRIPT.exists()


def test_registry_identifies_kuudo_with_the_stable_server_name() -> None:
    data = _server_json()
    assert data["name"] == "io.github.KuudoAI/amazon_ads_mcp"
    assert data["title"] == "Kuudo Amazon Ads MCP Server"
    assert data["websiteUrl"] == "https://www.kuudo.com/features/amazon-ads-mcp/"
    assert data["repository"]["url"] == "https://github.com/KuudoAI/amazon-ads-mcp"


def test_managed_remote_allows_oauth_discovery_without_credentials() -> None:
    data = _server_json()
    assert data["remotes"][0] == {
        "type": "streamable-http",
        "url": "https://ads.kuudo.com/mcp",
    }


def test_private_remote_requires_hostname_and_secret_bearer_token() -> None:
    remote = next(
        remote
        for remote in _server_json()["remotes"]
        if remote["url"] == "https://{HOSTNAME}/mcp"
    )

    assert remote["type"] == "streamable-http"
    assert remote["variables"]["HOSTNAME"]["isRequired"] is True
    authorization = next(
        header for header in remote["headers"] if header["name"] == "Authorization"
    )

    assert authorization["value"] == "Bearer {AUTH_TOKEN}"
    assert authorization["variables"]["AUTH_TOKEN"]["isRequired"] is True
    assert authorization["variables"]["AUTH_TOKEN"]["isSecret"] is True


def test_sync_updates_remote_only_version_without_mutating_remote():
    data = {
        "version": "0.0.1",
        "remotes": [
            {
                "type": "streamable-http",
                "url": "https://ads.example.com/mcp",
            }
        ],
    }

    updated = _sync_data(data)

    assert updated == {
        "version": "1.2.3",
        "remotes": [
            {
                "type": "streamable-http",
                "url": "https://ads.example.com/mcp",
            }
        ],
    }
