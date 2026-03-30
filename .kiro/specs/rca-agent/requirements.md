# Requirements Document

## Introduction

The RCA (Root Cause Analysis) Agent is an AI-powered agent built with the LangGraph framework and Kagent framework. It receives alerts and notifications via the A2A (Agent-to-Agent) protocol, analyzes alert data, and performs structured root cause analysis by pulling logs, related alerts, source code, and runbooks through MCP tools. The agent follows a systematic investigation workflow and supports human-in-the-loop interaction for critical decisions.

## Glossary

- **RCA_Agent**: The AI-powered Root Cause Analysis agent application that receives alerts and performs investigation workflows to identify root causes.
- **A2A_Protocol**: Google's open Agent-to-Agent protocol (HTTP + JSON-RPC + SSE) used for inter-agent communication. Agents expose agent cards and receive tasks/messages.
- **Agent_Card**: A JSON document exposed at `.well-known/agent.json` that describes the agent's name, capabilities, skills, and supported input/output modes per the A2A protocol.
- **MCP_Tool**: A tool callable by the LLM agent during investigation, implemented using the LangChain `@tool` decorator, that interfaces with external systems (logging, alerting, source code, runbooks).
- **Alert**: An incoming notification or event received via A2A protocol containing details about a system issue (severity, source service, description, timestamp).
- **Investigation_State**: The LangGraph `StateGraph` state object that tracks the current phase of the RCA workflow, accumulated messages, gathered evidence, and findings.
- **Runbook**: A documented procedure for diagnosing and resolving known issues, retrievable via MCP tools.
- **KAgentCheckpointer**: The Kagent-provided checkpointer that persists LangGraph state across sessions via the Kagent backend.
- **System_Prompt**: The LLM system prompt that guides the RCA_Agent through structured root cause analysis methodology.
- **HITL_Interrupt**: A human-in-the-loop interrupt point using LangGraph's `interrupt` mechanism, pausing execution to request human approval before proceeding with critical actions.
- **RCA_Report**: The structured output artifact produced by the RCA_Agent containing root cause findings, evidence, and remediation suggestions.

## Requirements

### Requirement 1: Alert Reception via A2A Protocol

**User Story:** As an operations engineer, I want the RCA Agent to receive alerts via the A2A protocol, so that it can automatically begin root cause analysis when incidents occur.

#### Acceptance Criteria

1. WHEN an A2A task message containing alert details is received, THE RCA_Agent SHALL parse the alert payload and extract severity, source service, description, and timestamp fields.
2. WHEN an A2A task message is received with missing or malformed alert fields, THE RCA_Agent SHALL respond with an error artifact describing the validation failure.
3. THE RCA_Agent SHALL expose an Agent_Card at the A2A-defined endpoint describing its name, version, capabilities, and skills.
4. THE Agent_Card SHALL declare streaming capability and text as the default input and output mode.

### Requirement 2: Agent Card and Skills Declaration

**User Story:** As a platform operator, I want the RCA Agent to declare its skills in the agent card, so that other agents and systems can discover its RCA capabilities.

#### Acceptance Criteria

1. THE Agent_Card SHALL include a skill with id "root-cause-analysis" describing the ability to analyze alerts and identify root causes.
2. THE Agent_Card SHALL include a skill with id "log-analysis" describing the ability to pull and analyze logs from affected services.
3. THE Agent_Card SHALL include a skill with id "runbook-lookup" describing the ability to retrieve and apply runbook procedures for known issues.
4. THE Agent_Card SHALL include tags for each skill that categorize the skill by domain (e.g., "observability", "incident-response", "debugging").

### Requirement 3: System Prompt and RCA Methodology

**User Story:** As an operations engineer, I want the RCA Agent to follow a structured RCA methodology, so that investigations are thorough and consistent.

#### Acceptance Criteria

1. THE System_Prompt SHALL instruct the RCA_Agent to follow a five-phase investigation workflow: receive alert, gather context, correlate data, identify root cause, and suggest remediation.
2. THE System_Prompt SHALL instruct the RCA_Agent to use available MCP_Tools to gather evidence before drawing conclusions.
3. THE System_Prompt SHALL instruct the RCA_Agent to consider multiple potential root causes and rank them by likelihood based on gathered evidence.
4. THE System_Prompt SHALL instruct the RCA_Agent to produce a structured RCA_Report as the final output.

### Requirement 4: MCP Tool — Log Retrieval

**User Story:** As an operations engineer, I want the RCA Agent to pull logs from affected services, so that it can analyze log data for error patterns and anomalies.

#### Acceptance Criteria

1. WHEN the RCA_Agent invokes the log retrieval MCP_Tool with a service name and time range, THE MCP_Tool SHALL return log entries matching the specified service and time range.
2. IF the log retrieval MCP_Tool receives an invalid service name or time range, THEN THE MCP_Tool SHALL return a descriptive error message indicating the invalid parameter.
3. THE log retrieval MCP_Tool SHALL accept an optional severity filter parameter to narrow results to specific log levels.

### Requirement 5: MCP Tool — Related Alerts Retrieval

**User Story:** As an operations engineer, I want the RCA Agent to fetch related alerts, so that it can correlate multiple signals and identify broader incident patterns.

#### Acceptance Criteria

1. WHEN the RCA_Agent invokes the related alerts MCP_Tool with a source alert identifier and a time window, THE MCP_Tool SHALL return alerts that occurred within the specified time window.
2. THE related alerts MCP_Tool SHALL accept an optional service filter parameter to scope results to specific services.
3. IF no related alerts are found, THEN THE MCP_Tool SHALL return an empty result set with a message indicating no related alerts were found.

