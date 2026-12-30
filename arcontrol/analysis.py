"""Ageing, DSO, expected credit loss, chase list and control checks."""
from __future__ import annotations

from datetime import date, timedelta

from .ledger import Invoice
from .matching import Result

BUCKETS = ["Not due", "1-30", "31-60", "61-90", "90+"]

# IFRS 9 simplified approach. Illustrative rates: a real matrix comes from the
# company's own loss history, adjusted for forward-looking information.
LOSS_RATES = {"Not due": 0.005, "1-30": 0.02, "31-60": 0.05, "61-90": 0.15, "90+": 0.40}


def days_overdue(inv: Invoice, as_of: date) -> int:
    return max((as_of - inv.due).days, 0)


def bucket(days: int) -> str:
    if days <= 0:
        return "Not due"
    return BUCKETS[min((days - 1) // 30 + 1, 4)]


def ageing(invoices: list[Invoice], as_of: date) -> dict[str, int]:
    totals = dict.fromkeys(BUCKETS, 0)
    for inv in invoices:
        totals[bucket(days_overdue(inv, as_of))] += inv.open
    return totals


def expected_loss(totals: dict[str, int]) -> int:
    return round(sum(totals[b] * LOSS_RATES[b] for b in BUCKETS))


def recent_sales(invoices: list[Invoice], as_of: date, window: int = 90) -> int:
    start = as_of - timedelta(days=window)
    return sum(i.amount for i in invoices if start < i.issued <= as_of)


def dso(invoices: list[Invoice], as_of: date, unapplied: int = 0, window: int = 90) -> float:
    """Closing receivables, less any unapplied cash, over the last `window` days of sales."""
    sales = recent_sales(invoices, as_of, window)
    return (sum(i.open for i in invoices) - unapplied) / sales * window if sales else 0.0


def action(days: int, overdue: int, unapplied: int) -> str:
    if unapplied >= overdue:
        return "Clear unapplied cash before chasing"
    if days <= 14:
        return "Reminder email with statement"
    if days <= 30:
        return "Phone call"
    if days <= 60:
        return "Escalate to account manager"
    return "Credit hold review"


def chase_list(invoices: list[Invoice], results: list[Result],
               customers: dict[str, str], as_of: date) -> list[dict]:
    """Rank customers by overdue balance x days overdue, so size and age both count."""
    unapplied: dict[str, int] = {}
    for r in results:
        if r.customer_id:
            unapplied[r.customer_id] = unapplied.get(r.customer_id, 0) + r.unapplied
    rows = []
    for cid, name in customers.items():
        late = [i for i in invoices
                if i.customer_id == cid and i.open and days_overdue(i, as_of)]
        if not late:
            continue
        overdue, oldest = sum(i.open for i in late), max(days_overdue(i, as_of) for i in late)
        cash = unapplied.get(cid, 0)
        rows.append({"customer": name, "overdue": overdue, "oldest": oldest, "unapplied": cash,
                     "score": sum(i.open * days_overdue(i, as_of) for i in late),
                     "action": action(oldest, overdue, cash)})
    return sorted(rows, key=lambda r: -r["score"])


def check_controls(invoices: list[Invoice], results: list[Result]) -> dict[str, int]:
    """Differences that must be zero. Raises if the ledger does not reconcile."""
    billed, still_open = sum(i.amount for i in invoices), sum(i.open for i in invoices)
    applied = sum(sum(r.allocations.values()) for r in results)
    banked, unapplied = sum(r.receipt.amount for r in results), sum(r.unapplied for r in results)
    checks = {"Invoices billed - cash applied - open balance": billed - applied - still_open,
              "Cash banked - cash applied - unapplied cash": banked - applied - unapplied,
              "Invoices with a negative balance": sum(i.open < 0 for i in invoices),
              "Receipts applied beyond their value": sum(r.unapplied < 0 for r in results)}
    failed = [name for name, diff in checks.items() if diff]
    if failed:
        raise ValueError("Control failed: " + "; ".join(failed))
    return checks
