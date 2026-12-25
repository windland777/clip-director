"""One model decision per edit. No shell or filesystem tools are exposed to the model."""

import json


class ToolRegistry:
    def __init__(self):
        self.tools = {}

    def register(self, name, description, model, callback):
        if name in self.tools:
            raise ValueError(f"工具已存在 {name}")
        self.tools[name] = (description, model, callback)

    async def execute(self, name, raw):
        if name not in self.tools:
            return json.dumps({"ok": False, "summary": "该操作未授权"}, ensure_ascii=False), None
        _, model, callback = self.tools[name]
        try:
            params = model.model_validate_json(raw)
            return await callback(params), params
        except ValueError as exc:
            return json.dumps({"ok": False, "summary": str(exc)}, ensure_ascii=False), None


class AgentRunner:
    """Submit a typed tool call, then allow at most one constrained correction."""

    def __init__(self, client, model, proposals, events):
        self.client = client
        self.model = model
        self.proposals = proposals
        self.events = events

    async def run(self, system, instruction, context):
        (name,) = self.proposals.tools
        description, params, _ = self.proposals.tools[name]
        schema = params.model_json_schema()
        choices = [s["id"] for s in context["candidates"]]
        for field in schema["properties"].values():
            field["enum"] = choices
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": instruction + "\n" + json.dumps(context, ensure_ascii=False)},
        ]
        request = dict(model=self.model, messages=messages, temperature=0)
        spec = dict(name=name, description=description, parameters=schema)
        response = await self.client.chat.completions.create(
            **request, tools=[{"type": "function", "function": spec}], tool_choice="required"
        )
        calls = response.choices[0].message.tool_calls or []
        if len(calls) == 1 and calls[0].type == "function" and calls[0].function.name == name:
            raw = calls[0].function.arguments
            result = await self.submit(name, raw, choices, "AgentRunner")
        else:
            result = {"ok": False, "summary": f"需要且仅允许一次 {name} 调用"}
            self.events.append(dict(caller="AgentRunner", tool=name, args=None, result=result))
        if result["ok"]:
            return
        messages.append({"role": "user", "content": "上次提案未通过。请按要求只返回 JSON 参数。\n"
                         + result["summary"][:1000]})
        response = await self.client.chat.completions.create(
            **request, response_format={"type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema}}
        )
        await self.submit(name, response.choices[0].message.content or "", choices, "schema_retry")

    async def submit(self, name, raw, choices, caller):
        try:
            values = json.loads(raw)
        except (TypeError, ValueError):
            values = None
        if not isinstance(values, dict) or any(v not in choices for v in values.values()):
            result = {"ok": False, "summary": "参数必须是由本轮候选 ID 组成的对象"}
        else:
            output, _ = await self.proposals.execute(name, raw)
            result = json.loads(output)
        self.events.append(dict(caller=caller, tool=name, args=raw, result=result))
        return result
