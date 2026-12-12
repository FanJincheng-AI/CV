"""Host-neutral CV interface contract and real MCP stdio acceptance check."""
import json
from datetime import timedelta
from pathlib import Path
import sys

from .tools import TOOLS

CONTRACT_URI = 'cv://interface'


def contract():
    return {
        'schema': 'cv-interface/1', 'transport': 'mcp-stdio',
        'tools': list(TOOLS), 'pi_required': False, 'codex_required': False,
        'model_key_required': False, 'mcp_actor': 'agent',
        'authorization': {'request_tool': 'cv_campaign_authorize',
                          'grant_owner': 'trusted_operator', 'agent_can_self_grant': False},
        'events': {'tool': 'cv_events_read', 'cursor': 'after / next_cursor',
                   'source_mode': 'host_poll', 'host_stream_schema': 'cv-event-stream/1',
                   'delivery': 'replayable_by_cursor; consumer_deduplicates_event_id',
                   'agent_wakeup': 'external_host_responsibility',
                   'new_user_authorization': False},
        'start': {'idempotency_key': 'keep stable on retry', 'acceptance_is_hardware_execution': False},
    }


async def check_mcp(config_path):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=[
        '-B', str(Path(__file__).with_name('run.py')), '--workspace', str(config_path), 'mcp'])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=20)) as session:
            await session.initialize()
            tools = await session.list_tools()
            if {row.name for row in tools.tools} != set(TOOLS):
                raise RuntimeError('MCP工具清单不一致')
            resource = await session.read_resource(CONTRACT_URI)
            facts = json.loads(resource.contents[0].text)
            if facts != contract():
                raise RuntimeError('CV接口契约不一致')
    return {'ok': True, 'tool_count': len(TOOLS), 'contract': facts['schema'],
            'pi_called': False, 'codex_called': False, 'provider_called': False,
            'hardware_executed': False, 'remote_status_checked': False}
