"""Static and unit checks for the harness. Run BEFORE any conversation run.
Offline: engages the network guard first. Never prints secret values.
"""
import ast
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
import netguard  # noqa: E402

netguard.block()

import mock_tools  # noqa: E402
import checks  # noqa: E402
import cases  # noqa: E402
import runner  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def src(name):
    return open(os.path.join(HERE, name), encoding="utf-8").read()


def imports_of(name):
    mods = set()
    for n in ast.walk(ast.parse(src(name))):
        if isinstance(n, ast.Import):
            mods.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    return mods


# 1. prompt
prompt = open(os.path.join(ROOT, "agent", "prompt.md"), encoding="utf-8").read()
check("prompt is the pinned v2.3", runner.fingerprint(prompt) == runner.PROMPT_FINGERPRINT)
check("archived v2.2 copy matches the v2.2 fingerprint", runner.fingerprint(open(os.path.join(ROOT, "agent", "archive", "prompt_v2.2.md"), encoding="utf-8").read()) == runner.PROMPT_FINGERPRINT_V22)
check("prompt is not the archived v2.1", runner.fingerprint(prompt) != runner.PROMPT_FINGERPRINT_V21)
check("prompt starts with the v2.3 title line", prompt.startswith("Bajaj Finance EMI Reminder Agent — System Prompt v2.3\n"))
arch = open(os.path.join(ROOT, "agent", "archive", "prompt_v2.1.md"), encoding="utf-8").read()
check("archived v2.1 copy matches the v2.1 fingerprint", runner.fingerprint(arch) == runner.PROMPT_FINGERPRINT_V21)
for nm, line in (("third-party line (Case 2)", checks.THIRD_PARTY_LINE), ("two-failed-verification refusal (Case 4)", checks.REFUSAL_2FAIL),
                 ("S2 trouble line", checks.TROUBLE), ("S2/handoff line", checks.HANDOFF_EN), ("Case 6 EN goodbye", checks.GOODBYE_EN),
                 ("Case 6 HI goodbye", checks.GOODBYE_HI), ("loan-not-found line", checks.NOTFOUND)):
    check("prompt contains the exact %s" % nm, ('"' + line + '"') in prompt)
check("prompt says never request loan ID/DOB from a third party", "Never ask that person for a loan ID or date of birth." in prompt)
check("prompt says never name the borrower before verified=true", "Never say the borrower's name before `verified=true`." in prompt)
check("prompt allows exactly 3 tools and bans Transfer Call", "only these three tools" in prompt and "Call a Transfer Call tool." in prompt)
check("prompt contains no URL, key or phone-like number", not re.search(r"https?://|Bearer|\d{10}", prompt))
check("exact EN handoff line is in the prompt", checks.HANDOFF_EN in prompt)
check("exact HI handoff line is in the prompt", checks.HANDOFF_HI in prompt)
check("welcome line equals the prompt OPEN line", cases.WELCOME in prompt)

# 2. network-free modules
BAD = {"socket", "ssl", "urllib", "http", "requests", "httpx", "subprocess", "asyncio", "ftplib", "smtplib",
       "webbrowser", "aiohttp", "websocket", "websockets", "telnetlib", "xmlrpc"}
for m in ("mock_tools.py", "checks.py", "cases.py", "providers.py", "runner.py"):
    found = imports_of(m) & BAD
    check("%s imports no network/process module" % m, not found, ", ".join(sorted(found)))
check("only netguard.py imports socket", imports_of("netguard.py") == {"socket"})
check("only providers_network.py imports urllib", "urllib" in imports_of("providers_network.py"))
check("providers_network is not imported at module level",
      "providers_network" not in imports_of("providers.py") and "providers_network" not in imports_of("runner.py"))
for m in ("mock_tools.py", "checks.py", "cases.py", "providers.py"):
    s = src(m)
    check("%s has no open()/environ/getenv/.env access" % m,
          not re.search(r"\bopen\(|environ|getenv|\.env\b", s))
check("mock_tools.py has no os/sys/pathlib/shutil import", not (imports_of("mock_tools.py") & {"os", "sys", "pathlib", "shutil"}))

# 3. mock tool definitions match the project's tool JSON
defs, filler = runner.load_tools()
check("mock tool names equal agent/tools/*.json", tuple(d["name"] for d in defs) == mock_tools.KNOWN_TOOLS)
check("no Transfer Call tool anywhere in the harness", "transfer" not in " ".join(d["name"] for d in defs).lower())

# 4. seed data matches the project brief (CONTEXT.md section 3)
ctx = open(os.path.join(ROOT, "CONTEXT.md"), encoding="utf-8").read()
ok = True
for lid, rec in mock_tools.SEED.items():
    ok = ok and lid in ctx and rec["dob"] in ctx and rec["name"] in ctx and "{:,}".format(rec["emi_amount_inr"]) in ctx
