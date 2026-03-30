"""CLI entry point for the RCA Agent.

Supports two modes:
- Local dev: standalone A2A server with in-memory task store (default)
- Kagent: full KAgentApp with backend checkpointing (set KAGENT_URL)
"""

import json
import os
from pathlib import Path

import uvicorn
from a2a.types import AgentCard


def _load_agent_card() -> AgentCard:
    agent_card_path = Path(__file__).parent / "agent-card.json"
    with open(agent_card_path) as f:
        return AgentCard(**json.load(f))


def _build_local_app(agent_card: AgentCard):
    """Build a standalone A2A server for local development."""
    from a2a.server.apps.jsonrpc import A2AStarletteApplication
    from a2a.server.request_handlers import DefaultRequestHandler
    from a2a.server.tasks import InMemoryTaskStore
    from fastapi import FastAPI
    from kagent.langgraph._executor import LangGraphAgentExecutor

    from rca_agent.agent import compile_graph

    graph = compile_graph()
    executor = LangGraphAgentExecutor(graph=graph, app_name="rca-agent")
    task_store = InMemoryTaskStore()
    handler = DefaultRequestHandler(agent_executor=executor, task_store=task_store)
    a2a_app = A2AStarletteApplication(agent_card=agent_card, http_handler=handler)

    app = FastAPI(title="RCA Agent (local)")
    a2a_app.add_routes_to_app(app)
    return app


def _build_kagent_app(agent_card: AgentCard):
    """Build a KAgentApp for deployment with a Kagent backend."""
    import httpx
    from kagent.core import KAgentConfig
    from kagent.langgraph import KAgentApp, KAgentCheckpointer

    from rca_agent.agent import compile_graph

    config = KAgentConfig()
    client = httpx.AsyncClient(base_url=config.url)
    checkpointer = KAgentCheckpointer(client=client, app_name=config.app_name)
    graph = compile_graph(checkpointer=checkpointer)

    kagent_app = KAgentApp(graph=graph, agent_card=agent_card, config=config)
    return kagent_app.build()


def main() -> None:
    agent_card = _load_agent_card()

    if os.environ.get("KAGENT_URL"):
        app = _build_kagent_app(agent_card)
    else:
        app = _build_local_app(agent_card)

    uvicorn.run(app, host="0.0.0.0", port=8080)


if __name__ == "__main__":
    main()
