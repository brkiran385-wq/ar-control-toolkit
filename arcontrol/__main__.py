"""Command line: `python -m arcontrol generate` then `python -m arcontrol run`."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
from pathlib import Path

from . import analysis, ledger
from .generate import generate
from .matching import accuracy, apply_cash
from .report import write_report


def run(data: Path, out: Path, as_of: date) -> None:
    customers = ledger.load_customers(data)
    invoices = [i for i in ledger.load_invoices(data) if i.issued <= as_of]
    receipts = [r for r in ledger.load_receipts(data) if r.date <= as_of]
    results = apply_cash(receipts, invoices, customers)
    analysis.check_controls(invoices, results)
    totals = analysis.ageing(invoices, as_of)
    chase = analysis.chase_list(invoices, results, customers, as_of)
    unapplied = sum(r.unapplied for r in results)
    path = out / f"receivables_{as_of}.xlsx"
    write_report(path, as_of, invoices, results, customers, chase)

    print(f"Receivables at {as_of}: {len(invoices)} invoices, {len(receipts)} receipts\n")
    print("Cash application")
    for rule, n in Counter(r.rule for r in results).most_common():
        print(f"  {rule:<42}{n:>5}")
    if (data / "true_allocations.csv").exists():
        a = accuracy(results, ledger.load_truth(data))
        print(f"  Applied {a['applied']} of {a['receipts']} ({a['applied'] / a['receipts']:.1%}); "
              f"{a['wrong']} wrong when checked against the known answer")
    print("\nAgeing (GBP)")
    for name, value in totals.items():
        print(f"  {name:<10}{value / 100:>14,.2f}")
    print(f"  {'Total':<10}{sum(totals.values()) / 100:>14,.2f}")
    print(f"\nUnapplied cash  {unapplied / 100:,.2f}")
    print(f"Expected loss   {analysis.expected_loss(totals) / 100:,.2f}")
    print(f"DSO             {analysis.dso(invoices, as_of):.1f} days gross, "
          f"{analysis.dso(invoices, as_of, unapplied):.1f} net of unapplied cash")
    print("Controls        all zero")
    print("\nTop 5 to chase")
    for c in chase[:5]:
        print(f"  {c['customer']:<26}{c['overdue'] / 100:>12,.2f}{c['oldest']:>5}d  {c['action']}")
    print(f"\nWrote {path}")


def main() -> None:
    p = argparse.ArgumentParser(prog="arcontrol", description=__doc__)
    p.add_argument("command", choices=["generate", "run"])
    p.add_argument("--data", type=Path, default=Path("data"))
    p.add_argument("--out", type=Path, default=Path("output"))
    p.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 11, 30))
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    if a.command == "generate":
        generate(a.data, a.as_of, a.seed)
        print(f"Wrote synthetic ledger to {a.data}/")
    else:
        run(a.data, a.out, a.as_of)


if __name__ == "__main__":
    main()
