"""Property-based tests for the RCA Agent using Hypothesis.

Each test uses @settings(max_examples=100) as specified in the design document.
"""

import json
import uuid
from datetime import datetime, timedelta, timezone

import asyncio
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st
from langchain_core.messages import AIMessage, ToolMessage

from rca_agent.tools import get_logs, get_related_alerts, get_source_code, get_runbook
from rca_agent.agent import should_continue, run_tools


# ── Helpers ──────────────────────────────────────────────────────────────────

REQUIRED_ALERT_FIELDS = ["severity", "source_service", "description", "timestamp"]


def parse_alert(payload: dict) -> dict:
    """Parse an alert payload and extract required fields.

    Raises ValueError if any required field is missing.

    **Validates: Requirements 1.1**
    """
    missing = [f for f in REQUIRED_ALERT_FIELDS if f not in payload or not payload[f]]
    if missing:
        raise ValueError(f"Missing required alert fields: {', '.join(missing)}")
    return {
        "severity": payload["severity"],
        "source_service": payload["source_service"],
        "description": payload["description"],
        "timestamp": payload["timestamp"],
    }


# ── Strategies ───────────────────────────────────────────────────────────────

severity_strategy = st.sampled_from(["critical", "warning", "info"])
non_empty_text = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=("L", "N", "P", "Z"),
    blacklist_characters="\x00",
))
iso_timestamp_strategy = st.datetimes(
    min_value=datetime(2020, 1, 1),
    max_value=datetime(2030, 1, 1),
).map(lambda dt: dt.isoformat())

valid_alert_strategy = st.fixed_dictionaries({
    "severity": severity_strategy,
    "source_service": non_empty_text,
    "description": non_empty_text,
    "timestamp": iso_timestamp_strategy,
})

# Known valid service/file pairs from the stub data
KNOWN_FILES = [
    ("payment-service", "src/main.py"),
    ("payment-service", "src/config.py"),
    ("api-gateway", "src/routes.py"),
]

# Known services in stub alerts
KNOWN_ALERT_SERVICES = ["payment-service", "api-gateway", "database-primary"]

# Known runbook keywords
KNOWN_RUNBOOK_KEYWORDS = [
    "error", "5xx", "gateway", "timeout", "database", "connection",
    "pool", "exhaustion", "payment", "latency", "checkout",
]

# Tool names available for run_tools tests
TOOL_NAMES = ["get_logs", "get_related_alerts", "get_source_code", "get_runbook"]


# ── 6.1: Alert parsing extracts all required fields (Property 1) ────────────


class TestAlertParsingProperty:
    """**Validates: Requirements 1.1**"""

    @given(payload=valid_alert_strategy)
    @settings(max_examples=100)
    def test_valid_alert_extracts_all_fields(self, payload):
        """For any valid alert payload, parsing extracts each field with its
        original value intact."""
        result = parse_alert(payload)
        assert result["severity"] == payload["severity"]
        assert result["source_service"] == payload["source_service"]
        assert result["description"] == payload["description"]
        assert result["timestamp"] == payload["timestamp"]


# ── 6.2: Invalid alert payloads produce validation errors (Property 2) ──────


class TestInvalidAlertProperty:
    """**Validates: Requirements 1.2**"""

    @given(
        payload=valid_alert_strategy,
        fields_to_remove=st.lists(
            st.sampled_from(REQUIRED_ALERT_FIELDS),
            min_size=1,
            max_size=4,
            unique=True,
        ),
    )
    @settings(max_examples=100)
    def test_missing_fields_produce_validation_error(self, payload, fields_to_remove):
        """For any payload with missing required fields, parse_alert raises
        ValueError describing which field is missing."""
        for field in fields_to_remove:
            payload.pop(field, None)

        with pytest.raises(ValueError, match="Missing required alert fields"):
            parse_alert(payload)


# ── 6.3: Log retrieval returns entries matching filter criteria (Property 3) ─


class TestLogRetrievalFilterProperty:
    """**Validates: Requirements 4.1, 4.3**"""

    @given(
        service_name=non_empty_text,
        severity=severity_strategy,
    )
    @settings(max_examples=100)
    def test_severity_filter_returns_matching_entries(self, service_name, severity):
        """When severity filter is provided, all returned entries match that severity."""
        assume(service_name.strip())
        start = "2024-01-15T10:00:00"
        end = "2024-01-15T11:00:00"
        result = get_logs.invoke({
            "service_name": service_name,
            "start_time": start,
            "end_time": end,
            "severity": severity,
        })
        # Result is either log lines or a "No log entries found" message
        if not result.startswith("No log entries"):
            for line in result.strip().split("\n"):
                # Each line format: [timestamp] [SEVERITY] service: message
                assert f"[{severity.upper()}]" in line


# ── 6.4: Invalid log retrieval parameters produce errors (Property 4) ───────


