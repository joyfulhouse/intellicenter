"""The HACS release contains only the component directory."""

from pathlib import Path


def test_component_includes_project_license() -> None:
    """Distribute the complete project license with the installable files."""
    root = Path(__file__).resolve().parents[1]
    license_file = root / "custom_components" / "intellicenter" / "LICENSE"
    assert license_file.read_bytes() == (root / "LICENSE").read_bytes()
