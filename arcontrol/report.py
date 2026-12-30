"""Month-end Excel pack. Totals are live formulas, so a reviewer can trace each figure."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .analysis import BUCKETS, LOSS_RATES, bucket, days_overdue, recent_sales
from .ledger import Invoice
from .matching import Result

MONEY = "#,##0.00;[Red](#,##0.00);-"
HEAD = PatternFill("solid", fgColor="1F3A5F")


def _sheet(wb: Workbook, title: str, header: list[str], rows: list[list],
           widths: list[int], money: tuple[int, ...] = ()):
    ws = wb.create_sheet(title)
    ws.append(header)
    for row in rows:
        ws.append(row)
    for cell in ws[1]:
        cell.font, cell.fill = Font(name="Calibri", bold=True, color="FFFFFF"), HEAD
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for col in money:
        for (cell,) in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            cell.number_format = MONEY
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def write_report(path: Path, as_of: date, invoices: list[Invoice], results: list[Result],
                 customers: dict[str, str], chase: list[dict]) -> None:
    wb = Workbook()
    s = wb.active
    s.title = "Summary"

    open_rows = [[i.ref, customers[i.customer_id], i.issued, i.due, i.amount / 100, i.open / 100,
                  days_overdue(i, as_of), bucket(days_overdue(i, as_of))]
                 for i in sorted(invoices, key=lambda i: i.due) if i.open]
    _sheet(wb, "Open items", ["Invoice", "Customer", "Issued", "Due", "Billed", "Open",
                              "Days overdue", "Bucket"], open_rows,
           [13, 28, 12, 12, 14, 14, 14, 11], (5, 6))
    _sheet(wb, "Chase list", ["Rank", "Customer", "Overdue", "Oldest (days)", "Unapplied cash",
                              "Next action"],
           [[n, c["customer"], c["overdue"] / 100, c["oldest"], c["unapplied"] / 100, c["action"]]
            for n, c in enumerate(chase, 1)], [7, 28, 14, 15, 16, 38], (3, 5))
    _sheet(wb, "Cash application", ["Receipt", "Date", "Payer", "Bank reference", "Amount",
                                    "Applied", "Unapplied", "Rule", "Invoices"],
           [[r.receipt.id, r.receipt.date, r.receipt.payer or "(blank)", r.receipt.reference,
             r.receipt.amount / 100, sum(r.allocations.values()) / 100, r.unapplied / 100,
             r.rule, ", ".join(r.allocations)] for r in results],
           [10, 12, 28, 34, 14, 14, 14, 34, 34], (5, 6, 7))

    s["A1"], s["A1"].font = "Receivables month-end pack", Font(name="Calibri", bold=True, size=14)
    s["A2"] = f"As at {as_of:%d %B %Y}. GBP. Synthetic data."
    s.append([])
    s.append(["Ageing", "Open balance", "Share", "Loss rate", "Expected loss"])
    for b in BUCKETS:
        n = s.max_row + 1
        s.append([b, f"=SUMIFS('Open items'!F:F,'Open items'!H:H,A{n})", f"=B{n}/B$10",
                  LOSS_RATES[b], f"=B{n}*D{n}"])
    s.append(["Total", "=SUM(B5:B9)", "=SUM(C5:C9)", None, "=SUM(E5:E9)"])
    for n in range(5, 10):
        s[f"D{n}"].font = Font(name="Calibri", color="0000FF")  # blue = input a user may change
    s["A12"], s["B12"] = "Overdue share of ledger", "=1-C5"
    s["A13"], s["B13"] = "Unapplied cash", "=SUM('Cash application'!G:G)"
    s["A14"], s["B14"] = "Sales, last 90 days", recent_sales(invoices, as_of) / 100
    s["A15"], s["B15"] = "DSO, gross (days)", "=B10/B14*90"
    s["A16"], s["B16"] = "DSO, net of unapplied cash (days)", "=(B10-B13)/B14*90"
    s["A18"] = "Control checks (must be zero)"
    s["A19"] = "Invoices billed - cash applied - open balance"
    s["B19"] = f"=ROUND({sum(i.amount for i in invoices) / 100}-SUM('Cash application'!F:F)-B10,2)"
    s["A20"] = "Cash banked - cash applied - unapplied cash"
    s["B20"] = ("=ROUND(SUM('Cash application'!E:E)-SUM('Cash application'!F:F)"
                "-SUM('Cash application'!G:G),2)")
    for cell in s[4]:
        cell.font, cell.fill = Font(name="Calibri", bold=True, color="FFFFFF"), HEAD
    for ref in ("A10", "B10", "C10", "E10", "A18"):
        s[ref].font = Font(name="Calibri", bold=True)
    for n in range(5, 11):
        s[f"B{n}"].number_format = s[f"E{n}"].number_format = MONEY
        s[f"C{n}"].number_format = s[f"D{n}"].number_format = "0.0%"
    s["B12"].number_format = "0.0%"
    s["B13"].number_format = s["B14"].number_format = MONEY
    s["B15"].number_format = s["B16"].number_format = "0.0"
    s["B19"].number_format = s["B20"].number_format = "0.00"
    for col, width in zip("ABCDE", (46, 17, 10, 11, 16)):
        s.column_dimensions[col].width = width
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
