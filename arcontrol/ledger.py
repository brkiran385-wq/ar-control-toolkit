"""Data types and CSV loading. Money is held in whole pence to avoid float errors."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass
class Invoice:
    ref: str
    customer_id: str
    issued: date
    due: date
    amount: int
    open: int


@dataclass(frozen=True)
class Receipt:
    id: str
    date: date
    payer: str
    reference: str
    amount: int


def pence(text: str) -> int:
    value = Decimal(text) * 100
    if value != value.to_integral_value():
        raise ValueError(f"Amount has more than two decimal places: {text}")
    return int(value)


def _rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_customers(folder: Path) -> dict[str, str]:
    return {r["customer_id"]: r["name"] for r in _rows(folder / "customers.csv")}


def load_invoices(folder: Path) -> list[Invoice]:
    out, seen = [], set()
    for r in _rows(folder / "invoices.csv"):
        if r["invoice"] in seen:
            raise ValueError(f"Duplicate invoice number: {r['invoice']}")
        seen.add(r["invoice"])
        amount = pence(r["amount"])
        out.append(Invoice(r["invoice"], r["customer_id"], date.fromisoformat(r["invoice_date"]),
                           date.fromisoformat(r["due_date"]), amount, amount))
    return out


def load_receipts(folder: Path) -> list[Receipt]:
    return [Receipt(r["receipt"], date.fromisoformat(r["date"]), r["payer"], r["reference"],
                    pence(r["amount"])) for r in _rows(folder / "receipts.csv")]


def load_truth(folder: Path) -> dict[str, dict[str, int]]:
    truth: dict[str, dict[str, int]] = {}
    for r in _rows(folder / "true_allocations.csv"):
        truth.setdefault(r["receipt"], {})[r["invoice"]] = pence(r["amount"])
    return truth
