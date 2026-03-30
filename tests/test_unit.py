"""Unit tests for the RCA Agent."""

import importlib
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, ToolMessage


# ── 5.1: Agent card validation ──────────────────────────────────────────────


class TestAgentCard:
    """Test agent-card.json contains required fields and skills."""

    @pytest.fixture(autouse=True)
    def load_card(self):
        card_path = Path(__file__).parent.parent / "rca_agent" / "agent-card.json"
        with open(card_path) as f:
            self.card = json.load(f)

    def test_name_and_version(self):
        assert self.card["name"] == "rca-agent"
        assert self.card["version"] == "0.1.0"

    def test_streaming_capability(self):
        assert self.card["capabilities"]["streaming"] is True

    def test_default_input_output_modes(self):
        assert self.card["defaultInputModes"] == ["text"]
        assert self.card["defaultOutputModes"] == ["text"]

    def test_skills_count_and_ids(self):
        skills = self.card["skills"]
        assert len(skills) == 3
        skill_ids = {s["id"] for s in skills}
        assert skill_ids == {"root-cause-analysis", "log-analysis", "runbook-lookup"}

    def test_skills_have_tags(self):
        for skill in self.card["skills"]:
            assert "tags" in skill, f"Skill '{skill['id']}' missing tags"
            assert len(skill["tags"]) > 0, f"Skill '{skill['id']}' has empty tags"


# ── 5.2: System prompt validation ───────────────────────────────────────────


class TestSystemPrompt:
    """Test system prompt references all phases, tools, root causes, report."""

    @pytest.fixture(autouse=True)
    def load_prompt(self):
        from rca_agent.agent import SYSTEM_PROMPT
        self.prompt = SYSTEM_PROMPT

    def test_contains_all_five_phases(self):
        for phase in ["Phase 1", "Phase 2", "Phase 3", "Phase 4", "Phase 5"]:
            assert phase in self.prompt, f"Missing {phase}"

    def test_references_tools(self):
        assert "tool" in self.prompt.lower() or "logs" in self.prompt.lower()

    def test_references_multiple_root_causes(self):
        assert "multiple potential root causes" in self.prompt

    def test_references_structured_report(self):
        assert "structured RCA report" in self.prompt


# ── 5.3: InvestigationState TypedDict ────────────────────────────────────────


class TestInvestigationState:
    """Test InvestigationState is a TypedDict with correct annotations."""

    def test_is_typeddict(self):
        from rca_agent.agent import InvestigationState
        # TypedDict classes have __annotations__ and are subclasses of dict
        assert hasattr(InvestigationState, "__annotations__")
        assert "messages" in InvestigationState.__annotations__

    def test_messages_has_add_messages_annotation(self):
        from rca_agent.agent import InvestigationState
        from typing import get_type_hints
        hints = get_type_hints(InvestigationState, include_extras=True)
        messages_hint = hints["messages"]
        # The annotation should be Annotated[list, add_messages]
        assert hasattr(messages_hint, "__metadata__"), "messages should be Annotated"


# ── 5.4: Compiled graph structure ────────────────────────────────────────────


class TestGraphStructure:
    """Test compiled graph has expected nodes and checkpointer."""

    @pytest.fixture(autouse=True)
    def load_graph(self):
        from rca_agent.agent import graph
        self.graph = graph

    def test_has_call_model_node(self):
        assert "call_model" in self.graph.nodes

    def test_has_run_tools_node(self):
        assert "run_tools" in self.graph.nodes

    def test_uses_kagent_checkpointer(self):
        from kagent.langgraph import KAgentCheckpointer
        from rca_agent.agent import compile_graph
        checkpointer = KAgentCheckpointer(client=None, app_name="test")
        g = compile_graph(checkpointer=checkpointer)
        assert isinstance(g.checkpointer, KAgentCheckpointer)


# ── 5.5: LLM initialization ─────────────────────────────────────────────────


class TestLLMInitialization:
    """Test LLM is initialized with correct model and tools are bound."""

    def test_default_model_name(self):
        from rca_agent.agent import llm
        assert llm.model_name == "gpt-4o-mini"

    def test_tools_are_bound(self):
        from rca_agent.agent import llm_with_tools
        # llm_with_tools is created via llm.bind_tools(tools)
        # It should have bound kwargs containing tools
        assert llm_with_tools.kwargs.get("tools") is not None
        assert len(llm_with_tools.kwargs["tools"]) > 0


# ── 5.6: Missing API key error ──────────────────────────────────────────────


class TestMissingAPIKey:
    """Test startup fails with descriptive error when OPENAI_API_KEY is unset."""

    def test_raises_runtime_error_without_key(self, monkeypatch):
        # Remove the key from the environment
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)

        import rca_agent.agent as agent_module
        with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
            importlib.reload(agent_module)

        # Restore the key and reload so other tests aren't affected
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        importlib.reload(agent_module)


# ── 5.7: HITL interrupt for critical actions ─────────────────────────────────


class TestHITLInterrupt:
    """Test HITL interrupt triggers for critical actions."""

    @pytest.mark.asyncio
    async def test_critical_action_rejected_skips_tool(self):
        """When a critical tool call is rejected, it should be skipped."""
        from rca_agent.agent import run_tools

        ai_msg = AIMessage(
            content="",
            tool_calls=[
                {"name": "restart_service", "args": {"service": "api"}, "id": "tc1"}
            ],
        )
        state = {"messages": [ai_msg]}

        with patch("rca_agent.agent.interrupt", return_value="reject"):
            result = await run_tools(state)

        assert len(result["messages"]) == 1
        assert "rejected" in result["messages"][0].content.lower()

    @pytest.mark.asyncio
    async def test_critical_action_approved_executes_tool(self):
        """When a critical tool call is approved, the tool should execute."""
        from rca_agent.agent import run_tools, _tools_by_name

        mock_tool = MagicMock()
        mock_tool.ainvoke = AsyncMock(return_value="service restarted")
        ai_msg = AIMessage(
            content="",
            tool_calls=[
                {"name": "restart_service", "args": {"service": "api"}, "id": "tc2"}
            ],
        )
        state = {"messages": [ai_msg]}

        with patch("rca_agent.agent.interrupt", return_value="approve"), \
             patch.dict(_tools_by_name, {"restart_service": mock_tool}):
            result = await run_tools(state)

        assert len(result["messages"]) == 1
        assert result["messages"][0].content == "service restarted"
        mock_tool.ainvoke.assert_called_once()


# ── 5.8: Empty result handling ───────────────────────────────────────────────


class TestEmptyResultHandling:
    """Test empty result messages for get_related_alerts and get_runbook."""

    def test_get_related_alerts_no_matches(self):
        from rca_agent.tools import get_related_alerts
        result = get_related_alerts.invoke(
            {"alert_id": "alert-999", "time_window_minutes": 10,
             "service_filter": "nonexistent-service"}
        )
        assert "No related alerts found" in result

    def test_get_runbook_no_matches(self):
        from rca_agent.tools import get_runbook
        result = get_runbook.invoke(
            {"query": "xyzzy_totally_unknown_query", "service_filter": "no-such-service"}
        )
        assert "No runbooks matched the query" in result
