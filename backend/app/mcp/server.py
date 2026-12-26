
from mcp.server import MCPServer

mcp = MCPServer("AgentAxis AI")


@mcp.tool()
def server_status() -> dict:
    """Check whether the AgentAxis MCP server is responding."""
    return {
        "server": "AgentAxis AI",
        "status": "running",
        "transport": "stdio",
        "ai_provider": "Google Gemini",
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
