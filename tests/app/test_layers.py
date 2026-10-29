"""The screens and the API only call the domain; they never make rule, review or readiness decisions themselves."""
import ast
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "src" / "solarpath" / "web"
DECISION_ROWS = {"Flag", "FlagAck", "Observation", "ReviewDecision", "ReadinessDecision", "ReportSnapshot"}


def web_trees():
    return {f.name: ast.parse(f.read_text()) for f in WEB.glob("*.py")}


def test_web_never_creates_decision_rows():
    hits = [(name, n.lineno, n.func.id) for name, tree in web_trees().items() for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DECISION_ROWS]
    assert hits == []


def test_web_uses_the_rule_module_only_for_its_list_of_rule_ids():
    used = {(name, n.attr) for name, tree in web_trees().items() for n in ast.walk(tree)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "rules"}
    assert used <= {("ui.py", "RULEPACK")}


def test_web_never_sets_a_project_or_flag_state():
    hits = []
    for name, tree in web_trees().items():
        for n in ast.walk(tree):
            targets = n.targets if isinstance(n, ast.Assign) else []
            for t in targets:
                for el in (t.elts if isinstance(t, ast.Tuple) else [t]):
                    if isinstance(el, ast.Attribute) and el.attr in ("state", "severity") and \
                            isinstance(el.value, ast.Name) and el.value.id in ("p", "project", "f", "flag"):
                        hits.append((name, n.lineno))
    assert hits == []
