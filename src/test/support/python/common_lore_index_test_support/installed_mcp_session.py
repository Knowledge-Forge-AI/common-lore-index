"""Bounded stdio JSON-RPC session with one installed MCP child (section 8.3).

Re-exported from the tools-owned ``installed_mcp_probe`` module (CLOE-RC010-CI175-FIXES3) so tools
never import test support.
"""

from installed_mcp_probe import McpSession as McpSession
from installed_mcp_probe import McpTranscript as McpTranscript
from installed_mcp_probe import UsefulAnswer as UsefulAnswer
from installed_mcp_probe import result_digest as result_digest
from installed_mcp_probe import stderr_class as stderr_class
from installed_mcp_probe import structured as structured
from installed_mcp_probe import useful_question as useful_question

__all__ = [
    "McpSession",
    "McpTranscript",
    "UsefulAnswer",
    "result_digest",
    "stderr_class",
    "structured",
    "useful_question",
]
