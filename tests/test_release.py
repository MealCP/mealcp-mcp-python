"""Release metadata stays aligned with the importable package version."""

from importlib.metadata import version

from mealcp_mcp import __version__


def test_version_matches_installed_metadata() -> None:
    assert __version__ == version("mealcp-mcp")
