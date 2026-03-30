# RCA Agent

AI-powered Root Cause Analysis agent built with [LangGraph](https://github.com/langchain-ai/langgraph) and [Kagent](https://github.com/kagent-dev/kagent). Receives alerts via the A2A (Agent-to-Agent) protocol and performs structured root cause analysis using logs, related alerts, source code, and runbooks.

## How it works

The agent follows a five-phase investigation workflow driven by a system prompt:

1. **Receive Alert** — parse and validate incoming alert details
2. **Gather Context** — pull logs, related alerts, source code, and runbooks via MCP tools
3. **Correlate Data** — identify patterns and anomalies across gathered evidence
4. **Identify Root Cause** — rank potential root causes by likelihood
5. **Suggest Remediation** — recommend actions, with human-in-the-loop approval for critical operations

The workflow is implemented as a LangGraph `StateGraph` with two nodes (`call_model` → `run_tools`) in a loop, compiled with `KAgentCheckpointer` for state persistence.

## Project structure

```
rca_agent/
├── __init__.py
├── agent.py          # LangGraph workflow, state, nodes, graph compilation
├── agent-card.json   # A2A agent card (skills, capabilities)
├── cli.py            # Entry point — boots KAgentApp via uvicorn
└── tools.py          # MCP tools (get_logs, get_related_alerts, get_source_code, get_runbook)
agent.yaml            # Kagent Agent CRD (BYO deployment)
Dockerfile
pyproject.toml
tests/
├── conftest.py
├── test_unit.py
└── test_properties.py
```

## Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) package manager
- An OpenAI API key

## Setup

```bash
# Install dependencies
uv sync

# Set your API key
export OPENAI_API_KEY="sk-..."
```

## Running locally

```bash
uv run python -m rca_agent.cli
```

The agent starts on `http://localhost:8080` with an in-memory task store — no Kagent backend needed. When `KAGENT_URL` is set, it switches to full Kagent mode with backend checkpointing.

## Running with Docker

```bash
docker build -t rca-agent .
docker run -e OPENAI_API_KEY="sk-..." -p 8080:8080 rca-agent
```

## Deploying to Kagent

```bash
# Build and push the image
docker build -t localhost:5001/rca-agent:latest .
docker push localhost:5001/rca-agent:latest

# Create the OpenAI API key secret
kubectl create secret generic kagent-openai --from-literal=OPENAI_API_KEY="sk-..."

# Apply the agent CRD
kubectl apply -f agent.yaml
```

## Configuration

| Environment variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | *(required)* | OpenAI API key |
| `RCA_MODEL_NAME` | `gpt-4o-mini` | LLM model to use |
| `KAGENT_URL` | *(unset)* | When set, enables Kagent mode with backend checkpointing. Leave unset for local dev. |
| `KAGENT_NAME` | `rca-agent` | Agent name (Kagent mode only) |
| `KAGENT_NAMESPACE` | `default` | Kubernetes namespace (Kagent mode only) |

## MCP Tools

| Tool | Description |
|---|---|
| `get_logs` | Retrieve log entries by service, time range, and optional severity filter |
| `get_related_alerts` | Fetch alerts correlated with a source alert within a time window |
| `get_source_code` | Retrieve file contents from a service repository |
| `get_runbook` | Look up runbook procedures by search query |

## Skills (A2A Agent Card)

- **root-cause-analysis** — analyze alerts and identify root causes
- **log-analysis** — pull and analyze service logs
- **runbook-lookup** — retrieve and apply runbook procedures

## Testing the agent locally

Once the agent is running (via `uv run python -m rca_agent.cli` or Docker), you can interact with it using `curl`. The agent uses the [A2A protocol](https://google.github.io/A2A/) over JSON-RPC 2.0.

Fetch the agent card:

```bash
curl http://localhost:8080/.well-known/agent.json
```

Send an alert (synchronous):

```bash
curl -X POST http://localhost:8080/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "message/send",
    "params": {
      "message": {
        "messageId": "msg-001",
        "role": "user",
        "parts": [
          {
            "kind": "text",
            "text": "Alert: severity=critical, source_service=payment-service, description=5xx error rate exceeded 10% threshold, timestamp=2024-01-15T10:30:00Z"
          }
        ]
      }
    }
  }'
```

Stream the investigation as it happens:

```bash
curl -N -X POST http://localhost:8080/ \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": "2",
    "method": "message/stream",
    "params": {
      "message": {
        "messageId": "msg-002",
        "role": "user",
        "parts": [
          {
            "kind": "text",
            "text": "Alert: severity=warning, source_service=api-gateway, description=Increased p99 latency on /api/v1/payments endpoint, timestamp=2024-01-15T10:35:00Z"
          }
        ]
      }
    }
  }'
```

## Running tests

```bash
# Install dev dependencies
uv sync --extra dev

# Run all tests
uv run python -m pytest -v

# Run only unit tests
uv run python -m pytest tests/test_unit.py -v

# Run only property-based tests
uv run python -m pytest tests/test_properties.py -v
```

Property-based tests use [Hypothesis](https://hypothesis.readthedocs.io/) with 100 examples per property.

## License

See [LICENSE](LICENSE).
