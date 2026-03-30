"""MCP Tools for the RCA Agent.

Four tools for gathering evidence during root cause analysis:
- get_logs: Retrieve log entries from services
- get_related_alerts: Fetch alerts correlated with a source alert
- get_source_code: Retrieve file contents from service repositories
- get_runbook: Look up runbook procedures by query
"""

from datetime import datetime

from langchain_core.tools import tool


@tool
def get_logs(
    service_name: str,
    start_time: str,
    end_time: str,
    severity: str | None = None,
) -> str:
    """Retrieve log entries from a service within a time range.

    Args:
        service_name: Name of the service to pull logs from.
        start_time: ISO 8601 start of time range.
        end_time: ISO 8601 end of time range.
        severity: Optional log level filter (e.g., "ERROR", "WARN").

    Returns:
        Log entries as a formatted string, or an error message.
    """
    if not service_name or not service_name.strip():
        return "Error: service_name must not be empty"

    try:
        start_dt = datetime.fromisoformat(start_time)
    except (ValueError, TypeError):
        return f"Error: Invalid start_time '{start_time}' — must be a valid ISO 8601 timestamp"

    try:
        end_dt = datetime.fromisoformat(end_time)
    except (ValueError, TypeError):
        return f"Error: Invalid end_time '{end_time}' — must be a valid ISO 8601 timestamp"

    if end_dt <= start_dt:
        return "Error: Invalid time range — end_time must be after start_time"

    # Stub: return realistic sample log entries
    sample_logs = [
        {
            "timestamp": start_time,
            "service": service_name,
            "severity": "ERROR",
            "message": f"Connection timeout to downstream dependency in {service_name}",
        },
        {
            "timestamp": start_time,
            "service": service_name,
            "severity": "WARN",
            "message": f"Retry attempt 3/5 for {service_name} health check",
        },
        {
            "timestamp": end_time,
            "service": service_name,
            "severity": "ERROR",
            "message": f"Circuit breaker opened for {service_name}",
        },
        {
            "timestamp": end_time,
            "service": service_name,
            "severity": "INFO",
            "message": f"Service {service_name} degraded mode activated",
        },
    ]

    if severity:
        sample_logs = [
            entry for entry in sample_logs if entry["severity"] == severity.upper()
        ]

    if not sample_logs:
        return f"No log entries found for service '{service_name}' in the specified time range with severity '{severity}'"

    lines = [
        f"[{entry['timestamp']}] [{entry['severity']}] {entry['service']}: {entry['message']}"
        for entry in sample_logs
    ]
    return "\n".join(lines)


@tool
def get_related_alerts(
    alert_id: str,
    time_window_minutes: int,
    service_filter: str | None = None,
) -> str:
    """Fetch alerts related to a source alert within a time window.

    Args:
        alert_id: Identifier of the source alert.
        time_window_minutes: Time window in minutes to search for related alerts.
        service_filter: Optional filter to scope results to a specific service.

    Returns:
        Related alerts as a formatted string, or an empty result message.
    """
    if not alert_id or not alert_id.strip():
        return "Error: alert_id must not be empty"

    if time_window_minutes <= 0:
        return "Error: time_window_minutes must be greater than 0"

    # Stub: return realistic sample related alerts
    sample_alerts = [
        {
            "alert_id": "alert-002",
            "service": "payment-service",
            "severity": "warning",
            "description": "Increased latency on payment-service endpoint /checkout",
            "timestamp": "2024-01-15T10:32:00Z",
        },
        {
            "alert_id": "alert-003",
            "service": "api-gateway",
            "severity": "critical",
            "description": "5xx error rate exceeded threshold on api-gateway",
            "timestamp": "2024-01-15T10:33:00Z",
        },
        {
            "alert_id": "alert-004",
            "service": "database-primary",
            "severity": "warning",
            "description": "Connection pool exhaustion on database-primary",
            "timestamp": "2024-01-15T10:31:00Z",
        },
    ]

    if service_filter:
        sample_alerts = [
            a for a in sample_alerts if a["service"] == service_filter
        ]

    if not sample_alerts:
        return "No related alerts found within the specified time window"

    lines = [
        f"[{a['timestamp']}] [{a['severity'].upper()}] {a['alert_id']} — {a['service']}: {a['description']}"
        for a in sample_alerts
    ]
    return f"Related alerts for {alert_id} (within {time_window_minutes} min):\n" + "\n".join(lines)