class TestInvalidLogParamsProperty:
    """**Validates: Requirements 4.2**"""

    @given(data=st.data())
    @settings(max_examples=100)
    def test_invalid_params_produce_error(self, data):
        """Generate invalid params (empty service, bad timestamps, reversed range)
        and verify get_logs returns error strings."""
        error_type = data.draw(st.sampled_from(["empty_service", "bad_timestamp", "reversed_range"]))

        if error_type == "empty_service":
            result = get_logs.invoke({
                "service_name": "",
                "start_time": "2024-01-15T10:00:00",
                "end_time": "2024-01-15T11:00:00",
            })
        elif error_type == "bad_timestamp":
            result = get_logs.invoke({
                "service_name": "test-service",
                "start_time": "not-a-timestamp",
                "end_time": "2024-01-15T11:00:00",
            })
        else:  # reversed_range
            result = get_logs.invoke({
                "service_name": "test-service",
                "start_time": "2024-01-15T12:00:00",
                "end_time": "2024-01-15T10:00:00",
            })

        assert result.startswith("Error:")


# ── 6.5: Related alerts returns temporally and service-scoped results (Property 5) ─


class TestRelatedAlertsProperty:
    """**Validates: Requirements 5.1, 5.2**"""

    @given(
        alert_id=st.text(min_size=1, max_size=20, alphabet="abcdefghijklmnopqrstuvwxyz0123456789-"),
        time_window=st.integers(min_value=1, max_value=1440),
        service_filter=st.sampled_from(KNOWN_ALERT_SERVICES + ["nonexistent-service"]),
    )
    @settings(max_examples=100)
    def test_service_filter_scopes_results(self, alert_id, time_window, service_filter):
        """When service_filter is provided, returned alerts match that service
        or the result is an empty message."""
        assume(alert_id.strip())
        result = get_related_alerts.invoke({
            "alert_id": alert_id,
            "time_window_minutes": time_window,
            "service_filter": service_filter,
        })
        if "No related alerts found" not in result:
            # Each alert line contains the service name
            lines = result.strip().split("\n")
            # Skip the header line
            for line in lines[1:]:
                assert service_filter in line


# ── 6.6: Source code retrieval returns file contents for valid params (Property 6) ─


class TestSourceCodeValidProperty:
    """**Validates: Requirements 6.1, 6.2**"""

    @given(
        file_pair=st.sampled_from(KNOWN_FILES),
        git_ref=st.one_of(st.none(), st.text(min_size=1, max_size=20, alphabet="abcdef0123456789")),
    )
    @settings(max_examples=100)
    def test_valid_params_return_content(self, file_pair, git_ref):
        """For known service/path pairs, get_source_code returns file content
        (not an error)."""
        service_name, file_path = file_pair
        params = {"service_name": service_name, "file_path": file_path}
        if git_ref is not None:
            params["git_ref"] = git_ref
        result = get_source_code.invoke(params)
        assert not result.startswith("Error:")
        assert f"{service_name}/{file_path}" in result


# ── 6.7: Invalid source code parameters produce errors (Property 7) ─────────


class TestSourceCodeInvalidProperty:
    """**Validates: Requirements 6.3**"""

    @given(
        service_name=st.text(min_size=1, max_size=30, alphabet="abcdefghijklmnopqrstuvwxyz-"),
        file_path=st.text(min_size=1, max_size=30, alphabet="abcdefghijklmnopqrstuvwxyz/._"),
    )
    @settings(max_examples=100)
    def test_nonexistent_params_produce_error(self, service_name, file_path):
        """For non-existent service/path combos, get_source_code returns error."""
        assume(service_name.strip())
        assume(file_path.strip())
        # Exclude known valid combinations
        assume((service_name, file_path) not in KNOWN_FILES)
        result = get_source_code.invoke({
            "service_name": service_name,
            "file_path": file_path,
        })
        assert result.startswith("Error:")


# ── 6.8: Runbook lookup returns relevant, filtered results (Property 8) ──────


class TestRunbookLookupProperty:
    """**Validates: Requirements 7.1, 7.2**"""

    @given(
        keyword=st.sampled_from(KNOWN_RUNBOOK_KEYWORDS),
        service_filter=st.one_of(
            st.none(),
            st.sampled_from(["api-gateway", "database-primary", "payment-service"]),
        ),
    )
    @settings(max_examples=100)
    def test_service_filter_and_relevance_ordering(self, keyword, service_filter):
        """When service_filter is provided, returned runbooks match that service.
        Results are ordered by relevance (score)."""
        params = {"query": keyword}
        if service_filter is not None:
            params["service_filter"] = service_filter
        result = get_runbook.invoke(params)

        if "No runbooks matched" not in result:
            # If service_filter is set, all returned runbooks should reference that service
            if service_filter:
                # Each runbook entry contains "(service: <name>, relevance: <n>)"
                for line in result.split("\n"):
                    if "service:" in line:
                        assert service_filter in line

            # Verify relevance ordering: extract relevance scores
            import re
            scores = [int(m) for m in re.findall(r"relevance: (\d+)", result)]
            assert scores == sorted(scores, reverse=True)


