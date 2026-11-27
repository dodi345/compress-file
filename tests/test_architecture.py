"""Enforce the layer rules, so the architecture can't silently erode.

    core      -> may import: stdlib, Pillow, pandas
    services  -> may import: core
    cli, web  -> may import: services, core, config
"""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "tools_work"

FORBIDDEN = {
    "core": {"flask", "werkzeug", "argparse", "tools_work.services", "tools_work.cli", "tools_work.web"},
    "services": {"flask", "werkzeug", "argparse", "tools_work.cli", "tools_work.web"},
    "web": {"argparse", "tools_work.cli"},
    "cli": {"flask", "werkzeug"},  # the `web` command imports tools_work.web lazily instead
}


def imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_imports(layer):
    violations = []
    for path in (PACKAGE / layer).rglob("*.py"):
        for name in imports(path):
            if any(name == f or name.startswith(f + ".") for f in FORBIDDEN[layer]):
                violations.append(f"{path.relative_to(PACKAGE)} imports {name}")
    assert not violations, "layer rule broken:\n" + "\n".join(violations)


def test_core_does_no_file_io():
    for path in (PACKAGE / "core").rglob("*.py"):
        source = path.read_text()
        for call in ("open(", ".write_bytes(", ".read_bytes(", ".write_text(", "Path("):
            assert call not in source.replace("open_image(", "").replace("Image.open(", ""), \
                f"{path.name} uses {call} — core must work on bytes, not files"
