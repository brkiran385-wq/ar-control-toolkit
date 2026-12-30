"""Cash application: allocate bank receipts to open invoices.

Rules run in order of evidence. When the evidence is ambiguous the cash is left
unapplied with a reason, because a wrong allocation is harder to find than an open one.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations

from .ledger import Invoice, Receipt

REF = re.compile(r"INV-\d+")
MAX_COMBINATION = 3
MAX_POOL = 25  # above this, combinations are too likely to match by chance


@dataclass
class Result:
    receipt: Receipt
    customer_id: str | None
    rule: str
    allocations: dict[str, int] = field(default_factory=dict)

    @property
    def unapplied(self) -> int:
        return self.receipt.amount - sum(self.allocations.values())


def _allocate(receipt: Receipt, invoices: list[Invoice]) -> dict[str, int]:
    """Spread the cash oldest first, never beyond an invoice's open balance."""
    left, out = receipt.amount, {}
    for inv in sorted(invoices, key=lambda i: (i.due, i.ref)):
        used = min(left, inv.open)
        if used:
            inv.open -= used
            left -= used
            out[inv.ref] = used
    return out


def match_one(receipt: Receipt, invoices: list[Invoice], ids_by_name: dict[str, str]) -> Result:
    available = [i for i in invoices if i.open > 0 and i.issued <= receipt.date]
    by_ref = {i.ref: i for i in available}
    customer = ids_by_name.get(receipt.payer)
    refs = list(dict.fromkeys(REF.findall(receipt.reference)))
    quoted = [by_ref[r] for r in refs if r in by_ref]

    if customer is None and quoted and len({i.customer_id for i in quoted}) == 1:
        customer = quoted[0].customer_id
    if customer is None:
        return Result(receipt, None, "Unapplied: payer not identified")

    # 1. Every quoted reference is open and belongs to the payer.
    if refs and len(quoted) == len(refs) and all(i.customer_id == customer for i in quoted):
        total = sum(i.open for i in quoted)
        # A mistyped reference can hit another real invoice. If the amount disagrees with
        # the quoted invoices but equals a different one exactly, a person should decide.
        if receipt.amount != total and any(
                i.open == receipt.amount and i.customer_id == customer and i not in quoted
                for i in available):
            return Result(receipt, customer, "Unapplied: reference and amount conflict")
        rule = ("Reference, exact" if receipt.amount == total else
                "Reference, short paid" if receipt.amount < total else "Reference, overpaid")
        return Result(receipt, customer, rule, _allocate(receipt, quoted))

    # 2. No usable reference: accept one invoice, or one combination, if it is the only fit.
    pool = [i for i in available if i.customer_id == customer]
    for size in range(1, MAX_COMBINATION + 1):
        if size > 1 and len(pool) > MAX_POOL:
            break
        fits = [c for c in combinations(pool, size)
                if sum(i.open for i in c) == receipt.amount]
        if len(fits) == 1:
            rule = "Amount, single invoice" if size == 1 else "Amount, invoice combination"
            return Result(receipt, customer, rule, _allocate(receipt, list(fits[0])))
        if fits:
            return Result(receipt, customer, "Unapplied: several invoices fit")
    return Result(receipt, customer, "Unapplied: no invoice fits")


def apply_cash(receipts: list[Receipt], invoices: list[Invoice],
               customers: dict[str, str]) -> list[Result]:
    ids_by_name = {name: cid for cid, name in customers.items()}
    if len(ids_by_name) != len(customers):
        raise ValueError("Customer names must be unique to identify payers")
    return [match_one(r, invoices, ids_by_name)
            for r in sorted(receipts, key=lambda r: (r.date, r.id))]


def accuracy(results: list[Result], truth: dict[str, dict[str, int]]) -> dict[str, int]:
    """Compare with the known answer. 'wrong' means cash went to an incorrect allocation."""
    applied = [r for r in results if r.allocations]
    right = sum(r.allocations == truth[r.receipt.id] for r in applied)
    return {"receipts": len(results), "applied": len(applied),
            "right": right, "wrong": len(applied) - right}