@tool
def get_source_code(
    service_name: str,
    file_path: str,
    git_ref: str | None = None,
) -> str:
    """Retrieve source code file contents from a service repository.

    Args:
        service_name: Name of the service.
        file_path: Path to the file to retrieve.
        git_ref: Optional git commit SHA or branch name.

    Returns:
        File contents as a string, or an error message if not found.
    """
    if not service_name or not service_name.strip():
        return "Error: service_name must not be empty"

    if not file_path or not file_path.strip():
        return "Error: file_path must not be empty"

    # Stub: simulate a small set of known files
    known_files: dict[str, dict[str, str]] = {
        "payment-service": {
            "src/main.py": (
                "# payment-service main.py\n"
                "from fastapi import FastAPI\n\n"
                "app = FastAPI()\n\n"
                "@app.get('/health')\n"
                "async def health():\n"
                "    return {'status': 'ok'}\n\n"
                "@app.post('/checkout')\n"
                "async def checkout(payload: dict):\n"
                "    # Recent change: added retry logic\n"
                "    return process_payment(payload)\n"
            ),
            "src/config.py": (
                "# payment-service config\n"
                "DATABASE_URL = 'postgresql://localhost:5432/payments'\n"
                "TIMEOUT_SECONDS = 30\n"
                "MAX_RETRIES = 3\n"
            ),
        },
        "api-gateway": {
            "src/routes.py": (
                "# api-gateway routes\n"
                "from flask import Flask\n\n"
                "app = Flask(__name__)\n\n"
                "@app.route('/api/v1/payments', methods=['POST'])\n"
                "def proxy_payment():\n"
                "    return forward_to_service('payment-service', '/checkout')\n"
            ),
        },
    }

    service_files = known_files.get(service_name)
    if service_files is None:
        return f"Error: Service '{service_name}' not found"

    content = service_files.get(file_path)
    if content is None:
        return f"Error: File '{file_path}' not found in service '{service_name}'"

    ref_info = f" (ref: {git_ref})" if git_ref else ""
    return f"--- {service_name}/{file_path}{ref_info} ---\n{content}"


@tool
def get_runbook(
    query: str,
    service_filter: str | None = None,
) -> str:
    """Look up runbook procedures matching a search query.

    Args:
        query: Search query for runbook lookup.
        service_filter: Optional filter to scope results to a specific service.

    Returns:
        Matching runbooks ranked by relevance, or an empty result message.
    """
    if not query or not query.strip():
        return "Error: query must not be empty"

    # Stub: sample runbook entries with keyword-based relevance
    sample_runbooks = [
        {
            "id": "RB-001",
            "title": "High Error Rate Troubleshooting",
            "service": "api-gateway",
            "keywords": ["error", "5xx", "error rate", "gateway", "timeout"],
            "steps": [
                "1. Check upstream service health endpoints",
                "2. Review recent deployments in the last 24h",
                "3. Check connection pool metrics",
                "4. If pool exhaustion detected, scale up or restart affected pods",
            ],
        },
        {
            "id": "RB-002",
            "title": "Database Connection Pool Exhaustion",
            "service": "database-primary",
            "keywords": ["database", "connection", "pool", "exhaustion", "timeout", "db"],
            "steps": [
                "1. Check current connection count vs max pool size",
                "2. Identify long-running queries holding connections",
                "3. Kill idle connections older than 5 minutes",
                "4. Consider increasing max_connections if load is legitimate",
            ],
        },
        {
            "id": "RB-003",
            "title": "Payment Service Latency Spike",
            "service": "payment-service",
            "keywords": ["payment", "latency", "slow", "checkout", "timeout"],
            "steps": [
                "1. Check payment provider API status page",
                "2. Review circuit breaker state",
                "3. Check for recent config changes",
                "4. Enable fallback payment processor if primary is down",
            ],
        },
    ]

    query_lower = query.lower()

    # Score runbooks by keyword match count
    scored: list[tuple[int, dict]] = []
    for rb in sample_runbooks:
        if service_filter and rb["service"] != service_filter:
            continue
        score = sum(1 for kw in rb["keywords"] if kw in query_lower)
        # Also check if query words appear in title
        score += sum(1 for word in query_lower.split() if word in rb["title"].lower())
        if score > 0:
            scored.append((score, rb))

    if not scored:
        return "No runbooks matched the query"

    # Sort by relevance (highest score first)
    scored.sort(key=lambda x: x[0], reverse=True)

    results = []
    for score, rb in scored:
        steps_text = "\n  ".join(rb["steps"])
        results.append(
            f"[{rb['id']}] {rb['title']} (service: {rb['service']}, relevance: {score})\n  {steps_text}"
        )

    return "Matching runbooks:\n\n" + "\n\n".join(results)


# Export all tools for binding to the LLM
tools = [get_logs, get_related_alerts, get_source_code, get_runbook]
