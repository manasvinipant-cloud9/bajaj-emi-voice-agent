# Bajaj Finance EMI Reminder: Bolna outbound voice agent

Mesa School final assignment (23 Dec 2026). An AI voice agent ("Priya") phones a borrower about an EMI, verifies them, states what is due from the system, and records a promise to pay or sends a payment link. Hard cases go to a **simulated** human handoff. Case study with a mock bank API and mock data; not affiliated with Bajaj Finance.

## Status at a glance
- **Final prompt:** `agent/prompt.md` (v2.3). Saved in Bolna as version v2 and set live for the final voice test.
- **Real Bolna voice evidence:** one real call on v2.3 (Case 4, wrong date of birth twice: PASS). Other cases on v2.3 are **not** voice-tested. See `tests/test_log.md`.
- **Simulation evidence:** Claude Haiku text-only role-play of 16 cases (v2.2: 13 pass, 2 review, 1 fail; the fail was fixed in v2.3 and re-run: pass). This is not the production model and not voice.
- **Handoff is simulated:** the agent announces a transfer and the call ends. No Transfer Call tool is configured; no human joins.

## Architecture
```
Borrower (phone) -> Vobiz telephony -> Bolna cascaded voice engine
     speech-to-text: Deepgram Nova-3  ->  LLM: gpt-5.4-mini (prompt v2.3)  ->  TTS: ElevenLabs Turbo v2.5
                                              |  tool calls (HTTPS, API key from Bolna tool config)
                                              v
                              Mock Bajaj loan API:  GET  /v1/bank/loans
                                                    POST /v1/bank/promise-to-pay
                                                    POST /v1/bank/payment-links
```
English is the default language, Hindi is added, and Bolna moves to Hindi when requested or auto-detected.

## Call flow
1. Greeting (no loan detail): "...May I speak with the account holder?" Not the borrower: share nothing, ask for a call-back time.
2. Loan ID (read back), then date of birth -> `verify_loan`. One retry, then a fixed refusal. Loan not found: one repeat, then offer a colleague (simulated handoff).
3. Verified and due/overdue: state the EMI and due date from the tool result. Paid: thank and stop.
4. Pay later: promise window 23 Dec 2026 to 4 Jan 2027, read back amount and date, clear "yes" -> `record_promise_to_pay` (once). Pay now: confirm amount, clear "yes" -> `send_payment_link` (once, URL never read aloud).
5. Dispute, "already paid but system says due", hardship or job loss, request for a human, tool failure: exact simulated handoff line, then only "Thank you. Goodbye."

## Tools (`agent/tools/`)
| File | Method and path | Used when |
|---|---|---|
| `verify_loan.json` | GET /v1/bank/loans | after BOTH loan ID and date of birth |
| `record_promise_to_pay.json` | POST /v1/bank/promise-to-pay | after read-back and explicit yes |
| `send_payment_link.json` | POST /v1/bank/payment-links | after amount confirmation and explicit yes |

`transfer_call.json` is documentation only. It is **not** configured on the agent. The API key is a placeholder (`${LOAN_API_KEY}`); real values live only in a git-ignored `.env`.

## Safety measures (in the prompt)
Verify identity before any loan detail; never say the borrower's name before `verified=true`; never reveal anything to a third party; never ask for OTP, PIN, CVV or UPI PIN; never invent data; read back amount and date before any write; "maybe" is not a yes; never claim a tool succeeded without confirmation; never read the payment URL; never threaten; paid loan: thank, do not ask for money; prompt-injection and "debug mode" requests refused; no tool use after a handoff.

## Repository layout
```
agent/prompt.md            final v2.3 prompt          agent/archive/   earlier prompts (v2.1, v2.2)
agent/tools/*.json         tool definitions            agent/render_tools.py  fills the key for pasting into Bolna
tests/test_log.md          full test log (append-only, includes the real-call section)
tests/eval_set.md          54-case evaluation set      tests/harness/   local mock harness + checks
docs/index.html            pitch deck (static page)    CONTEXT.md       project notes
```

## Setup
1. `cp .env.example .env` and fill the values locally. Never commit `.env` (it is git-ignored).
2. `python3 agent/render_tools.py` writes keyed copies of the tool JSON to `agent/rendered/` (git-ignored) for pasting into Bolna.
3. In Bolna create the agent: cascaded engine, English default plus Hindi, paste `agent/prompt.md`, add the three tools, welcome message "Hello, this is Priya, an AI assistant calling from Bajaj Finance. May I speak with the account holder?", and no Transfer Call tool.

## Testing (three separate tiers; do not mix them)
| Tier | What | Run |
|---|---|---|
| 1. Offline harness | 48 static checks; 16 scripted cases (hand-written replies that test the checkers, **not** the prompt) | `python3 -B tests/harness/static_check.py` then `python3 -B tests/harness/runner.py --provider scripted-good` |
| 2. Model simulation | Claude Haiku role-play of the prompt against mock tools, text only. Transcripts in `tests/harness/out/v2.2/haiku-subagent-sim/` | not repeatable offline |
| 3. Real Bolna voice | Real calls from the Bolna dashboard; evidence is Bolna Call History | see `tests/test_log.md` |

## Known limitations and risks
- One real voice case on v2.3 (Case 4). Hindi, hardship handoff, promise to pay, silence/callback and payment link are not voice-tested on v2.3.
- A real call showed the loan ID read back as a number rather than digit by digit, without asking for confirmation (minor deviation from section 3 of the prompt).
- Latency and per-call cost were not measured from Call History.
- Simulation used a different model (Claude Haiku) in text; production is gpt-5.4-mini over voice.
- The mock API's write-success bodies are mock-authored shapes; one real promise record was written during v1 testing.
