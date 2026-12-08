"""Test ids and the tests behind them: pytest's, and the spec files of a node test runner."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


def split_test_id(test_id: str) -> tuple[str, str, str | None]:
    """'tests.test_black.BlackTestCase::test_x[p]' -> ('tests.test_black.BlackTestCase', 'test_x', 'p')."""
    dotted, name = test_id.split("::", 1)
    param = None
    if name.endswith("]") and "[" in name:
        name, param = name[:-1].split("[", 1)
    return dotted, name, param


def is_test_module(path: str) -> bool:
    """Pytest collects test_*.py; other files under the tests folder are data or helpers."""
    name = Path(path).name
    return name.endswith(".py") and name.startswith("test_")


def module_name(path: str) -> str:
    return path.removesuffix(".py").replace("/", ".")


def test_functions(text: str) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    """Top-level functions and class methods, keyed 'func' or 'Class.func'."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    found: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    found[f"{node.name}.{item.name}"] = item
    return found


def string_literals(node: ast.AST) -> set[str]:
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


@dataclass
class PrTests:
    """Which tests a pull request added or changed, for linking failures to it."""

    data_stems: set[str] = field(default_factory=set)  # stems of data files the PR touched
    changed: dict[str, set[str]] = field(default_factory=dict)  # module -> functions the PR changed
    literals: dict[str, dict[str, set[str]]] = field(default_factory=dict)  # module -> function -> strings

    @classmethod
    def from_texts(cls, test_files: list[str], main: dict[str, str], before_pr: dict[str, str]) -> PrTests:
        """`main` and `before_pr` map each test module to its text on main and in the agent tree."""
        prt = cls(data_stems={Path(p).stem for p in test_files if not is_test_module(p)})
        for path in test_files:
            if not is_test_module(path):
                continue
            now, before = test_functions(main.get(path, "")), test_functions(before_pr.get(path, ""))
            module = module_name(path)
            prt.changed[module] = {
                q for q, node in now.items() if q not in before or ast.unparse(node) != ast.unparse(before[q])
            }
            prt.literals[module] = {q: string_literals(node) for q, node in now.items()}
        return prt

    def add_module(self, path: str, text: str) -> None:
        """Add a test module the pull request did not change, so a test in it can still be
        linked through a data file it names (sqlglot's optimizer tests read their cases from
        tests/fixtures/optimizer/<name>.sql, and a fix often adds cases there only)."""
        module = module_name(path)
        if module not in self.literals:
            self.changed[module] = set()
            self.literals[module] = {q: string_literals(node) for q, node in test_functions(text).items()}

    def linked(self, test_id: str) -> bool:
        """Did the pull request add or change this test, or a data file it reads?

        A test is linked when it is parametrized by a data file the pull request touched
        (test_x[case] or test_x[case-...]), when the pull request changed the test
        function itself, or when the function names a touched data file in a string, as
        "simplify", "tpc-ds/tpc-ds" or "optimizer/simplify.sql".
        """
        dotted, func, param = split_test_id(test_id)
        if param and any(param == s or param.startswith(s + "-") for s in self.data_stems):
            return True
        for module, literals in self.literals.items():
            if dotted == module:
                qual = func
            elif dotted.startswith(module + "."):
                qual = f"{dotted[len(module) + 1 :]}.{func}"
            else:
                continue
            if qual in self.changed[module]:
                return True
            return any(Path(text).stem in self.data_stems for text in literals.get(qual, set()) if text)
        return False


def module_paths(dotted: str) -> list[str]:
    """The files a dotted test id may live in, longest first: 'tests.test_optimizer.TestOptimizer'
    gives tests/test_optimizer/TestOptimizer.py, then tests/test_optimizer.py."""
    parts = dotted.split(".")
    return ["/".join(parts[:i]) + ".py" for i in range(len(parts), 1, -1)]


def spec_file_linked(test_id: str, test_files: list[str], tests_prefix: str) -> bool:
    """Whether a node test runner's test (JUnit classname "<spec file>::<title>", the spec
    file relative to the tests folder or to the repository) is in a spec file the pull
    request changed. A spec file is the unit a pull request adds or edits in these suites;
    a test in any other file that breaks is another test broken, not the task's."""
    spec = test_id.split("::", 1)[0]
    return any(path in (spec, f"{tests_prefix}{spec}") for path in test_files)
