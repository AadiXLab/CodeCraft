"""Phase 9 tests for LangGraph routing and orchestration.

The execution environment used to build this update does not have network access
for installing third-party packages. These tests inject a small StateGraph test
double to exercise our graph topology and conditional routing. The actual app
uses the official LangGraph StateGraph implementation installed from requirements.
"""
from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from app.workflow import graph as workflow_graph
from app.workflow.graph import (
    create_initial_state,
    route_after_architecture,
    route_after_debugging,
    route_after_generation,
    route_after_requirement,
    route_after_testing,
    route_entry,
)


class FakeCompiledGraph:
    def __init__(self, nodes, conditional, edges):
        self.nodes = nodes
        self.conditional = conditional
        self.edges = edges

    def invoke(self, initial_state, config=None):
        state = dict(initial_state)
        source = "__start__"
        for _ in range(50):
            if source == "__end__":
                return state
            if source == "__start__":
                source = self.conditional[source](state)
                continue
            update = self.nodes[source](state) or {}
            for key, value in update.items():
                if key in {"completed_stages", "errors", "workflow_events"}:
                    state[key] = list(state.get(key, [])) + list(value or [])
                else:
                    state[key] = value
            if source in self.conditional:
                source = self.conditional[source](state)
            else:
                destinations = [end for start, end in self.edges if start == source]
                source = destinations[0] if destinations else "__end__"
        raise RuntimeError("Fake graph exceeded its test recursion limit.")

    def get_graph(self):
        return self

    def draw_mermaid(self):
        return "flowchart TD\n  A[START] --> B[CodeCraft nodes]"


class FakeStateGraph:
    def __init__(self, state_schema):
        self.state_schema = state_schema
        self.nodes = {}
        self.conditional = {}
        self.edges = []

    def add_node(self, name, node):
        self.nodes[name] = node
        return self

    def add_edge(self, start, end):
        self.edges.append((start, end))
        return self

    def add_conditional_edges(self, source, path, path_map=None):
        self.conditional[source] = (path, path_map)
        return self

    def compile(self):
        conditional = {key: fn for key, (fn, _map) in self.conditional.items()}
        return FakeCompiledGraph(self.nodes, conditional, self.edges)


def install_fake_langgraph(monkeypatch):
    package = types.ModuleType("langgraph")
    graph_module = types.ModuleType("langgraph.graph")
    graph_module.START = "__start__"
    graph_module.END = "__end__"
    graph_module.StateGraph = FakeStateGraph
    package.graph = graph_module
    monkeypatch.setitem(sys.modules, "langgraph", package)
    monkeypatch.setitem(sys.modules, "langgraph.graph", graph_module)


def test_initial_state_starts_with_reducer_lists_and_offline_architecture():
    state = create_initial_state(architecture_mode="offline_rules")
    assert state["completed_stages"] == []
    assert state["errors"] == []
    assert state["workflow_events"] == []
    assert state["max_debugging_cycles"] == 2
    assert state["architecture_mode"] == "offline_rules"


def test_initial_state_clamps_debugging_cycles():
    assert create_initial_state(max_debugging_cycles=99)["max_debugging_cycles"] == 2
    assert create_initial_state(max_debugging_cycles=-2)["max_debugging_cycles"] == 0


def test_entry_router_skips_already_completed_artifact_stages():
    assert route_entry({"architecture_plan": {"application_name": "Expenses"}}) == "code_generation"
    assert route_entry({"application_spec": {"application_name": "Expenses"}}) == "architecture"
    assert route_entry({"user_requirement": "Build an expense tracker"}) == "requirement_analysis"
    assert route_entry({}) == "finalize"


def test_requirement_and_architecture_routes():
    assert route_after_requirement({"application_spec": {"application_name": "Library"}}) == "architecture"
    assert route_after_requirement({}) == "finalize"
    assert route_after_architecture({"architecture_plan": {"application_name": "Library"}}) == "code_generation"
    assert route_after_architecture({}) == "finalize"


def test_generation_and_testing_routes():
    assert route_after_generation({"project_path": "some/generated/path"}) == "testing"
    assert route_after_generation({}) == "finalize"
    assert route_after_testing({"testing_report": {"overall_status": "passed"}}) == "finalize"
    assert route_after_testing({"testing_report": {"overall_status": "failed"}, "project_path": "x"}) == "debugging"


