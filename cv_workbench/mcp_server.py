"""Official MCP SDK transport. Business code has no dependency on this module."""
import asyncio
import json

from .service import Workbench
from .tools import TOOLS, safe_call


async def serve(config_path):
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import Tool, ToolAnnotations, TextContent, CallToolResult, Resource
    from mcp.server.lowlevel.helper_types import ReadResourceContents
    from .integration import CONTRACT_URI, contract

    workbench = Workbench(config_path, actor="agent")
    server = Server("cv-workbench")

    @server.list_resources()
    async def list_resources():
        return [Resource(uri=CONTRACT_URI, name='CV interface contract', mimeType='application/json')]

    @server.read_resource()
    async def read_resource(uri):
        if str(uri) != CONTRACT_URI:
            raise ValueError('Unknown CV resource')
        return [ReadResourceContents(content=json.dumps(contract(), ensure_ascii=False),
                                     mime_type='application/json')]

    @server.list_tools()
    async def list_tools():
        readonly = {"cv_application_status", "cv_capabilities", "cv_plan_inspect", "cv_experiment_status", "cv_artifact_list"}
        return [Tool(name=name, description=value["description"], inputSchema=value["inputSchema"],
                     annotations=ToolAnnotations(readOnlyHint=name in readonly))
                for name, value in TOOLS.items()]

    @server.call_tool()
    async def execute(name, arguments):
        result = await asyncio.to_thread(safe_call, workbench, name, arguments)
        return CallToolResult(content=[TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
                              structuredContent=result, isError=not result["ok"])

    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())
