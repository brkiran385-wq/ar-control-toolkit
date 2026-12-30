from datetime import date

import pytest

from arcontrol import analysis, ledger
from arcontrol.generate import generate
from arcontrol.ledger import Invoice, Receipt, pence
from arcontrol.matching import accuracy, apply_cash

CUSTOMERS = {"C1": "Alder Ltd", "C2": "Birch Ltd"}
AS_OF = date(2026, 6, 30)


def inv(ref, amount, customer="C1", due=date(2026, 3, 1), issued=date(2026, 2, 1)):
    return Invoice(ref, customer, issued, due, amount, amount)


def cash(amount, reference="", payer="Alder Ltd", when=date(2026, 4, 1)):
    return Receipt("R1", when, payer, reference, amount)


def apply_one(receipt, invoices):
    return apply_cash([receipt], invoices, CUSTOMERS)[0]


def test_exact_reference_clears_invoice():
    invoices = [inv("INV-1", 5000)]
    assert apply_one(cash(5000, "INV-1"), invoices).rule == "Reference, exact"
    assert invoices[0].open == 0


def test_short_payment_leaves_residual_open():
    invoices = [inv("INV-1", 5000)]
    assert apply_one(cash(4000, "INV-1"), invoices).rule == "Reference, short paid"
    assert invoices[0].open == 1000


def test_overpayment_goes_to_unapplied():
    result = apply_one(cash(6000, "INV-1"), [inv("INV-1", 5000)])
    assert result.allocations == {"INV-1": 5000}
    assert result.unapplied == 1000


def test_one_receipt_pays_several_quoted_invoices():
    result = apply_one(cash(8000, "INV-1 INV-2"), [inv("INV-1", 5000), inv("INV-2", 3000)])
    assert result.allocations == {"INV-1": 5000, "INV-2": 3000}


def test_missing_reference_uses_unique_amount():
    result = apply_one(cash(3000), [inv("INV-1", 5000), inv("INV-2", 3000)])
    assert result.allocations == {"INV-2": 3000}


def test_missing_reference_uses_unique_combination():
    result = apply_one(cash(8000), [inv("INV-1", 5000), inv("INV-2", 3000), inv("INV-3", 900)])
    assert result.allocations == {"INV-1": 5000, "INV-2": 3000}


def test_ambiguous_amount_is_not_guessed():
    result = apply_one(cash(5000), [inv("INV-1", 5000), inv("INV-2", 5000)])
    assert result.rule == "Unapplied: several invoices fit"
    assert result.unapplied == 5000


def test_reference_and_amount_conflict_is_held():
    result = apply_one(cash(3000, "INV-1"), [inv("INV-1", 5000), inv("INV-2", 3000)])
    assert result.rule == "Unapplied: reference and amount conflict"
    assert result.unapplied == 3000


def test_reference_for_another_customer_is_not_used():
    invoices = [inv("INV-1", 5000, customer="C2")]
    assert apply_one(cash(5000, "INV-1"), invoices).allocations == {}
    assert invoices[0].open == 5000


def test_blank_payer_is_identified_from_reference():
    assert apply_one(cash(5000, "INV-1", payer=""), [inv("INV-1", 5000)]).customer_id == "C1"


def test_cash_cannot_pay_an_invoice_not_yet_issued():
    result = apply_one(cash(5000, "INV-1"), [inv("INV-1", 5000, issued=date(2026, 5, 1))])
    assert result.allocations == {}


@pytest.mark.parametrize("days,expected", [
    (0, "Not due"), (1, "1-30"), (30, "1-30"), (31, "31-60"), (60, "31-60"),
    (61, "61-90"), (90, "61-90"), (91, "90+"), (400, "90+")])
def test_bucket_edges(days, expected):
    assert analysis.bucket(days) == expected


def test_expected_loss_uses_matrix():
    totals = {"Not due": 100_000, "1-30": 0, "31-60": 0, "61-90": 0, "90+": 10_000}
    assert analysis.expected_loss(totals) == 500 + 4_000


def test_dso():
    invoices = [inv("INV-1", 9000, issued=date(2026, 6, 1)),
                inv("INV-2", 9000, issued=date(2026, 6, 2))]
    invoices[0].open = 0
    assert analysis.dso(invoices, AS_OF) == 45.0
    assert analysis.dso(invoices, AS_OF, unapplied=4500) == 22.5


def test_customer_with_enough_unapplied_cash_is_not_chased_first():
    invoices = [inv("INV-1", 5000), inv("INV-2", 5000)]
    results = [apply_one(cash(5000), invoices), apply_one(cash(5000), invoices)]
    row = analysis.chase_list(invoices, results, CUSTOMERS, AS_OF)[0]
    assert row["action"] == "Clear unapplied cash before chasing"


def test_controls_fail_when_ledger_is_tampered_with():
    invoices = [inv("INV-1", 5000)]
    results = [apply_one(cash(5000, "INV-1"), invoices)]
    analysis.check_controls(invoices, results)
    invoices[0].open = 1
    with pytest.raises(ValueError, match="Control failed"):
        analysis.check_controls(invoices, results)


def test_pence_is_exact():
    assert pence("0.29") == 29
    with pytest.raises(ValueError):
        pence("1.005")


@pytest.mark.parametrize("seed", range(5))
def test_full_ledger_reconciles_with_few_wrong_matches(tmp_path, seed):
    generate(tmp_path, AS_OF, seed)
    customers, invoices = ledger.load_customers(tmp_path), ledger.load_invoices(tmp_path)
    results = apply_cash(ledger.load_receipts(tmp_path), invoices, customers)
    analysis.check_controls(invoices, results)
    score = accuracy(results, ledger.load_truth(tmp_path))
    assert score["wrong"] / score["applied"] < 0.05