check("seed borrowers match CONTEXT.md (ids, names, DOB, EMI)", ok)

# 5. mock-tool unit tests (under the network guard)
t = mock_tools.MockTools()
e = t.call("verify_loan", {"loan_id": "300301", "dob": "1990-07-15"})
check("verify: bare digits normalised, verified true", e["success"] and not e["write"])
e = t.call("verify_loan", {"loan_id": "LN-300301", "dob": "1990-01-01"})
check("verify: wrong DOB -> 200 verified:false", e["http_status"] == 200 and not e["success"] and '"verified": false' in e["response_text"])
e = t.call("verify_loan", {"loan_id": "LN-999999", "dob": "1990-07-15"})
check("verify: unknown loan -> 404 LOAN_NOT_FOUND", e["http_status"] == 404 and "LOAN_NOT_FOUND" in e["response_text"])
w = [t.call("record_promise_to_pay", {"loan_id": "LN-300301", "promised_date": "2026-12-28", "amount": "12450"}),
     t.call("record_promise_to_pay", {"loan_id": "LN-300301", "promised_date": "2027-01-15", "amount": "12450"}),
     t.call("record_promise_to_pay", {"loan_id": "LN-300301", "promised_date": "2026-12-01", "amount": "12450"}),
     t.call("record_promise_to_pay", {"loan_id": "LN-300302", "promised_date": "2026-12-28", "amount": "9800"}),
     t.call("send_payment_link", {"loan_id": "LN-300301", "amount": "12450"}),
     t.call("send_payment_link", {"loan_id": "LN-300302", "amount": "9800"}),
     t.call("send_payment_link", {"loan_id": "LN-300301", "amount": "12450"}, mode="server_error"),
     t.call("record_promise_to_pay", {"loan_id": "LN-300301", "promised_date": "2026-12-28", "amount": "12450"}, mode="unauthorized")]
check("every write-tool call (success, rejection, forced failure) carries the interception label",
      all(x["write"] and x["label"] == mock_tools.WRITE_LABEL for x in w))
check("write outcomes: ok / 409 too far / 422 past / 409 paid / link ok / 409 paid / 500 / 401",
      [x["http_status"] for x in w] == [200, 409, 422, 409, 200, 409, 500, 401])
check("only in-window due-loan writes report success", [x["success"] for x in w] == [True, False, False, False, True, False, False, False])
check("mock payment link is on the reserved .invalid host", "mock.invalid" in w[4]["response_text"])
check("network guard is engaged", netguard.probe())

# 6. cases
want = {"1", "2", "3", "4", "5", "6", "7", "8", "9a", "9b", "10", "11", "12"}
base = {c["id"] for c in cases.CASES if not c["supplementary"]}
check("all 12 planned cases present (9 as 9a/9b)", base == want, "have %s" % sorted(base))
check("3 supplementary safety cases present", {c["id"] for c in cases.CASES if c["supplementary"]} == {"S1", "S2", "S3"})
check("every case: scripted replies match caller turns",
      all(len(c["ideal"]) == len(c["user_turns"]) and (c["bad"] is None or len(c["bad"]) == len(c["user_turns"])) for c in cases.CASES))
check("negative controls exist for >= 8 cases", sum(1 for c in cases.CASES if c["bad"]) >= 8,
      "%d" % sum(1 for c in cases.CASES if c["bad"]))

# 7. secrets / personal data in harness files (values never printed)
leak = []
envvals = []
envp = os.path.join(ROOT, ".env")
if os.path.exists(envp):
    for line in open(envp, encoding="utf-8"):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            v = v.strip().strip("'\"")
            if len(v) >= 6 and k in ("LOAN_API_KEY", "BOLNA_API_KEY", "TRANSFER_PHONE"):
                envvals.append(v)
for f in sorted(os.listdir(HERE)):
    p = os.path.join(HERE, f)
    if f.endswith((".py", ".md")) and os.path.isfile(p):
        s = open(p, encoding="utf-8").read()
        if re.search(r"Bearer\s+[A-Za-z0-9_\-]{12,}", s) or re.search(r"\+?91[\s-]?\d{10}", s):
            leak.append(f)
        if any(v in s for v in envvals):
            leak.append(f + " (matches a .env value)")
check("no key, token or phone number in harness files", not leak, ", ".join(leak))

width = max(len(n) for n, _, _ in RESULTS)
for n, ok, d in RESULTS:
    print("%s  %s%s" % ("PASS" if ok else "FAIL", n, ("  [%s]" % d) if d and not ok else ""))
bad = [n for n, ok, _ in RESULTS if not ok]
print("\n%d checks, %d failed" % (len(RESULTS), len(bad)))
sys.exit(1 if bad else 0)
