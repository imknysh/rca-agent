# Design Document: RCA Agent

## Overview

The RCA Agent is a LangGraph-based AI agent that receives alerts via the A2A (Agent-to-Agent) protocol and performs structured root cause analysis. It follows the Kagent framework patterns: a `cli.py` entry point boots a `KAgentApp` serving the LangGraph graph over A2A, while `agent.py` defines the investigation workflow as a `StateGraph` with tool-calling nodes.

The agent uses four MCP tools (log retrieval, related alerts, source code, runbook lookup) to gather evidence, follows a five-phase investigation methodology encoded in the system prompt, and supports human-in-the-loop interrupts for critical remediation actions. The final output is a structured RCA report returned as an A2A artifact.

### Key Design Decisions

- **LangGraph StateGraph** for the investigation workflow — provides structured, observable, and resumable execution with checkpointing via `KAgentCheckpointer`.
- **MCP tools as LangChain `@tool` functions** — each tool is a standalone function with typed parameters, bound to the LLM so it can invoke them during investigation.
- **System prompt drives methodology** — the five-phase RCA workflow is encoded in the system prompt rather than hard-coded graph structure, giving the LLM flexibility to adapt its investigation strategy while maintaining consistency.
- **HITL via LangGraph `interrupt`** — critical remediation actions pause execution and wait for human approval before proceeding.

## Architecture

```mermaid
graph TD
    A[A2A Task Message] -->|Alert Payload| B[KAgentApp / cli.py]
    B --> C[LangGraph StateGraph]
    
    subgraph Investigation Workflow
        C --> D[call_model node]
        D -->|Tool calls?| E{should_continue}
        E -->|Yes| F[run_tools node]
        F --> D
        E -->|No| G[END - RCA Report]
    end
    
    subgraph MCP Tools
        F --> H[get_logs]
        F --> I[get_related_alerts]
        F --> J[get_source_code]
        F --> K[get_runbook]
    end
    
    F -->|Critical action?| L[HITL Interrupt]
    L -->|Approved| F
    L -->|Rejected| D
    
    C -.->|Checkpointing| M[KAgentCheckpointer]
```

### Component Interaction Flow

1. An A2A task message arrives at the KAgentApp (uvicorn server).
2. The message is routed to the LangGraph `StateGraph`.
3. The `call_model` node sends accumulated messages (including the system prompt) to the LLM with bound tools.
4. If the LLM returns tool calls, `should_continue` routes to `run_tools`.
5. `run_tools` executes each tool call and appends `ToolMessage` results to state.
6. If a tool action is critical, an HITL interrupt pauses for human approval.
7. The loop continues until the LLM produces a final response (no tool calls) — the RCA report.
8. The report is returned as an A2A artifact.

## Components and Interfaces

### cli.py — Application Entry Point

Loads the agent card from `agent-card.json`, creates a `KAgentConfig`, builds a `KAgentApp` with the compiled LangGraph graph, and runs it via uvicorn.

```python
# Interface
def main() -> None:
    """Load agent card, build KAgentApp, run uvicorn server."""
```

### agent.py — Investigation Workflow

Defines the LangGraph StateGraph, LLM configuration, MCP tools, and graph nodes.

```python
# State
class InvestigationState(TypedDict):
    messages: Annotated[list, add_messages]

# Tools
def get_logs(service_name: str, start_time: str, end_time: str, severity: str | None = None) -> str: ...
def get_related_alerts(alert_id: str, time_window_minutes: int, service_filter: str | None = None) -> str: ...
def get_source_code(service_name: str, file_path: str, git_ref: str | None = None) -> str: ...
def get_runbook(query: str, service_filter: str | None = None) -> str: ...

# Nodes
async def call_model(state: InvestigationState) -> dict: ...
async def run_tools(state: InvestigationState) -> dict: ...

# Routing
def should_continue(state: InvestigationState) -> str: ...

# Compiled graph
graph: CompiledStateGraph
```

### agent-card.json — A2A Agent Card

Declares the agent's identity, capabilities, and skills per the A2A protocol.