### Requirement 6: MCP Tool — Source Code Retrieval

**User Story:** As an operations engineer, I want the RCA Agent to retrieve source code for affected services, so that it can inspect recent changes and identify code-level issues.

#### Acceptance Criteria

1. WHEN the RCA_Agent invokes the source code MCP_Tool with a service name and file path, THE MCP_Tool SHALL return the contents of the specified file.
2. THE source code MCP_Tool SHALL accept an optional git reference parameter to retrieve code at a specific commit or branch.
3. IF the specified file or service is not found, THEN THE MCP_Tool SHALL return a descriptive error message.

### Requirement 7: MCP Tool — Runbook Lookup

**User Story:** As an operations engineer, I want the RCA Agent to look up runbooks for known issues, so that it can suggest established remediation procedures.

#### Acceptance Criteria

1. WHEN the RCA_Agent invokes the runbook MCP_Tool with a search query, THE MCP_Tool SHALL return matching runbook entries ranked by relevance.
2. THE runbook MCP_Tool SHALL accept an optional service filter parameter to scope results to runbooks for a specific service.
3. IF no matching runbooks are found, THEN THE MCP_Tool SHALL return an empty result set with a message indicating no runbooks matched the query.

### Requirement 8: LangGraph Investigation Workflow

**User Story:** As a developer, I want the RCA Agent to use a LangGraph StateGraph for the investigation workflow, so that the investigation process is structured, observable, and resumable.

#### Acceptance Criteria

1. THE RCA_Agent SHALL define an Investigation_State using a TypedDict with an annotated messages list managed by LangGraph's `add_messages` reducer.
2. THE RCA_Agent SHALL implement a `call_model` node that sends the current state messages to the LLM with bound MCP_Tools.
3. THE RCA_Agent SHALL implement a `run_tools` node that executes tool calls returned by the LLM and appends tool results to the state.
4. THE RCA_Agent SHALL implement conditional edge routing that directs flow to `run_tools` when the LLM response contains tool calls, and to the END node when no tool calls are present.
5. THE RCA_Agent SHALL compile the StateGraph with a KAgentCheckpointer instance for state persistence across sessions.

### Requirement 9: Human-in-the-Loop for Critical Actions

**User Story:** As an operations engineer, I want the RCA Agent to pause and request human approval before executing critical actions, so that I maintain control over high-impact investigation steps.

#### Acceptance Criteria

1. WHEN the RCA_Agent determines a remediation action is critical (e.g., service restart, configuration change), THE RCA_Agent SHALL trigger an HITL_Interrupt with a description of the proposed action and wait for human approval.
2. WHEN a human approves the HITL_Interrupt, THE RCA_Agent SHALL proceed with the proposed action.
3. WHEN a human rejects the HITL_Interrupt, THE RCA_Agent SHALL skip the proposed action and continue the investigation with an alternative approach.

### Requirement 10: RCA Report Generation

**User Story:** As an operations engineer, I want the RCA Agent to produce a structured RCA report, so that I have a clear summary of findings and recommended actions.

#### Acceptance Criteria

1. WHEN the investigation workflow reaches the conclusion phase, THE RCA_Agent SHALL produce an RCA_Report containing: alert summary, timeline of events, evidence gathered, identified root cause, confidence level, and recommended remediation steps.
2. THE RCA_Agent SHALL return the RCA_Report as an A2A artifact in the task response.
3. IF the RCA_Agent cannot determine a root cause with sufficient evidence, THEN THE RCA_Agent SHALL state the investigation is inconclusive and list the evidence gaps.

### Requirement 11: Project Structure and Deployment

**User Story:** As a platform operator, I want the RCA Agent to follow the Kagent project structure and deployment patterns, so that it integrates seamlessly with the Kagent platform.

#### Acceptance Criteria

1. THE RCA_Agent project SHALL follow the Kagent sample project structure with: `Dockerfile`, `agent.yaml`, `pyproject.toml`, and a Python package directory containing `__init__.py`, `agent-card.json`, `agent.py`, and `cli.py`.
2. THE `cli.py` SHALL load the Agent_Card, create a KAgentApp instance with the LangGraph graph, and run the application using uvicorn.
3. THE `agent.yaml` SHALL define a Kagent Agent CRD of type BYO with the appropriate container image and environment variable configuration for the OpenAI API key.
4. THE `Dockerfile` SHALL use the `ghcr.io/astral-sh/uv:python3.13-trixie-slim` base image and install dependencies using `uv sync`.
5. THE `pyproject.toml` SHALL declare dependencies on `kagent-langgraph`, `langgraph`, `langchain-core`, `langchain-openai`, and `langgraph-checkpoint-sqlite`.

### Requirement 12: LLM Configuration

**User Story:** As a developer, I want the RCA Agent to use a configurable LLM, so that I can choose the appropriate model for the investigation task.

#### Acceptance Criteria

1. THE RCA_Agent SHALL initialize the LLM using `ChatOpenAI` with a configurable model name defaulting to "gpt-4o-mini".
2. THE RCA_Agent SHALL bind all defined MCP_Tools to the LLM instance so the LLM can invoke tools during investigation.
3. IF the OPENAI_API_KEY environment variable is not set, THEN THE RCA_Agent SHALL fail with a descriptive error message at startup.
