# Using Matchbook

Needs Python 3.10 or newer and nothing else.

```sh
pip install git+https://github.com/Arax7X/matchbook
matchbook bank.csv ledger.csv --days 3
```

The bank statement can also be a camt.053 XML file (`matchbook statement.xml ledger.csv`).
Only booked entries are read; money in is positive and money out negative, so the ledger
must use the same signs. A batch stays one entry, and a file with several accounts or
currencies is refused. When a payment's structured or end-to-end reference is missing or not in
the ledger, one is
taken from its text only if exactly one ledger reference appears there. In the output,
"entry 3" is the third entry in the statement.

An MT940 statement works the same way: `matchbook statement.sta ledger.csv`. The reference
comes from the `:61:` line, or from the `:86:` text when exactly one ledger reference is in it.

A CSV file needs `date` (YYYY-MM-DD), `amount` and `reference` columns; other names can be
given with `--date-column`, `--amount-column` and `--reference-column`. Use `--decimal ,`
for amounts such as `1.234,56`. For other date layouts, say how they look:
`--date-format %d-%m-%Y` for `31-12-2026`, or `--date-format %Y%m%d` for `20261231`. It applies to
both CSV files. Exit code 1 means something is still open.
`--open-csv open.csv` saves the open entries for whoever has to chase them.

Many banks export two columns instead of one amount. Name both with
`--paid-out-column "Money out" --paid-in-column "Money in"`; a file that has an `amount` column is
still read from that.

Rules, in order: same reference and amount; one payment equal to all entries with its
reference; the only entry with that amount. All within the date window, and never between
two different references.

## Development

```sh
python -m unittest discover -s tests
```

## Totals and audit trail

After the open entries, the totals on each side and the difference are shown. `--matched-csv matched.csv` writes every matched pair with the rule that matched it. These are on the main branch and not yet in a release.

## Bank fees

```sh
matchbook bank.csv ledger.csv --tolerance 1.00
```

A difference up to the tolerance is accepted only when the reference matches exactly one entry.

## Month-end overview

`--summary` prints the counts and open totals without the line by line list.

## Currencies

If the ledger has a `currency` column, entries in another currency are never matched. A camt.053
statement states its currency itself; a CSV statement needs the same column. With more than one
currency open, each gets its own totals. For another header, such as `Ccy`, add
`--currency-column Ccy`.

## Different column names

When the bank export names its columns differently from the ledger, use `--bank-date-column`, `--bank-amount-column`, `--bank-reference-column` and `--bank-date-format`. They apply to the bank CSV only:

```sh
matchbook bank.csv ledger.csv --bank-date-column Booked --bank-date-format %d/%m/%Y
```

## Debit and credit column

Some banks give every amount without a minus and say in a second column which way it went. Name
that column with `--bank-direction-column`:

```sh
matchbook bank.csv ledger.csv --bank-direction-column "Debit/Credit"
```

`Debit`, `DR`, `D`, `DBIT` and `out` make the amount negative; `Credit`, `CR`, `C`, `CRDT` and `in`
keep it positive. Anything else stops the run.

## Markdown

`--markdown` prints the open entries as a table to paste into a note.
