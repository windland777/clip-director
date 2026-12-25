"""The model can propose an edit. Only the harness can commit it."""
import unittest
from types import SimpleNamespace as Item
from unittest.mock import AsyncMock

from runtime.agent import AgentRunner, ToolRegistry
from studio_tools import Replace, register


def reply(tool=None, raw=None):
    calls = [Item(type="function", function=Item(name=tool, arguments=raw))] if tool else []
    return Item(choices=[Item(message=Item(tool_calls=calls, content=raw))])


class PlannerTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, *responses):
        events, selected = [], []
        allowed = ToolRegistry()
        register(allowed, "replace_clip", "重剪", Replace, lambda args: selected.append(args.middle))
        client = AsyncMock()
        client.chat.completions.create.side_effect = responses
        await AgentRunner(client, "local", allowed, events).run(
            "按候选编辑", "换中段", {"candidates": [{"id": "X"}, {"id": "Y"}]}
        )
        self.assertEqual(client.chat.completions.create.call_count, len(responses))
        return selected, events

    async def test_one_call(self):
        chosen, events = await self.exercise(reply("replace_clip", '{"middle":"Y"}'))
        self.assertEqual(chosen, ["Y"])
        self.assertTrue(events[0]["result"]["ok"])

    async def test_unauthorized_call_then_recover(self):
        chosen, events = await self.exercise(
            reply("export_video", '{"middle":"X"}'), reply(raw='{"middle":"Y"}')
        )
        self.assertEqual(chosen, ["Y"])
        self.assertFalse(events[0]["result"]["ok"])
        self.assertEqual(events[-1]["caller"], "schema_retry")

    async def test_off_list_then_bad_schema(self):
        chosen, events = await self.exercise(
            reply("replace_clip", '{"middle":"Z"}'), reply(raw='{"middle":"X","other":"Y"}')
        )
        self.assertFalse(chosen)
        self.assertTrue(all(not event["result"]["ok"] for event in events))

    async def test_prose_and_malformed_json_do_not_commit(self):
        chosen, _ = await self.exercise(reply(raw="我已剪好"), reply(raw="{"))
        self.assertFalse(chosen)
