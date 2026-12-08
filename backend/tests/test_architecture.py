"""Architecture rules that must hold as the code grows.

The most important one: **code in ``ai/`` can never reach personal details.**
AI providers only ever see redacted text; the citizen's name, address, phone
and email live in ``users/{uid}/personal`` and are merged into drafts on the
server after every AI call.
"""

from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
AI_PACKAGE = BACKEND / "ai"

#: Modules that expose personal details (directly or through the repository).
FORBIDDEN_FOR_AI = ("accounts", "cases.repository")
FORBIDDEN_WORDS = ("personal",)


def violations(source: str, filename: str = "<memory>") -> list[str]:
    """Return every forbidden import or ``personal`` string literal in ``source``."""
    problems: list[str] = []
    tree = ast.parse(source, filename=filename)
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for name in names:
            if any(name == bad or name.startswith(f"{bad}.") for bad in FORBIDDEN_FOR_AI):
                problems.append(f"{filename}:{getattr(node, 'lineno', 0)} imports {name}")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            lowered = node.value.lower()
            if any(word in lowered for word in FORBIDDEN_WORDS) and not _is_docstring(node, tree):
                problems.append(f"{filename}:{node.lineno} mentions {node.value!r}")
    return problems


def _is_docstring(node: ast.Constant, tree: ast.Module) -> bool:
    """Docstrings may explain the rule; only code is checked."""
    for parent in ast.walk(tree):
        if isinstance(parent, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = parent.body
            if body and isinstance(body[0], ast.Expr) and body[0].value is node:
                return True
    return False


def test_ai_package_never_touches_personal_details() -> None:
    files = sorted(AI_PACKAGE.rglob("*.py"))
    assert files, "ai/ package should exist"

    problems = [
        problem
        for path in files
        for problem in violations(path.read_text(encoding="utf-8"), str(path.relative_to(BACKEND)))
    ]

    assert problems == []


def test_checker_catches_forbidden_imports_and_lookups() -> None:
    bad = (
        "from accounts.personal import PersonalDetails\n"
        "import cases.repository\n"
        "doc = db.collection('personal')\n"
    )

    assert len(violations(bad)) == 3


def test_checker_allows_docstrings_and_unrelated_code() -> None:
    good = '"""Never reads personal details."""\nfrom legal import rules\nx = "case text"\n'

    assert violations(good) == []
