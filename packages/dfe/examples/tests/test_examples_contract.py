from __future__ import annotations

import ast
import subprocess
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).parents[1]


def test_fixtures_have_expected_xml_boundaries():
    ElementTree.parse(ROOT / "fixtures/nfe_valida.xml")
    try:
        ElementTree.parse(ROOT / "fixtures/nfe_invalida.xml")
    except ElementTree.ParseError:
        pass
    else:
        raise AssertionError("nfe_invalida.xml deve permanecer malformado")


def test_python_examples_are_external_clients_only():
    forbidden = {"app", "dfe_copilot", "iic_copilot"}
    for path in (ROOT / "python").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not any(alias.name.split(".")[0] in forbidden for alias in node.names), path
            if isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in forbidden, path


def test_examples_do_not_contain_credentials_and_cover_public_surfaces():
    text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in ROOT.rglob("*")
        if p.is_file()
        and "tests" not in p.parts
        and p.suffix in {".py", ".ts", ".md", ".json", ".env.example"}
    )
    for marker in ("BEGIN RSA PRIVATE KEY", "BEGIN PRIVATE KEY", "client_secret=", "password="):
        assert marker not in text.lower()
    for marker in (
        "/diagnose",
        "/diagnose/async",
        "tools/call",
        "message/send",
        "/events/incident",
        "/domain-plugins",
    ):
        assert marker in text


def test_typescript_package_compiles_when_dependencies_are_installed():
    result = subprocess.run(
        ["npx", "--no-install", "tsc", "-p", str(ROOT / "typescript/tsconfig.json")],
        cwd=ROOT.parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