def test_failed_tests_stop_when_debugging_budget_is_exhausted():
    state = {
        "testing_report": {"overall_status": "failed"},
        "project_path": "x",
        "debugging_cycles": 2,
        "max_debugging_cycles": 2,
    }
    assert route_after_testing(state) == "finalize"


def test_debug_route_retests_only_after_verified_repair():
    assert route_after_debugging({"debugging_report": {"overall_status": "fixed"}}) == "testing"
    for status in ("diagnosed", "blocked", "failed", "no_action"):
        assert route_after_debugging({"debugging_report": {"overall_status": status}}) == "finalize"


def test_graph_invokes_saved_architecture_through_codegen_testing_finalize(monkeypatch):
    install_fake_langgraph(monkeypatch)
    visited = []

    def codegen(state):
        visited.append("code_generation")
        return {
            "project_path": "generated/demo",
            "generated_project": {"application_name": "Demo"},
            "completed_stages": ["code_generation"],
            "workflow_events": [{"stage": "code_generation", "status": "passed", "detail": "generated"}],
        }

    def testing(state):
        visited.append("testing")
        return {
            "testing_report": {"overall_status": "passed", "total": 5, "passed": 5, "failed": 0},
            "completed_stages": ["testing"],
            "workflow_events": [{"stage": "testing", "status": "passed", "detail": "5/5"}],
        }

    monkeypatch.setattr(workflow_graph, "run_code_generation_node", codegen)
    monkeypatch.setattr(workflow_graph, "run_testing_node", testing)
    monkeypatch.setattr(workflow_graph, "run_debugging_node", lambda state: pytest.fail("debug should be skipped"))
    compiled = workflow_graph.build_codecraft_graph()
    state = create_initial_state(architecture_plan={"application_name": "Demo"})
    result = compiled.invoke(state)

    assert visited == ["code_generation", "testing"]
    assert result["final_status"] == "passed"
    assert result["completed_stages"] == ["code_generation", "testing", "workflow_finalization"]


def test_graph_routes_failed_testing_through_debugging_and_retests(monkeypatch):
    install_fake_langgraph(monkeypatch)
    visited = []
    test_runs = {"count": 0}

    def codegen(state):
        visited.append("code_generation")
        return {"project_path": "generated/demo", "completed_stages": ["code_generation"]}

    def testing(state):
        visited.append("testing")
        test_runs["count"] += 1
        status = "failed" if test_runs["count"] == 1 else "passed"
        return {
            "testing_report": {"overall_status": status, "total": 5, "passed": 4 if status == "failed" else 5, "failed": 1 if status == "failed" else 0},
            "completed_stages": ["testing"],
            "workflow_events": [{"stage": "testing", "status": status, "detail": status}],
        }

    def debugging(state):
        visited.append("debugging")
        return {
            "debugging_report": {"overall_status": "fixed", "attempts": 1},
            "debugging_cycles": int(state.get("debugging_cycles", 0)) + 1,
            "completed_stages": ["debugging"],
        }

    monkeypatch.setattr(workflow_graph, "run_code_generation_node", codegen)
    monkeypatch.setattr(workflow_graph, "run_testing_node", testing)
    monkeypatch.setattr(workflow_graph, "run_debugging_node", debugging)
    compiled = workflow_graph.build_codecraft_graph()
    state = create_initial_state(architecture_plan={"application_name": "Demo"})
    result = compiled.invoke(state)

    assert visited == ["code_generation", "testing", "debugging", "testing"]
    assert result["final_status"] == "passed"
    assert result["debugging_cycles"] == 1
    assert result["testing_report"]["overall_status"] == "passed"


def test_graph_exposes_mermaid_topology(monkeypatch):
    install_fake_langgraph(monkeypatch)
    monkeypatch.setattr(workflow_graph, "run_code_generation_node", lambda state: {})
    monkeypatch.setattr(workflow_graph, "run_testing_node", lambda state: {})
    monkeypatch.setattr(workflow_graph, "run_debugging_node", lambda state: {})
    assert "flowchart" in workflow_graph.workflow_mermaid()
