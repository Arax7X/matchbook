# Changelog

## Unreleased

- `--github` is refused together with `--json` or `--markdown`, which it would have spoiled.
- `--github` marks open entries in a GitHub Actions run.
- `--until` reports the position at a cut-off date.
- `--bank-direction-column` reads banks that mark each amount as debit or credit instead of using a minus.
- An amount in brackets, such as `(125.00)`, is read as negative.
- An amount with the minus after it, such as `5.00-`, is read.
- A date with a time, such as `2026-12-31 00:00:00`, is read.
- Tab-separated files, and files that start with a `sep=;` line, are read.
- Redirected output on Windows no longer crashes on names with letters outside its codepage.
- Cutting the output short, as with `| head`, no longer ends in an error.
- Amounts with a narrow space between the thousands or a true minus sign are read.
- A reference between the `/REMI/` style codes of Dutch MT940 statements is found.
- References in the numbered `?20` parts of German MT940 statements are found; before, they stayed open.
- A reference cut in two by the line length of an MT940 payment text is found again.
- MT940 files that start with the bank's own lines, such as `:940:` or a BIC, are recognised instead of being read as CSV.
- A missing entry in a camt.053 statement is warned about.
- A missing line in an MT940 statement is warned about.
- --markdown prints the open entries as a table.
- MT940 bank statements can be used as the bank side.
- A payment without a currency is no longer matched to the sum of ledger lines in different currencies.
- References with accented or non-Latin letters are compared in full; before, `Å-1001` matched `Ä-1001`, and a reference in Cyrillic was treated as empty.
- New options name the columns and date pattern of the bank CSV when they differ from the ledger.
- An unreadable date now names the `--date-format` to use.
- `--paid-out-column` and `--paid-in-column` read bank exports that have two amount columns instead of one.
- `--open-csv` and `--matched-csv` have a `currency` column, so amounts in different currencies can be told apart.
- A CSV line with more values than columns, such as an unquoted `1,234.50`, is refused instead of being read as `1`.
- `--currency-column` names the currency column when it is not called `currency`.
- `--tolerance` no longer matches money going out to a ledger line for money coming in.
- A payment is no longer matched to a ledger line in another currency, when both files say which currency they use. Open totals are given per currency.
- `--date-format` reads CSV dates such as `31-12-2026`.
- A ledger line that two bank entries could take is left open instead of being given to one.
- Line numbers stay right after a blank line in a CSV file.
- A bad `--tolerance` value is reported instead of crashing.
- `--summary` prints counts and totals only.
- `--matched-csv` lists what was matched and why.
- Totals of the open entries and the difference between them.

## 0.3.1

- An invoice number in the payment text is found even when the payer sent their own reference

## 0.3.0

- Reads camt.053 bank statements

## 0.2.0

- `--open-csv` saves the entries that are still open

## 0.1.0

- First version
