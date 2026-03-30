"""Conftest: set OPENAI_API_KEY and shim kagent modules before imports."""

import os
import sys
from types import ModuleType
from unittest.mock import MagicMock

# Must be set before rca_agent.agent is imported (module-level validation)
os.environ.setdefault("OPENAI_API_KEY", "test-key")

# KAgentCheckpointer() is called at module level without args, but the real
# class requires backend connectivity. We shim it with a stub that extends
# BaseCheckpointSaver so langgraph's isinstance check passes.

if "kagent.langgraph" not in sys.modules:
    from langgraph.checkpoint.base import BaseCheckpointSaver

    class _StubCheckpointer(BaseCheckpointSaver):
        """Minimal checkpointer stub for tests."""

        def __init__(self, *args, **kwargs):
            pass

        def put(self, *a, **kw):
            pass

        def get_tuple(self, *a, **kw):
            return None

        def list(self, *a, **kw):
            return iter([])

        def put_writes(self, *a, **kw):
            pass

    _mod = ModuleType("kagent.langgraph")
    _mod.__path__ = []
    _mod.KAgentCheckpointer = _StubCheckpointer
    _mod.KAgentApp = MagicMock()
    sys.modules["kagent.langgraph"] = _mod

if "kagent.core" not in sys.modules:
    _core = ModuleType("kagent.core")
    _core.KAgentConfig = MagicMock()
    sys.modules["kagent.core"] = _core
