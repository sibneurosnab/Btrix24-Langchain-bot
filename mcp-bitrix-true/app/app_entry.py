from fastmcp import FastMCP

app = FastMCP(
    name="Bitrix MCP",
    version="1.1.0",
    instructions="Инструменты CRM Bitrix24",
)

from app.mcp_tools import (  # noqa: E402,F401
    aggregation_tools,
    analysis_tools,
    call_tools,
    comprehensive_tools,
    deal_tools,
    dialogue_tools,
    lead_tools,
    manager_tools,
    report_tools,
    stage_tools,
)

http_app = app.http_app(
    path="/", transport="http", stateless_http=True, json_response=True
)
