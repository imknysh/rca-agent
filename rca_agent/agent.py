"""LangGraph investigation workflow for the RCA Agent.

Defines the StateGraph with call_model and run_tools nodes,
conditional routing, and KAgentCheckpointer for state persistence.
"""

import os
from typing import Annotated

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt
from typing_extensions import TypedDict

from rca_agent.tools import tools


# --- 3.1: InvestigationState TypedDict ---

class InvestigationState(TypedDict):
    messages: Annotated[list, add_messages]


# --- 3.2: System prompt ---

SYSTEM_PROMPT = (
    "You are an expert Root Cause Analysis (RCA) agent. When you receive an alert, "
    "follow this structured investigation workflow:\n\n"
    "Phase 1 — Receive Alert: Parse the alert details (severity, source service, "
    "description, timestamp). Validate all required fields are present.\n\n"
    "Phase 2 — Gather Context: Use available tools to collect evidence:\n"
    "  - Pull logs from the affected service around the alert timestamp\n"
    "  - Fetch related alerts within a relevant time window\n"
    "  - Retrieve source code for recently changed files in the affected service\n"
    "  - Look up runbooks for the alert type or affected service\n\n"
    "Phase 3 — Correlate Data: Analyze gathered evidence to identify patterns, "
    "correlations, and anomalies across logs, alerts, and code changes.\n\n"
    "Phase 4 — Identify Root Cause: Consider multiple potential root causes. "
    "Rank them by likelihood based on the evidence. State your confidence level.\n\n"
    "Phase 5 — Suggest Remediation: Recommend specific remediation steps. "
    "Reference relevant runbooks when available. For critical actions (service restarts, "
    "configuration changes), request human approval before proceeding.\n\n"
    "Always produce a structured RCA report as your final output with: alert summary, "
    "timeline, evidence gathered, root cause, confidence level, and remediation steps. "
    "If evidence is insufficient, state the investigation is inconclusive and list evidence gaps."
)


# --- 3.3: LLM initialization ---

def _validate_api_key() -> None:
    """Validate that the OPENAI_API_KEY environment variable is set."""
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("Error: OPENAI_API_KEY environment variable is not set")


_validate_api_key()

llm = ChatOpenAI(model=os.environ.get("RCA_MODEL_NAME", "gpt-4o-mini"))
llm_with_tools = llm.bind_tools(tools)


# --- 3.4: call_model node ---

async def call_model(state: InvestigationState) -> dict:
    """Send state messages to the LLM with the system prompt prepended."""
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    response = await llm_with_tools.ainvoke(messages)
    return {"messages": [response]}


# --- 3.5: run_tools node ---

# Keywords indicating critical remediation actions requiring HITL approval
CRITICAL_ACTION_KEYWORDS = ["restart", "rollback"]

# Build a lookup dict for tools by name
_tools_by_name = {t.name: t for t in tools}


async def run_tools(state: InvestigationState) -> dict:
    """Execute tool calls from the last AIMessage and append ToolMessages.

    For critical remediation actions (tool names containing 'restart',
    'rollback', or similar), triggers a LangGraph interrupt for human approval.
    """
    last_message: AIMessage = state["messages"][-1]
    tool_messages: list[ToolMessage] = []

    for tool_call in last_message.tool_calls:
        tool_name = tool_call["name"]

        # Check if this is a critical action requiring human approval
        if any(keyword in tool_name.lower() for keyword in CRITICAL_ACTION_KEYWORDS):
            approval = interrupt(
                {
                    "action": tool_name,
                    "args": tool_call["args"],
                    "message": f"Critical action '{tool_name}' requires human approval. Approve or reject.",
                }
            )
            if not approval or (isinstance(approval, str) and approval.lower() in ("reject", "rejected", "no")):
                tool_messages.append(
                    ToolMessage(
                        content=f"Action '{tool_name}' was rejected by human operator.",
                        tool_call_id=tool_call["id"],
                    )
                )
                continue

        # Look up and invoke the tool
        tool_fn = _tools_by_name[tool_name]
        result = await tool_fn.ainvoke(tool_call["args"])
        tool_messages.append(
            ToolMessage(
                content=str(result),
                tool_call_id=tool_call["id"],
            )
        )

    return {"messages": tool_messages}


# --- 3.6: should_continue routing ---

def should_continue(state: InvestigationState) -> str:
    """Route to run_tools if the last message has tool calls, otherwise END."""
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "run_tools"
    return END


# --- 3.7: Build and compile the StateGraph ---

workflow = StateGraph(InvestigationState)
workflow.add_node("call_model", call_model)
workflow.add_node("run_tools", run_tools)

workflow.set_entry_point("call_model")
workflow.add_conditional_edges("call_model", should_continue)
workflow.add_edge("run_tools", "call_model")


def compile_graph(checkpointer=None):
    """Compile the workflow with an optional checkpointer."""
    return workflow.compile(checkpointer=checkpointer)


# Default graph without checkpointer (for testing / local dev)
graph = compile_graph()
