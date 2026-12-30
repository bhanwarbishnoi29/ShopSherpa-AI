import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))
from mcp_adapter import Adapter  # noqa: E402
from mitra_agent import Mitra  # noqa: E402


def test_mcp_lists_and_calls_only_allowed_tools(client, mitra):
    agent_header, _, _ = mitra(scopes=["catalogue.read"])
    agent = Mitra("http://testserver", "", "")
    agent.http, agent.token = client, agent_header["Authorization"].split()[1]
    adapter = Adapter(agent)

    def rpc(method, params=None):
        return adapter.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})

    assert rpc("initialize", {"protocolVersion": "2025-06-18"})["result"]["protocolVersion"] == "2025-06-18"
    assert {t["name"] for t in rpc("tools/list")["result"]["tools"]} == {"search_offers", "get_offer"}
    good = rpc("tools/call", {"name": "search_offers", "arguments": {"filters": {"category": "mixer_grinder"}}})["result"]
    assert not good["isError"] and "merchant_content" in good["content"][0]["text"]
    assert rpc("tools/call", {"name": "search_offers", "arguments": {"filters": {"category": "television"}}})["result"]["isError"]
    assert "error" in rpc("tools/call", {"name": "create_quote", "arguments": {}})
    assert adapter.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
