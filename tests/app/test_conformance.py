"""Model-code conformance (SWE-4 p.42): the code's tables equal SM-01/SM-02; imports follow PKG-01.

Known deviation DV-01 (change request CR-004): PKG-01 says the domain imports nothing from db, but the
services use the SQLAlchemy mapped classes directly. The test pins the deviation so it cannot grow:
domain may import db, never web or adapters.
"""
import ast
import re

from solarpath.domain import states

from .conftest import ROOT, load_pack, new_project, review_all

MODELS = ROOT / "models"
SRC = ROOT / "src" / "solarpath"


def puml_edges(name):
    text = (MODELS / name).read_text()
    edges = set()
    for a, b in re.findall(r"^(\w+)\s+-->\s+(\w+)", text, re.M):
        edges.add((a, b))
    return edges


def test_project_transition_table_equals_sm01():
    assert states.PROJECT_TRANSITIONS == puml_edges("SM-01_project_readiness.puml")


def test_document_transition_table_equals_sm02():
    assert states.DOCUMENT_TRANSITIONS == puml_edges("SM-02_document_version.puml")


def test_every_project_state_the_code_can_produce_is_in_sm01():
    names = {n for e in puml_edges("SM-01_project_readiness.puml") for n in e}
    assert states.PROJECT_STATES <= names | {"Processing"}
    assert states.PROJECT_STATES == names


def test_states_seen_in_scenarios_are_modelled(app, login):
    seen_projects, seen_docs = set(), set()
    for proj in ("P01", "P05", "P07", "P09", "P22", "P23"):
        s, pid = new_project(login)
        load_pack(app, s, pid, proj)
        review_all(login("rev1"), pid)
        seen_projects.add(s.get(f"/projects/{pid}").json()["state"])
        seen_docs |= {d["state"] for d in s.get(f"/projects/{pid}/documents").json()}
    sm01 = {n for e in puml_edges("SM-01_project_readiness.puml") for n in e}
    sm02 = {n for e in puml_edges("SM-02_document_version.puml") for n in e}
    assert seen_projects <= sm01
    assert seen_docs <= sm02, seen_docs - sm02


def test_derived_state_changes_are_reachable_in_sm01():
    for a in states.PROJECT_STATES:
        for b in states.PROJECT_STATES:
            assert states.reachable(a, b), (a, b)


def test_only_the_guard_enters_accepted():
    hits = []
    for f in SRC.rglob("*.py"):
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if re.search(r"""state\s*=\s*["']Accepted["']""", line):
                hits.append((f.name, i))
    assert [h[0] for h in hits] == ["review.py"], hits


def imports_of(folder):
    out = {}
    for f in (SRC / folder).rglob("*.py"):
        tree = ast.parse(f.read_text())
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level:  # relative: resolve against the package
                    base = f.relative_to(SRC).parts[:-1]
                    parts = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                    mods.add(".".join(("solarpath", *parts, *(node.module.split(".") if node.module else ()))))
                elif node.module:
                    mods.add(node.module)
            elif isinstance(node, ast.Import):
                mods |= {a.name for a in node.names}
        out[f.name] = mods
    return out


def test_import_graph_follows_pkg01_with_the_pinned_deviation():
    for name, mods in imports_of("domain").items():
        assert not any(m.startswith(("solarpath.web", "solarpath.adapters")) for m in mods), (name, mods)
    for name, mods in imports_of("adapters").items():
        assert not any(m.startswith("solarpath.web") for m in mods), (name, mods)
    assert all(not any(m.startswith(("solarpath.domain", "solarpath.web", "solarpath.adapters")) for m in mods)
               for mods in [set(m for ms in [imports_of(".")["db.py"]] for m in ms)])
    # DV-01 is real: domain does import db
    assert any("solarpath.db" in m for mods in imports_of("domain").values() for m in mods)
