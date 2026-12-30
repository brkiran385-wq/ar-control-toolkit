# AR Control Toolkit

Matches bank receipts to open invoices, then produces a month-end receivables pack in Excel: aged debt, expected credit loss, DSO, a ranked chase list and control checks.

Written in Python. All data is synthetic: no real company, customer or employer data is used.

![Summary sheet of the Excel pack](docs/summary.png)

## Results on the sample ledger

869 invoices and 499 receipts for 40 invented customers, at 30 November 2026.

| Measure | Result |
|---|---|
| Receipts applied automatically | 434 of 499 (87.0%) |
| Applied receipts allocated incorrectly | 5 of 434 (1.2%) |
| Unapplied cash held for review | £303,079 |
| DSO, gross | 94.8 days |
| DSO, net of unapplied cash | 64.2 days |

**Unapplied cash distorts the ledger.** Customers have already paid £303,079 that is not yet matched, which makes DSO look 31 days worse and puts paid invoices in the overdue buckets. Clearing it comes before chasing.

The five incorrect allocations all went to the right customer. They are short payments covering several invoices, where the shortfall was put on a different invoice from the one the customer meant.

## How cash is matched

Rules run in order of evidence:

1. **Reference.** Every quoted invoice is open and belongs to the payer. Short payments leave a balance on the invoice; overpayments go to unapplied cash.
2. **Amount.** With no usable reference, accept one invoice, or a combination of up to three, only if it is the sole fit.
3. **Hold.** Otherwise leave the cash unapplied with a reason: several invoices fit, no invoice fits, the payer is unknown, or the reference and amount point to different invoices.

The matcher does not guess. A wrong allocation is harder to find later than an unapplied receipt.

## What the pack contains

| Sheet | Contents |
|---|---|
| Summary | Ageing, IFRS 9 provision matrix, DSO, control checks. Loss rates in blue can be changed. |
| Open items | Every unpaid invoice with days overdue and bucket |
| Chase list | Customers ranked by overdue balance × days overdue, with a next action |
| Cash application | Every receipt, the rule used and the invoices it paid |

The ageing, provision, DSO and control checks are live formulas, so each can be traced. See the [sample pack](docs/sample_pack.xlsx).

The run stops with an error unless both of these are zero:

- invoices billed − cash applied − open balance
- cash banked − cash applied − unapplied cash

## Run it

Needs Python 3.10 or later.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m arcontrol run        # writes the pack to output/
pytest                         # runs the tests
python -m arcontrol generate --seed 12   # makes a different ledger in data/
```

## Limits

- Loss rates are illustrative. A real matrix comes from the company's loss history, adjusted for forward-looking information.
- The provision is on gross balances, so unapplied cash overstates it.
- One currency, no credit notes, no disputed-invoice status.
- Payers are identified by exact name.
- Accuracy is measured on synthetic errors I chose. Real remittances would be messier.
