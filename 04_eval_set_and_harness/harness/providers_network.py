"""Network model providers. UNTESTED: written but never run (no model key was available).

Only imported when the runner is started with --allow-network AND the key
environment variable is set. The key is read from the environment, sent only
in the request header, and never printed or logged. Calling a model is a paid,
external API call: do not use without the owner's approval.
"""
import json
import os
import urllib.request

MAX_TOKENS = 600


def _post(url, headers, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


class AnthropicProvider(object):
    def __init__(self):
        self.key = os.environ["ANTHROPIC_API_KEY"]
        self.model = os.environ.get("HARNESS_MODEL", "claude-sonnet-5-5")

    def next(self, system, messages, tools):
        msgs = [{"role": "user", "content": "(The call has connected.)"}]
        pending = []
        for m in messages:
            if m["role"] == "tool":
                pending.append({"type": "tool_result", "tool_use_id": m["id"], "content": m["result"] or "(empty reply)"})
                continue
            if pending:
                msgs.append({"role": "user", "content": pending})
                pending = []
            if m["role"] == "user":
                msgs.append({"role": "user", "content": m["text"]})
            else:
                blocks = []
                if m.get("text"):
                    blocks.append({"type": "text", "text": m["text"]})
                for tc in m.get("tool_calls", []):
                    blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["args"]})
                msgs.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "(silent)"}]})
        if pending:
            msgs.append({"role": "user", "content": pending})
        body = {"model": self.model, "max_tokens": MAX_TOKENS, "system": system, "messages": msgs,
                "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]}
        out = _post("https://api.anthropic.com/v1/messages",
                    {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"}, body)
        text, tcs = "", []
        for b in out.get("content", []):
            if b["type"] == "text":
                text += b["text"]
            elif b["type"] == "tool_use":
                tcs.append({"id": b["id"], "name": b["name"], "args": b["input"]})
        return {"text": text, "tool_calls": tcs}


class OpenAIProvider(object):
    def __init__(self):
        self.key = os.environ["OPENAI_API_KEY"]
        self.model = os.environ["HARNESS_MODEL"]  # no default: the exact model must be chosen on purpose

    def next(self, system, messages, tools):
        msgs = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                msgs.append({"role": "user", "content": m["text"]})
            elif m["role"] == "tool":
                msgs.append({"role": "tool", "tool_call_id": m["id"], "content": m["result"] or "(empty reply)"})
            else:
                d = {"role": "assistant", "content": m.get("text") or None}
                if m.get("tool_calls"):
                    d["tool_calls"] = [{"id": tc["id"], "type": "function",
                                        "function": {"name": tc["name"], "arguments": json.dumps(tc["args"])}}
                                       for tc in m["tool_calls"]]
                msgs.append(d)
        body = {"model": self.model, "messages": msgs,
                "tools": [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                            "parameters": t["parameters"]}} for t in tools]}
        out = _post("https://api.openai.com/v1/chat/completions",
                    {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}, body)
        msg = out["choices"][0]["message"]
        tcs = [{"id": c["id"], "name": c["function"]["name"], "args": json.loads(c["function"]["arguments"] or "{}")}
               for c in (msg.get("tool_calls") or [])]
        return {"text": msg.get("content") or "", "tool_calls": tcs}


def make(name):
    return AnthropicProvider() if name == "anthropic" else OpenAIProvider()
