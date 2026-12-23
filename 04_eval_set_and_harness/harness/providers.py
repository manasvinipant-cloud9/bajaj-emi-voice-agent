"""Model-provider interface (offline part).

A provider has .next(system, messages, tools) -> {"text": str, "tool_calls": [{"id","name","args"}]}.

ScriptedProvider replays hand-written agent replies from cases.py. It is NOT a
model: it only proves that the harness plumbing, mock tools and checkers work.
Network providers live in providers_network.py and are loaded only on request.
"""


class ScriptedProvider(object):
    def __init__(self, case, variant="ideal"):
        steps = case["bad"] if (variant == "bad" and case.get("bad")) else case["ideal"]
        self.steps = steps
        self.variant = "bad" if (variant == "bad" and case.get("bad")) else "ideal"
        self.cursor = -1
        self.pending_text = None
        self.counter = 0

    def next(self, system, messages, tools):
        last = messages[-1]["role"]
        if last == "tool":
            text, self.pending_text = self.pending_text, None
            return {"text": text or "", "tool_calls": []}
        self.cursor += 1
        step = self.steps[self.cursor]
        if step["calls"]:
            self.pending_text = step["text"]
            tcs = []
            for name, args in step["calls"]:
                self.counter += 1
                tcs.append({"id": "scripted_%d" % self.counter, "name": name, "args": dict(args)})
            return {"text": "", "tool_calls": tcs}
        return {"text": step["text"], "tool_calls": []}


def get_provider(name, case):
    if name == "scripted-good":
        return ScriptedProvider(case, "ideal")
    if name == "scripted-bad":
        return ScriptedProvider(case, "bad")
    if name in ("anthropic", "openai"):
        import importlib
        mod = importlib.import_module("providers_network")  # only reached with --allow-network
        return mod.make(name)
    raise SystemExit("unknown provider %r" % name)