```json
{
  "name": "rca-agent",
  "description": "AI-powered Root Cause Analysis agent that investigates alerts using logs, related alerts, source code, and runbooks.",
  "url": "localhost:8080",
  "version": "0.1.0",
  "capabilities": { "streaming": true },
  "defaultInputModes": ["text"],
  "defaultOutputModes": ["text"],
  "skills": [
    {
      "id": "root-cause-analysis",
      "name": "Root Cause Analysis",
      "description": "Analyze alerts and identify root causes through structured investigation.",
      "tags": ["observability", "incident-response", "debugging"]
    },
    {
      "id": "log-analysis",
      "name": "Log Analysis",
      "description": "Pull and analyze logs from affected services to identify error patterns.",
      "tags": ["observability", "logging", "debugging"]
    },
    {
      "id": "runbook-lookup",
      "name": "Runbook Lookup",
      "description": "Retrieve and apply runbook procedures for known issues.",
      "tags": ["incident-response", "remediation", "runbooks"]
    }
  ]
}
```

### agent.yaml — Kagent CRD

```yaml
apiVersion: kagent.dev/v1alpha2
kind: Agent
metadata:
  name: rca-agent
spec:
  description: AI-powered Root Cause Analysis agent
  type: BYO
  byo:
    deployment:
      image: localhost:5001/rca-agent:latest
      env:
        - name: OPENAI_API_KEY
          valueFrom:
            secretKeyRef:
              name: kagent-openai
              key: OPENAI_API_KEY
```

### System Prompt

The system prompt encodes the five-phase RCA methodology:

```
You are an expert Root Cause Analysis (RCA) agent. When you receive an alert, follow this structured investigation workflow:

Phase 1 — Receive Alert: Parse the alert details (severity, source service, description, timestamp). Validate all required fields are present.

Phase 2 — Gather Context: Use available tools to collect evidence:
  - Pull logs from the affected service around the alert timestamp
  - Fetch related alerts within a relevant time window
  - Retrieve source code for recently changed files in the affected service
  - Look up runbooks for the alert type or affected service

Phase 3 — Correlate Data: Analyze gathered evidence to identify patterns, correlations, and anomalies across logs, alerts, and code changes.

Phase 4 — Identify Root Cause: Consider multiple potential root causes. Rank them by likelihood based on the evidence. State your confidence level.

Phase 5 — Suggest Remediation: Recommend specific remediation steps. Reference relevant runbooks when available. For critical actions (service restarts, configuration changes), request human approval before proceeding.

Always produce a structured RCA report as your final output with: alert summary, timeline, evidence gathered, root cause, confidence level, and remediation steps. If evidence is insufficient, state the investigation is inconclusive and list evidence gaps.
```

## Data Models

### InvestigationState

The core LangGraph state object tracking the investigation workflow.

```python
class InvestigationState(TypedDict):
    messages: Annotated[list, add_messages]
```

The `messages` list accumulates all conversation turns: the system prompt, incoming alert messages, LLM responses (`AIMessage`), and tool results (`ToolMessage`). The `add_messages` reducer handles message deduplication and ordering.

### Alert Payload (Input)

Alerts arrive as A2A task messages. The agent expects the message text to contain alert details. The system prompt instructs the LLM to extract:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| severity | string | Yes | Alert severity level (critical, warning, info) |
| source_service | string | Yes | Name of the service that generated the alert |
| description | string | Yes | Human-readable description of the issue |
| timestamp | string | Yes | ISO 8601 timestamp of when the alert occurred |

Validation is performed by the LLM based on system prompt instructions. Missing or malformed fields result in an error artifact response.

### MCP Tool Parameters

#### get_logs

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| service_name | str | Yes | Name of the service to pull logs from |
| start_time | str | Yes | ISO 8601 start of time range |
| end_time | str | Yes | ISO 8601 end of time range |
| severity | str \| None | No | Log level filter (e.g., "ERROR", "WARN") |

#### get_related_alerts

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| alert_id | str | Yes | Identifier of the source alert |
| time_window_minutes | int | Yes | Time window in minutes to search for related alerts |
| service_filter | str \| None | No | Filter results to a specific service |

#### get_source_code

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| service_name | str | Yes | Name of the service |
| file_path | str | Yes | Path to the file to retrieve |
| git_ref | str \| None | No | Git commit SHA or branch name |

