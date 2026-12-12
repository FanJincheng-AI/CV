"""One public cv_async request per process, useful for an external Agent or SSH smoke test."""
import asyncio
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from .loop_store import load


async def invoke(values, payload):
    from platforms.cv_async import CvAsyncPlatform, CvAsyncSettings
    settings = CvAsyncSettings(**values)
    cards = asyncio.Queue()
    agent = SimpleNamespace(session_id="cv-agent-cli", notify_platform_result_ready=cards.put_nowait)
    platform = CvAsyncPlatform(settings=settings)
    await platform.execute(agent=agent, tool_call_id="cv-agent-cli", payload=payload)
    card = await asyncio.wait_for(cards.get(), settings.max_execution_seconds + 5)
    return card


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m platforms.cv_async.parts.local_analysis.engine.loop_cli settings.json request.json")
    values, payload = load(Path(sys.argv[1])), load(Path(sys.argv[2]))
    with asyncio.Runner() as runner:
        card = runner.run(invoke(values, payload))
    print(json.dumps(card, ensure_ascii=False, allow_nan=False))
    return 0 if card["success"] else 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    raise SystemExit(main())
