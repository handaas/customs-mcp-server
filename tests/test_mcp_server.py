"""海关贸易分析 MCP 服务分页校验离线测试。"""

import asyncio
import importlib.util
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from mcp.server.fastmcp.exceptions import ToolError


SERVER_PATH = Path(__file__).parents[1] / "server" / "mcp_server.py"
SPEC = importlib.util.spec_from_file_location("customs_mcp_server", SERVER_PATH)
assert SPEC and SPEC.loader
server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server)


class PaginationTests(TestCase):
    TOOLS: tuple[tuple[str, dict[str, Any], str, int], ...] = (
        ("customs_bigdata_export_order_regions", {"matchKeyword": "测试企业"}, "66aa4eac4bb1f40b86c46ea0", 50),
        ("customs_bigdata_fuzzy_search", {"matchKeyword": "测试企业"}, "675cea1f0e009a9ea37edaa1", 50),
        ("customs_bigdata_overseas_buyer_search", {"productName": "逆变器"}, "66d5b7e0537c3f61d646c4be", 50),
    )

    def test_pagination_bounds_and_validation(self) -> None:
        tools = {tool.name: tool for tool in asyncio.run(server.mcp.list_tools())}
        for name, base_args, product_id, max_size in self.TOOLS:
            with self.subTest(tool=name, check="schema"):
                props = tools[name].inputSchema["properties"]
                self.assertEqual(props["pageIndex"]["minimum"], 1)
                self.assertEqual(props["pageSize"]["minimum"], 1)
                self.assertEqual(props["pageSize"]["maximum"], max_size)

            with self.subTest(tool=name, check="max_allowed"), patch.object(
                server, "call_api", return_value={"total": 0, "resultList": []}
            ) as call:
                result = getattr(server, name)(**{**base_args, "pageIndex": 1, "pageSize": max_size})
            self.assertEqual(result, {"total": 0, "resultList": []})
            self.assertEqual(call.call_args.args[0], product_id)

            for bad_args, param in (
                ({"pageIndex": 0}, "pageIndex"),
                ({"pageSize": 0}, "pageSize"),
                ({"pageSize": max_size + 1}, "pageSize"),
            ):
                with self.subTest(tool=name, bad=bad_args), patch.object(server, "call_api") as call:
                    err = getattr(server, name)(**{**base_args, **bad_args})
                self.assertEqual(err["parameter"], param)
                call.assert_not_called()

                with self.subTest(tool=name, mcp_bad=bad_args), patch.object(server, "call_api") as call:
                    with self.assertRaises(ToolError):
                        asyncio.run(server.mcp.call_tool(name, {**base_args, **bad_args}))
                    call.assert_not_called()