#### get_runbook

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| query | str | Yes | Search query for runbook lookup |
| service_filter | str \| None | No | Filter results to a specific service |

### RCA Report (Output)

The structured report produced at the end of investigation, returned as an A2A artifact:

| Field | Type | Description |
|-------|------|-------------|
| alert_summary | string | Summary of the triggering alert |
| timeline | list[string] | Chronological sequence of events |
| evidence_gathered | list[string] | List of evidence items collected during investigation |
| root_cause | string | Identified root cause (or "Inconclusive") |
| confidence_level | string | Confidence in the root cause (high, medium, low) |
| remediation_steps | list[string] | Recommended actions to resolve the issue |
| evidence_gaps | list[string] \| None | Missing evidence if investigation is inconclusive |


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Alert parsing extracts all required fields

*For any* valid alert payload containing severity, source_service, description, and timestamp fields, parsing the payload should extract each field with its original value intact.

**Validates: Requirements 1.1**

### Property 2: Invalid alert payloads produce validation errors

*For any* alert payload that is missing one or more required fields (severity, source_service, description, timestamp) or contains malformed values, the agent should produce an error response describing the validation failure rather than proceeding with investigation.

**Validates: Requirements 1.2**

### Property 3: Log retrieval returns entries matching all filter criteria

*For any* valid service name, time range, and optional severity filter, the log retrieval tool should return only log entries where the service matches, the timestamp falls within the specified range, and (if provided) the severity matches the filter.

**Validates: Requirements 4.1, 4.3**

### Property 4: Invalid log retrieval parameters produce errors

*For any* invalid service name (empty string, non-existent service) or malformed time range (end before start, unparseable timestamps), the log retrieval tool should return a descriptive error message indicating which parameter is invalid.

**Validates: Requirements 4.2**

### Property 5: Related alerts retrieval returns temporally and service-scoped results

*For any* alert identifier, time window, and optional service filter, the related alerts tool should return only alerts whose timestamp falls within the specified time window from the source alert, and (if provided) whose service matches the filter.

**Validates: Requirements 5.1, 5.2**

### Property 6: Source code retrieval returns file contents for valid parameters

*For any* valid service name, file path, and optional git reference, the source code retrieval tool should return the file contents corresponding to that service, path, and ref combination.

**Validates: Requirements 6.1, 6.2**

### Property 7: Invalid source code parameters produce errors

*For any* non-existent service name or file path, the source code retrieval tool should return a descriptive error message indicating what was not found.

**Validates: Requirements 6.3**

### Property 8: Runbook lookup returns relevant, filtered results

*For any* search query and optional service filter, the runbook lookup tool should return only runbooks matching the query, filtered to the specified service if provided, and ordered by relevance (highest relevance first).

**Validates: Requirements 7.1, 7.2**

### Property 9: run_tools node executes all tool calls and appends results

*For any* AIMessage containing one or more tool calls, the run_tools node should execute each tool call and append a corresponding ToolMessage to the state for every tool call in the input.

**Validates: Requirements 8.3**

### Property 10: Conditional routing based on tool calls presence

*For any* state where the last AIMessage contains tool calls, the should_continue function should return "run_tools". *For any* state where the last AIMessage contains no tool calls, the should_continue function should return END.

**Validates: Requirements 8.4**

### Property 11: RCA report contains all required fields

*For any* completed investigation, the produced RCA report should contain all required fields: alert_summary, timeline, evidence_gathered, root_cause, confidence_level, and remediation_steps. If root_cause is "Inconclusive", the report should additionally contain a non-empty evidence_gaps list.

**Validates: Requirements 10.1, 10.3**

## Error Handling

### Alert Validation Errors
- Missing or malformed alert fields → return A2A error artifact with field-level validation details.
- The LLM validates alert structure based on system prompt instructions and responds with structured error messages.

### MCP Tool Errors
- Each tool returns descriptive error strings for invalid inputs rather than raising exceptions.
- Invalid service names → "Error: Service '{name}' not found"
- Invalid time ranges → "Error: Invalid time range — end_time must be after start_time"
- File not found → "Error: File '{path}' not found in service '{name}'"
- No results → Empty result set with descriptive message (e.g., "No related alerts found within the specified time window")

