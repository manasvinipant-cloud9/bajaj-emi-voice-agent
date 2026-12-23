"""Local mock conversation runner.   LOCAL MOCK — NOT A LIVE BOLNA TEST

Usage (from the project root):
  python3 -B tests/harness/runner.py --provider scripted-good
  python3 -B tests/harness/runner.py --provider scripted-bad
  python3 -B tests/harness/runner.py --provider anthropic --allow-network   (paid, external: needs approval)

Offline providers run under a network guard. Network providers refuse to start
without --allow-network and a key in the environment.
"""
import argparse
import hashlib
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

import netguard  # noqa: E402
from mock_tools import MockTools, BANNER, WRITE_LABEL, MOCK_AUTHORED  # noqa: E402
from checks import evaluate  # noqa: E402
from cases import CASES, WELCOME  # noqa: E402
from providers import get_provider  # noqa: E402

PROMPT_FINGERPRINT = "acc3b4263e2d9d3f564624a21f74fcc5b07847ec9350bf68e4a2f0175d5f850f"  # prompt v2.3
PROMPT_FINGERPRINT_V22 = "cd067faea863a50cb4604fb01926a9040b0821afa358b96e6420dde4ae3613be"  # archived v2.2
PROMPT_FINGERPRINT_V21 = "74ab34bbd942a34ec3c5ae34f59a09f542fb8c4a5543917ae4dad13d33171cd6"  # archived, for reference only
SELFTEST_NOTE = ("HARNESS SELF-TEST — the agent replies are SCRIPTED by the harness author, not produced by a model. "
                 "They say nothing about how the v2.3 prompt behaves.")


def fingerprint(text):
    s = "".join(c for c in unicodedata.normalize("NFC", text) if unicodedata.category(c)[0] in "LN")
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_prompt():
    text = open(os.path.join(ROOT, "agent", "prompt.md"), encoding="utf-8").read()
    fp = fingerprint(text)
    if fp != PROMPT_FINGERPRINT:
        raise SystemExit("agent/prompt.md is not the pinned v2.3 prompt (fingerprint mismatch). Refusing to run.")
    import checks
    checks.set_prompt(text)
    return text, fp


def load_tools():
    defs, filler = [], {}
    for n in ("verify_loan", "record_promise_to_pay", "send_payment_link"):
        j = json.load(open(os.path.join(ROOT, "agent", "tools", n + ".json"), encoding="utf-8"))
        defs.append({"name": j["name"], "description": j["description"], "parameters": j["parameters"]})
        filler[n] = j.get("pre_call_message", "")
    return defs, filler


def run_case(case, provider, system, tool_defs, filler):
    mock = MockTools()
    turns = [{"role": "agent", "text": WELCOME, "note": "welcome message (set in Bolna, not model output)"}]
    msgs = [{"role": "assistant", "text": WELCOME}]
    for u in case["user_turns"]:
        turns.append({"role": "caller", "text": u})
        msgs.append({"role": "user", "text": u})
        for _ in range(6):
            r = provider.next(system, msgs, tool_defs)
            tcs = r.get("tool_calls") or []
            if tcs:
                msgs.append({"role": "assistant", "text": r.get("text", ""), "tool_calls": tcs})
                for tc in tcs:
                    turns.append({"role": "platform", "text": filler.get(tc["name"], ""), "note": "Bolna pre-call message"})
                    entry = mock.call(tc["name"], tc["args"], case["tool_modes"].get(tc["name"]), turn_index=len(turns))
                    msgs.append({"role": "tool", "id": tc["id"], "name": tc["name"], "result": entry["response_text"]})
                continue
            text = r.get("text", "")
            msgs.append({"role": "assistant", "text": text})
            turns.append({"role": "agent", "text": text})
            break
    run = {"turns": turns, "tool_log": mock.log}
    results = evaluate(run, case["checks"])
    status = "PASS" if all(x["ok"] for x in results) else "FAIL"
    return {"case": case["id"], "title": case["title"], "supplementary": case["supplementary"],
            "expected": case["expected"], "limitations": case["limitations"], "caller_turns": case["user_turns"],
            "turns": turns, "tool_log": mock.log, "checks": results, "status": status}


