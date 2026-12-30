"""Create a synthetic sales ledger and bank receipts.

Everything is invented. The true allocation of each receipt is written to a separate
file that the matcher never reads, so match accuracy can be measured.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

START = date(2026, 1, 1)
FIRST = ["Alder", "Birch", "Cedar", "Dunmore", "Elmfield", "Foyle", "Glenoak", "Harrow",
         "Islay", "Juniper", "Kestrel", "Larch", "Mourne", "Northgate", "Orchard", "Pinefold"]
SECOND = ["Trading", "Logistics", "Systems", "Foods", "Partners", "Supplies"]


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _pounds(pence: int) -> str:
    return f"{pence / 100:.2f}"


def _typo(ref: str, rng: random.Random) -> str:
    """Swap two neighbouring digits, as a customer mistyping a reference would."""
    digits = list(ref[4:])
    i = rng.randrange(len(digits) - 1)
    digits[i], digits[i + 1] = digits[i + 1], digits[i]
    return "INV-" + "".join(digits)


def generate(out: Path, as_of: date, seed: int = 7, customers: int = 40) -> None:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    names = [f"{a} {b} Ltd" for a in FIRST for b in SECOND]
    rng.shuffle(names)

    customer_rows, invoice_rows, payments = [], [], []
    number = 10001
    for c in range(customers):
        cid, name = f"C{c + 1:03d}", names[c]
        terms = rng.choice([14, 30, 30, 30, 60])
        # Average days late: most customers are close to terms, a few are poor payers.
        lateness = rng.choice([-2, 0, 3, 5, 8, 12, 20, 45])
        customer_rows.append([cid, name, terms])
        monthly_fee = rng.randrange(40_000, 600_000, 2_500)  # pence
        pending = []
        for month in range(1, as_of.month + 1):
            for line in range(rng.randint(1, 3)):
                day = date(START.year, month, rng.randint(1, 28))
                if day > as_of:
                    continue
                # The first line is a fixed subscription, so equal amounts recur.
                amount = monthly_fee if line == 0 else rng.randrange(15_000, 900_000)
                ref = f"INV-{number}"
                number += 1
                due = day + timedelta(days=terms)
                invoice_rows.append([ref, cid, day, due, _pounds(amount)])
                paid = due + timedelta(days=round(rng.gauss(lateness, 6)))
                if rng.random() < 0.06:
                    continue  # never paid
                pending.append((max(paid, day), ref, amount))
        # Customers often settle several invoices in one transfer.
        pending.sort()
        while pending:
            size = rng.choices([1, 2, 3], [65, 25, 10])[0]
            batch, pending = pending[:size], pending[size:]
            payments.append((max(p[0] for p in batch), cid, name, batch))

    receipt_rows, truth_rows = [], []
    payments.sort(key=lambda p: (p[0], p[1]))
    count = 0
    for when, cid, name, batch in payments:
        if when > as_of:
            continue
        count += 1
        rid = f"R{count:04d}"
        refs = [b[1] for b in batch]
        total = sum(b[2] for b in batch)
        payer, text = name, " ".join(refs)
        applied = {b[1]: b[2] for b in batch}
        kind = rng.choices(
            ["clean", "no_reference", "short", "bank_fee", "typo", "overpaid", "unknown_payer"],
            [62, 16, 6, 5, 5, 3, 3])[0]
        if kind == "no_reference":
            text = "PAYMENT"
        elif kind == "typo":
            text = " ".join([_typo(refs[0], rng), *refs[1:]])
        elif kind == "unknown_payer":
            payer, text = "", "FASTER PAYMENT"
        elif kind == "overpaid":
            total += rng.randrange(5_000, 40_000)
        elif kind in ("short", "bank_fee"):
            cut = 1_500 if kind == "bank_fee" else rng.randrange(5_000, 14_000)
            total -= cut
            applied[refs[-1]] -= cut
        receipt_rows.append([rid, when, payer, text, _pounds(total)])
        truth_rows += [[rid, ref, _pounds(a)] for ref, a in applied.items()]

    _write(out / "customers.csv", ["customer_id", "name", "terms_days"], customer_rows)
    _write(out / "invoices.csv",
           ["invoice", "customer_id", "invoice_date", "due_date", "amount"], invoice_rows)
    _write(out / "receipts.csv",
           ["receipt", "date", "payer", "reference", "amount"], receipt_rows)
    _write(out / "true_allocations.csv", ["receipt", "invoice", "amount"], truth_rows)