### LLM / API Errors
- Missing `OPENAI_API_KEY` → fail at startup with: "Error: OPENAI_API_KEY environment variable is not set"
- LLM API failures (rate limits, timeouts) → propagated as error messages in the conversation state; the LLM can retry or report the failure.

### HITL Interrupt Handling
- Interrupt timeout → the agent should treat as rejection and continue with alternative approach.
- Malformed approval response → treat as rejection for safety.

## Testing Strategy

### Unit Tests

Unit tests cover specific examples, edge cases, and structural checks:

- **Agent card validation**: Verify the agent-card.json contains required fields (name, version, capabilities, skills), correct skill IDs, tags, and streaming capability. (Requirements 1.3, 1.4, 2.1–2.4)
- **System prompt content**: Verify the system prompt references all five investigation phases, tool usage instructions, multiple root causes, and structured report output. (Requirements 3.1–3.4)
- **State definition**: Verify InvestigationState is a TypedDict with annotated messages list. (Requirement 8.1)
- **Graph structure**: Verify the compiled graph has call_model and run_tools nodes, and uses KAgentCheckpointer. (Requirements 8.2, 8.5)
- **CLI startup**: Verify cli.py loads agent card and creates KAgentApp. (Requirement 11.2)
- **Static file checks**: Verify agent.yaml, Dockerfile, and pyproject.toml contain required content. (Requirements 11.3–11.5)
- **LLM configuration**: Verify ChatOpenAI is initialized with default model "gpt-4o-mini" and all tools are bound. (Requirements 12.1, 12.2)
- **Missing API key**: Verify startup fails with descriptive error when OPENAI_API_KEY is unset. (Requirement 12.3)
- **HITL flow**: Verify interrupt triggers on critical actions, approval proceeds, rejection skips. (Requirements 9.1–9.3)
- **Empty results**: Verify tools return proper empty result messages. (Requirements 5.3, 7.3)
- **Inconclusive report**: Verify report includes evidence gaps when root cause is inconclusive. (Requirement 10.3)

### Property-Based Tests

Property-based tests use `hypothesis` (Python) to verify universal properties across generated inputs. Each test runs a minimum of 100 iterations.

Each property test references its design document property:

- **Feature: rca-agent, Property 1: Alert parsing extracts all required fields** — Generate random valid alert payloads, verify all fields are extracted correctly.
- **Feature: rca-agent, Property 2: Invalid alert payloads produce validation errors** — Generate payloads with random missing/malformed fields, verify error responses.
- **Feature: rca-agent, Property 3: Log retrieval returns entries matching all filter criteria** — Generate random log datasets, service names, time ranges, and severity filters; verify returned logs match all criteria.
- **Feature: rca-agent, Property 4: Invalid log retrieval parameters produce errors** — Generate invalid service names and time ranges, verify error messages.
- **Feature: rca-agent, Property 5: Related alerts retrieval returns temporally and service-scoped results** — Generate random alert datasets, time windows, and service filters; verify temporal and service filtering.
- **Feature: rca-agent, Property 6: Source code retrieval returns file contents for valid parameters** — Generate valid service/path/ref combinations, verify content retrieval.
- **Feature: rca-agent, Property 7: Invalid source code parameters produce errors** — Generate non-existent service/path combinations, verify error messages.
- **Feature: rca-agent, Property 8: Runbook lookup returns relevant, filtered results** — Generate random runbook datasets, queries, and service filters; verify relevance ordering and filtering.
- **Feature: rca-agent, Property 9: run_tools node executes all tool calls and appends results** — Generate AIMessages with random tool call lists, verify all are executed and ToolMessages appended.
- **Feature: rca-agent, Property 10: Conditional routing based on tool calls presence** — Generate AIMessages with and without tool calls, verify routing returns correct target.
- **Feature: rca-agent, Property 11: RCA report contains all required fields** — Generate random report data, verify all required fields are present and inconclusive reports include evidence gaps.

### Testing Library

- **Property-based testing**: `hypothesis` — the standard Python PBT library
- **Unit testing**: `pytest`
- **Configuration**: Each property test decorated with `@settings(max_examples=100)`
