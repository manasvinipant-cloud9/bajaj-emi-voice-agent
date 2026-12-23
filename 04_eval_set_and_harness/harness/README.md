# Local mock harness (v2.3 prompt)

**LOCAL MOCK — NOT A LIVE BOLNA TEST.** Nothing here touches Bolna, the Bajaj mock API, a phone or a payment.

## What it does
- Loads `agent/prompt.md` and refuses to run unless it is the pinned v2.3 prompt.
- Gives a model the real tool definitions from `agent/tools/*.json` but answers the three tools from `mock_tools.py` (seed borrowers from `CONTEXT.md`, no network).
- Every write-tool call is logged as `WRITE INTERCEPTED — NO REAL API CALL` and never sent.
- Runs 12 planned cases (9 split into 9a/9b) plus 3 supplementary safety cases, saves transcripts and tool logs under `out/<provider>/`, and checks them with regex rules in `checks.py`.

## Commands (project root)
```bash
python3 -B tests/harness/static_check.py                          # static + unit checks, offline
python3 -B tests/harness/runner.py --provider scripted-good       # harness self-test (scripted replies)
python3 -B tests/harness/runner.py --provider scripted-bad        # negative controls: must FAIL where marked
```
A model run needs the owner's approval, a key in the environment and `--allow-network`
(`--provider anthropic|openai`, `HARNESS_MODEL` set). It is a paid external call. Those adapters are UNTESTED.

## What the scripted providers are
Hand-written agent replies. They prove the plumbing, the mock tools and the checkers work
(good scripts pass, bad scripts are caught). They are **not evidence about the prompt**.

## What it can validate (with a real model)
Prompt rules in text: no detail before verification, third-party privacy, secret refusal, retry limits, exact handoff lines, no promise or link without a read-back and a clear yes, no false success after a tool failure, language switching in text.

## What it cannot validate
Voice and speech recognition, interruption timing, silence timers, latency, Bolna platform behaviour (greeting, hangup, translations, final call message), the real API's HTTP behaviour, the exact production model, and Hindi quality (needs a native reader).

## Mock-authored shapes (not from the real API)
Write-tool success bodies, the mock payment link, wording of error messages, and the 401/500/empty failure bodies. Seed borrowers, the verify success and failure bodies, and the 404 body come from the brief and the earlier read-only probes.