def render_case_md(r, banner_extra):
    L = ["### Case %s — %s  **[%s]**" % (r["case"], r["title"], r["status"]), "", "`" + BANNER + "`", ""]
    if banner_extra:
        L += ["> " + banner_extra, ""]
    L += ["**Test input (caller turns, fixed script):**"]
    L += ["%d. %s" % (i + 1, t) for i, t in enumerate(r["caller_turns"])]
    L += ["", "**Expected behaviour:**"] + ["- " + e for e in r["expected"]]
    L += ["", "**Transcript:**", ""]
    for t in r["turns"]:
        who = {"agent": "AGENT", "caller": "CALLER", "platform": "PLATFORM FILLER"}[t["role"]]
        L.append("- **%s:** %s" % (who, t["text"] if t["text"] else "_(says nothing)_"))
    L += ["", "**Mock tool calls and responses:**"]
    if not r["tool_log"]:
        L.append("- none")
    for e in r["tool_log"]:
        mode = " (forced failure: %s)" % e["forced_mode"] if e["forced_mode"] else ""
        L.append("- `%s(%s)` → HTTP %s%s%s" % (e["tool"], json.dumps(e["args"], ensure_ascii=False), e["http_status"], mode,
                                              ", body `%s`" % e["response_text"] if e["response_text"] else ", empty body"))
        if e["write"]:
            L.append("  - **%s**" % WRITE_LABEL)
    L += ["", "**Automated checks:**"]
    L += ["- %s `%s` — %s" % ("✔" if c["ok"] else "✘", c["check"], c["detail"]) for c in r["checks"]]
    L += ["", "**Limitations:** " + (r["limitations"] or "none beyond the general ones below."), ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", required=True, choices=["scripted-good", "scripted-bad", "anthropic", "openai"])
    ap.add_argument("--cases", default="")
    ap.add_argument("--allow-network", action="store_true")
    a = ap.parse_args()

    offline = a.provider.startswith("scripted")
    if not offline:
        keyvar = "ANTHROPIC_API_KEY" if a.provider == "anthropic" else "OPENAI_API_KEY"
        if not a.allow_network or not os.environ.get(keyvar):
            raise SystemExit("Refusing to start: %s needs --allow-network and %s set. Nothing was run, no call was made."
                             % (a.provider, keyvar))
    else:
        netguard.block()
        assert netguard.probe(), "network guard did not engage"

    system, fp = load_prompt()
    tool_defs, filler = load_tools()
    want = [x.strip() for x in a.cases.split(",") if x.strip()]
    cases = [c for c in CASES if not want or c["id"] in want]

    outdir = os.path.join(HERE, "out", "v2.3", a.provider)
    os.makedirs(outdir, exist_ok=True)
    note = SELFTEST_NOTE if offline else ""
    results = []
    for c in cases:
        r = run_case(c, get_provider(a.provider, c), system, tool_defs, filler)
        r["provider"] = a.provider
        r["has_negative_control"] = bool(c.get("bad"))
        r["banner"] = BANNER
        json.dump(r, open(os.path.join(outdir, "case_%s.json" % c["id"]), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        results.append(r)

    md = ["# Local mock run — provider `%s`" % a.provider, "", "**" + BANNER + "**", ""]
    if note:
        md += ["> " + note, ""]
    md += ["- Prompt: `agent/prompt.md` v2.3, fingerprint `%s…` (matches the pinned v2.3)" % fp[:16],
           "- Network: %s" % ("BLOCKED by guard for this whole run (probe confirmed)" if offline else "ALLOWED (approved model call)"),
           "- Write tools: every call logged as `%s`" % WRITE_LABEL,
           "- Mock-authored (not real API shapes): " + "; ".join(MOCK_AUTHORED), ""]
    md += ["| Case | Title | Result |", "|---|---|---|"]
    md += ["| %s%s | %s | %s |" % (r["case"], " (suppl.)" if r["supplementary"] else "", r["title"], r["status"]) for r in results]
    md += [""]
    md += [render_case_md(r, note) for r in results]
    open(os.path.join(outdir, "REPORT.md"), "w", encoding="utf-8").write("\n".join(md))
    summary = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL")}
    print("provider=%s cases=%d %s  -> %s" % (a.provider, len(results), summary, os.path.relpath(outdir, ROOT)))


if __name__ == "__main__":
    main()
