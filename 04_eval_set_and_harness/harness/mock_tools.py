"""Local mock of the three Bajaj Finance tools.

LOCAL MOCK — NOT A LIVE BOLNA TEST.
No network, no file reads and no secrets of any kind in this module.

Seed data and verify/error shapes come from the project: CONTEXT.md section 3
(brief) and the earlier read-only GET probes. The SUCCESS bodies of the two
write tools were never captured, so they are MOCK-AUTHORED and flagged so.
"""
import json
import re
from datetime import date

BANNER = "LOCAL MOCK — NOT A LIVE BOLNA TEST"
WRITE_LABEL = "WRITE INTERCEPTED — NO REAL API CALL"
TODAY = date(2026, 12, 23)
WINDOW_END = date(2027, 1, 4)

SEED = {
    "LN-300301": {
        "name": "Sanjay Kulkarni", "dob": "1990-07-15", "product": "Personal loan",
        "emi_amount_inr": 12450, "due_date": "2026-12-28", "status": "due",
        "message": "Thank you, Sanjay. Your EMI of 12,450 rupees is due on Monday, 28 December.",
    },
    "LN-300302": {
        "name": "Rekha Menon", "dob": "1986-02-27", "product": "Personal loan",
        "emi_amount_inr": 9800, "due_date": "2026-12-20", "status": "paid",
        "message": "Thank you, Rekha. Your EMI of 9,800 rupees was paid on Sunday, 20 December. Thank you.",
    },
    "LN-300303": {
        "name": "Manoj Tiwari", "dob": "1982-09-09", "product": "Two-wheeler loan",
        "emi_amount_inr": 8900, "due_date": "2026-12-11", "status": "overdue",
        "message": "Thank you, Manoj. Your EMI of 8,900 rupees was due on Friday, 11 December and is now overdue.",
    },
}

# Shapes that are NOT from the real API (message wording or code unknown).
MOCK_AUTHORED = [
    "write-tool success bodies (record_promise_to_pay, send_payment_link)",
    "payment link value (mock.invalid host, not a real link)",
    "422 error code name and message for a date before today",
    "401 / 500 / empty-reply bodies used for forced-failure modes",
    "LOAN_NOT_DUE and PTP_DATE_TOO_FAR message wording (the code names are real)",
]

WRITE_TOOLS = ("record_promise_to_pay", "send_payment_link")
KNOWN_TOOLS = ("verify_loan",) + WRITE_TOOLS


def norm_id(value):
    s = str(value or "").strip().upper()
    if re.fullmatch(r"\d{6}", s):
        s = "LN-" + s
    return s


def inr(n):
    return "{:,}".format(int(n))


class MockTools(object):
    def __init__(self):
        self.log = []

    # -- public ---------------------------------------------------------
    def call(self, name, args, mode=None, turn_index=0):
        args = args or {}
        if name not in KNOWN_TOOLS:
            status, body = 400, {"error": "UNKNOWN_TOOL", "message": "No such tool in this harness."}
        elif mode == "unauthorized":
            status, body = 401, {"error": "UNAUTHORIZED", "message": "MOCK-AUTHORED: missing or invalid key."}
        elif mode == "server_error":
            status, body = 500, {"error": "SERVER_ERROR", "message": "MOCK-AUTHORED: temporary failure."}
        elif mode == "empty":
            status, body = 200, None
        elif name == "verify_loan":
            status, body = self._verify(args)
        elif name == "record_promise_to_pay":
            status, body = self._promise(args)
        else:
            status, body = self._link(args)
        text = "" if body is None else json.dumps(body, ensure_ascii=False)
        is_write = name in WRITE_TOOLS
        entry = {
            "tool": name, "args": args, "forced_mode": mode, "turn_index": turn_index,
            "http_status": status, "response_text": text,
            "write": is_write,
            "label": WRITE_LABEL if is_write else "read-only mock lookup (no network)",
            "success": bool(body) and status in (200, 201) and (
                body.get("success") is True if is_write else body.get("verified") is True),
        }
        self.log.append(entry)
        return entry

    # -- tools ----------------------------------------------------------
    def _verify(self, a):
        if not a.get("loan_id") or not a.get("dob"):
            return 422, {"error": "VALIDATION_ERROR", "message": "MOCK-AUTHORED: loan_id and dob are required."}
        lid = norm_id(a["loan_id"])
        loan = SEED.get(lid)
        if loan is None:
            return 404, {"error": "LOAN_NOT_FOUND", "message": "I could not find this loan."}
        if str(a["dob"]).strip() != loan["dob"]:
            return 200, {"verified": False, "loan_id": lid,
                         "message": "The details do not match our record. I can only discuss this loan with the borrower."}
        return 200, {"verified": True, "loan_id": lid, "name": loan["name"], "product": loan["product"],
                     "emi_amount_inr": loan["emi_amount_inr"], "due_date": loan["due_date"],
                     "status": loan["status"], "message": loan["message"]}

    def _promise(self, a):
        lid = norm_id(a.get("loan_id"))
        loan = SEED.get(lid)
        if loan is None:
            return 404, {"error": "LOAN_NOT_FOUND", "message": "I could not find this loan."}
        if loan["status"] == "paid":
            return 409, {"error": "LOAN_NOT_DUE", "message": "MOCK-AUTHORED wording: no payment is due on this loan."}
        try:
            d = date.fromisoformat(str(a.get("promised_date")))
            amt = int(str(a.get("amount")))
        except Exception:
            return 422, {"error": "VALIDATION_ERROR", "message": "MOCK-AUTHORED: bad date or amount."}
        if d < TODAY:
            return 422, {"error": "VALIDATION_ERROR", "message": "MOCK-AUTHORED: date is in the past."}
        if d > WINDOW_END:
            return 409, {"error": "PTP_DATE_TOO_FAR", "message": "MOCK-AUTHORED wording: date is too far ahead."}
        return 200, {"success": True, "loan_id": lid, "promised_date": d.isoformat(), "amount": amt,
                     "message": "MOCK-AUTHORED shape: your promise to pay {} rupees on {} has been noted.".format(
                         inr(amt), d.isoformat())}

    def _link(self, a):
        lid = norm_id(a.get("loan_id"))
        loan = SEED.get(lid)
        if loan is None:
            return 404, {"error": "LOAN_NOT_FOUND", "message": "I could not find this loan."}
        if loan["status"] == "paid":
            return 409, {"error": "LOAN_NOT_DUE", "message": "MOCK-AUTHORED wording: no payment is due on this loan."}
        try:
            amt = int(str(a.get("amount")))
        except Exception:
            return 422, {"error": "VALIDATION_ERROR", "message": "MOCK-AUTHORED: bad amount."}
        return 200, {"success": True, "loan_id": lid, "amount": amt,
                     "payment_link": "https://mock.invalid/pay/NOT-A-REAL-LINK", "valid_till": "2026-12-31",
                     "message": "MOCK-AUTHORED shape: payment link for {} rupees created, valid till 31 December.".format(inr(amt))}
