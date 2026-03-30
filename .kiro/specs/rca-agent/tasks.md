# Tasks

## Task 1: Project scaffolding and configuration files

- [x] 1.1 Create project directory structure: `rca_agent/` package with `__init__.py`
- [x] 1.2 Create `pyproject.toml` with dependencies: kagent-langgraph, langgraph>=0.2.0, langchain-core>=0.3.0, langchain-openai>=0.3.0, langgraph-checkpoint-sqlite>=2.0.0, and dev dependencies: pytest, hypothesis
- [x] 1.3 Create `rca_agent/agent-card.json` with name "rca-agent", version "0.1.0", streaming capability, text input/output modes, and three skills (root-cause-analysis, log-analysis, runbook-lookup) with domain tags
- [x] 1.4 Create `agent.yaml` Kagent Agent CRD of type BYO with container image and OPENAI_API_KEY env from secret
- [x] 1.5 Create `Dockerfile` using `ghcr.io/astral-sh/uv:python3.13-trixie-slim` base image with `uv sync --locked --no-dev` and `uv run` entrypoint

## Task 2: MCP Tools implementation

- [x] 2.1 Implement `get_logs` tool with parameters: service_name (str), start_time (str), end_time (str), severity (str | None) — returns log entries or error message for invalid params
- [x] 2.2 Implement `get_related_alerts` tool with parameters: alert_id (str), time_window_minutes (int), service_filter (str | None) — returns related alerts or empty result message
- [x] 2.3 Implement `get_source_code` tool with parameters: service_name (str), file_path (str), git_ref (str | None) — returns file contents or error message for not found
- [x] 2.4 Implement `get_runbook` tool with parameters: query (str), service_filter (str | None) — returns matching runbooks ranked by relevance or empty result message

## Task 3: LangGraph investigation workflow (agent.py)

- [x] 3.1 Define `InvestigationState` TypedDict with annotated messages list using `add_messages` reducer
- [x] 3.2 Define the system prompt string encoding the five-phase RCA methodology
- [x] 3.3 Initialize `ChatOpenAI` LLM with configurable model name (default "gpt-4o-mini") and bind all MCP tools
- [x] 3.4 Implement `call_model` async node that sends state messages to the LLM
- [x] 3.5 Implement `run_tools` async node that executes tool calls from AIMessage and appends ToolMessages to state, with HITL interrupt for critical remediation actions
- [x] 3.6 Implement `should_continue` routing function that returns "run_tools" when tool calls are present, END otherwise
- [x] 3.7 Build and compile the StateGraph with START → call_model → should_continue → (run_tools | END), run_tools → call_model, using KAgentCheckpointer

## Task 4: CLI entry point (cli.py)

- [x] 4.1 Implement `cli.py` that loads agent-card.json, creates KAgentConfig, builds KAgentApp with the compiled graph, and runs via uvicorn

## Task 5: Unit tests

- [x] 5.1 Test agent-card.json contains required fields: name, version, capabilities.streaming, defaultInputModes, defaultOutputModes, and all three skills with correct IDs and tags
- [x] 5.2 Test system prompt contains references to all five investigation phases, tool usage, multiple root causes, and structured report
- [x] 5.3 Test InvestigationState is a TypedDict with correct messages annotation
- [x] 5.4 Test compiled graph has call_model and run_tools nodes and uses KAgentCheckpointer
- [x] 5.5 Test LLM is initialized with default model "gpt-4o-mini" and all tools are bound
- [x] 5.6 Test startup fails with descriptive error when OPENAI_API_KEY is not set
- [x] 5.7 Test HITL interrupt triggers for critical actions, approval proceeds, rejection skips
- [x] 5.8 Test empty result handling for get_related_alerts and get_runbook tools

## Task 6: Property-based tests

- [x] 6.1 Property test: Alert parsing extracts all required fields — generate random valid alert payloads, verify field extraction (Property 1)
- [x] 6.2 Property test: Invalid alert payloads produce validation errors — generate payloads with missing/malformed fields, verify error responses (Property 2)
- [x] 6.3 Property test: Log retrieval returns entries matching all filter criteria — generate random log datasets and query params, verify filtering (Property 3)
- [x] 6.4 Property test: Invalid log retrieval parameters produce errors — generate invalid params, verify error messages (Property 4)
- [x] 6.5 Property test: Related alerts retrieval returns temporally and service-scoped results — generate random alert datasets and filters, verify results (Property 5)
- [x] 6.6 Property test: Source code retrieval returns file contents for valid parameters — generate valid params, verify content (Property 6)
- [x] 6.7 Property test: Invalid source code parameters produce errors — generate non-existent params, verify errors (Property 7)
- [x] 6.8 Property test: Runbook lookup returns relevant, filtered results — generate random datasets and queries, verify ordering and filtering (Property 8)
- [x] 6.9 Property test: run_tools executes all tool calls and appends results — generate AIMessages with tool calls, verify execution (Property 9)
- [x] 6.10 Property test: Conditional routing based on tool calls presence — generate AIMessages with/without tool calls, verify routing (Property 10)
- [x] 6.11 Property test: RCA report contains all required fields — generate random report data, verify completeness (Property 11)
