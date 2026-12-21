import os
import sys
from pathlib import Path

import anyio
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from shadowdesk.config import load_config
from shadowdesk.mcp_server import DeskService, build_server
from shadowdesk.runtime import build_feed

ORDER_WORDS = ("submit", "cancel", "replace", "execute", "place", "send_order", "withdraw")


def server(desk, tmp_path):
    cfg = load_config(desk, "crypto-momentum")
    feed = build_feed(cfg, offline=True)
    return build_server(DeskService(cfg, tmp_path / "run", feed, offline=True))


def test_tools_include_propose_but_never_an_execution_tool(desk, tmp_path):
    async def go():
        async with Client(server(desk, tmp_path)) as c:
            tools = {t.name for t in (await c.list_tools()).tools}
            prompts = {p.name for p in (await c.list_prompts()).prompts}
            return tools, prompts

    tools, prompts = anyio.run(go)
    assert {"desk_info", "propose_orders", "search_knowledge", "write_note", "run_tour"} <= tools
    assert not [t for t in tools if any(w in t for w in ORDER_WORDS)]
    assert {"first_run", "morning_brief"} <= prompts


def test_propose_orders_goes_through_the_gate(desk, tmp_path):
    async def go():
        async with Client(server(desk, tmp_path)) as c:
            ok = await c.call_tool(
                "propose_orders",
                {
                    "orders": [{"symbol": "BTC/USDT", "side": "buy", "quantity": 0.001}],
                    "rationale": "test",
                    "agent_id": "claude",
                },
            )
            bad = await c.call_tool(
                "propose_orders",
                {
                    "orders": [{"symbol": "DOGE/USDT", "side": "buy", "quantity": 1}],
                    "rationale": "test",
                },
            )
            return ok.structured_content, bad.structured_content

    ok, bad = anyio.run(go)
    assert ok["hypothetical"] and not ok["sent_to_venue"]
    assert bad["outcomes"][0]["reason"] == "SYMBOL_NOT_ALLOWED"


def test_write_note_is_a_draft_by_the_agent(desk, tmp_path):
    async def go():
        async with Client(server(desk, tmp_path)) as c:
            r = await c.call_tool(
                "write_note",
                {
                    "kind": "research-note",
                    "title": "Idea",
                    "body": "momentum decays",
                    "agent_name": "claude",
                },
            )
            s = await c.call_tool("search_knowledge", {"query": "momentum"})
            return r.structured_content, s.structured_content

    note, found = anyio.run(go)
    item = next((desk.parent / "knowledge").rglob("research-note-*.md")).read_text()
    assert "status: draft" in item and "agent:claude" in item
    assert note and found


def test_run_tour_tool(desk, tmp_path):
    async def go():
        async with Client(server(desk, tmp_path)) as c:
            return (await c.call_tool("run_tour", {})).structured_content

    res = anyio.run(go)
    assert res["ok"] and res["synthetic"] and len(res["reports"]) == 4


def test_stdio_server_starts_with_no_config(tmp_path):
    """Smoke test: the one-line install command shape, over real stdio."""
    env = {**os.environ, "SHADOWDESK_HOME": str(tmp_path / "home")}
    env.pop("SHADOWDESK_CONFIG", None)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "shadowdesk.cli", "mcp"],
        env=env,
        cwd=str(tmp_path),
    )

    async def go():
        async with Client(params) as c:
            return {t.name for t in (await c.list_tools()).tools}

    tools = anyio.run(go)
    assert "propose_orders" in tools
    assert (Path(tmp_path) / "home" / "desk" / "config.yaml").is_file()