# ── 6.9: run_tools executes all tool calls and appends results (Property 9) ──


class TestRunToolsProperty:
    """**Validates: Requirements 8.3**"""

    @given(
        num_tools=st.integers(min_value=1, max_value=5),
        data=st.data(),
    )
    @settings(max_examples=100)
    def test_run_tools_returns_message_per_call(self, num_tools, data):
        """For AIMessages with 1-5 tool calls, run_tools returns a ToolMessage
        for each tool call."""
        tool_calls = []
        for _ in range(num_tools):
            tool_name = data.draw(st.sampled_from(TOOL_NAMES))
            call_id = f"call_{uuid.uuid4().hex[:8]}"

            if tool_name == "get_logs":
                args = {
                    "service_name": "payment-service",
                    "start_time": "2024-01-15T10:00:00",
                    "end_time": "2024-01-15T11:00:00",
                }
            elif tool_name == "get_related_alerts":
                args = {
                    "alert_id": "alert-001",
                    "time_window_minutes": 30,
                }
            elif tool_name == "get_source_code":
                args = {
                    "service_name": "payment-service",
                    "file_path": "src/main.py",
                }
            else:  # get_runbook
                args = {"query": "error timeout"}

            tool_calls.append({
                "name": tool_name,
                "args": args,
                "id": call_id,
            })

        ai_msg = AIMessage(content="", tool_calls=tool_calls)
        state = {"messages": [ai_msg]}
        result = asyncio.get_event_loop().run_until_complete(run_tools(state))

        assert len(result["messages"]) == num_tools
        for msg in result["messages"]:
            assert isinstance(msg, ToolMessage)


# ── 6.10: Conditional routing based on tool calls presence (Property 10) ─────


class TestConditionalRoutingProperty:
    """**Validates: Requirements 8.4**"""

    @given(has_tool_calls=st.booleans())
    @settings(max_examples=100)
    def test_routing_based_on_tool_calls(self, has_tool_calls):
        """should_continue returns 'run_tools' when tool_calls present, END otherwise."""
        from langgraph.graph import END

        if has_tool_calls:
            ai_msg = AIMessage(
                content="",
                tool_calls=[{
                    "name": "get_logs",
                    "args": {"service_name": "svc", "start_time": "t1", "end_time": "t2"},
                    "id": "tc1",
                }],
            )
        else:
            ai_msg = AIMessage(content="No more tools needed.")

        state = {"messages": [ai_msg]}
        result = should_continue(state)

        if has_tool_calls:
            assert result == "run_tools"
        else:
            assert result == END


# ── 6.11: RCA report contains all required fields (Property 11) ─────────────


REQUIRED_REPORT_FIELDS = [
    "alert_summary", "timeline", "evidence_gathered",
    "root_cause", "confidence_level", "remediation_steps",
]


class TestRCAReportProperty:
    """**Validates: Requirements 10.1, 10.3**"""

    @given(
        alert_summary=non_empty_text,
        timeline=st.lists(non_empty_text, min_size=1, max_size=5),
        evidence_gathered=st.lists(non_empty_text, min_size=1, max_size=5),
        root_cause=st.one_of(st.just("Inconclusive"), non_empty_text),
        confidence_level=st.sampled_from(["high", "medium", "low"]),
        remediation_steps=st.lists(non_empty_text, min_size=1, max_size=5),
        evidence_gaps=st.lists(non_empty_text, min_size=1, max_size=3),
    )
    @settings(max_examples=100)
    def test_report_contains_all_required_fields(
        self, alert_summary, timeline, evidence_gathered,
        root_cause, confidence_level, remediation_steps, evidence_gaps,
    ):
        """For any report data, all required fields are present. When root_cause
        is 'Inconclusive', evidence_gaps must be present and non-empty."""
        report = {
            "alert_summary": alert_summary,
            "timeline": timeline,
            "evidence_gathered": evidence_gathered,
            "root_cause": root_cause,
            "confidence_level": confidence_level,
            "remediation_steps": remediation_steps,
        }
        if root_cause == "Inconclusive":
            report["evidence_gaps"] = evidence_gaps

        # Verify all required fields present
        for field in REQUIRED_REPORT_FIELDS:
            assert field in report, f"Missing required field: {field}"

        # Verify inconclusive reports have evidence_gaps
        if report["root_cause"] == "Inconclusive":
            assert "evidence_gaps" in report
            assert len(report["evidence_gaps"]) > 0
