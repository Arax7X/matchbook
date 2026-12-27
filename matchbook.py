"""Match bank statement lines to ledger entries, and never guess."""

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal

__version__ = "0.2.0"


def parse_amount(text: str, decimal: str = ".") -> Decimal:
    """Read an amount strictly, so 1,23 is never silently read as 123."""
    thousands = "," if decimal == "." else "."
    t, d = re.escape(thousands), re.escape(decimal)
    value = text.strip().replace("\u00a0", "").replace(" ", "")
    if not re.fullmatch(rf"[+-]?(\d{{1,3}}({t}\d{{3}})+|\d+)({d}\d+)?", value):
        raise ValueError(f"not an amount with '{decimal}' as decimal sign: {text!r}")
    return Decimal(value.replace(thousands, "").replace(decimal, "."))


def _reference(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def read(path, date_column="date", amount_column="amount",
         reference_column="reference", decimal="."):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        sample = handle.readline()
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        handle.seek(0)
        reader = csv.DictReader(handle, delimiter=delimiter)
        names = [name.strip().lower() for name in reader.fieldnames or []]
        headers = dict(zip(names, reader.fieldnames or []))
        twice = [c for c in (date_column, amount_column, reference_column)
                 if names.count(c.lower()) > 1]
        if twice:
            raise ValueError(f"{path}: column appears twice: {', '.join(twice)}")
        missing = [c for c in (date_column, amount_column, reference_column)
                   if c.lower() not in headers]
        if missing:
            raise ValueError(f"{path}: missing column(s): {', '.join(missing)}")
        rows = []
        for line, row in enumerate(reader, 2):
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue
            try:
                rows.append({
                    "line": line,
                    "date": date.fromisoformat((row[headers[date_column.lower()]] or "").strip()),
                    "amount": parse_amount(row[headers[amount_column.lower()]] or "", decimal),
                    "reference": (row[headers[reference_column.lower()]] or "").strip(),
                })
            except ValueError as error:
                raise ValueError(f"{path}, line {line}: {error}") from None
    return rows


def match(bank, ledger, days: int = 3):
    """Return (matches, unmatched_bank, unmatched_ledger).

    A pair is only made when exactly one candidate exists on both sides.
    """
    open_bank = {i: row for i, row in enumerate(bank)}
    open_ledger = {i: row for i, row in enumerate(ledger)}
    matches = []

    def close(bank_id, ledger_ids, rule):
        matches.append({"rule": rule, "bank": open_bank.pop(bank_id),
                        "ledger": [open_ledger.pop(i) for i in ledger_ids]})

    def near(a, b):
        return abs((a["date"] - b["date"]).days) <= days

    def compatible(a, b):
        one, two = _reference(a["reference"]), _reference(b["reference"])
        return not one or not two or one == two

    def one_to_one(rule, key):
        theirs = defaultdict(list)
        for i, row in open_ledger.items():
            if key(row) is not None:
                theirs[key(row)].append(i)
        claims = defaultdict(list)
        for b, row in open_bank.items():
            candidates = [i for i in theirs.get(key(row), []) if near(row, open_ledger[i]) and compatible(row, open_ledger[i])]
            if len(candidates) == 1:
                claims[candidates[0]].append(b)
        for ledger_id, bank_ids in claims.items():
            if len(bank_ids) == 1:
                close(bank_ids[0], [ledger_id], rule)

    one_to_one("reference and amount",
               lambda r: (_reference(r["reference"]), r["amount"])
               if _reference(r["reference"]) else None)

    # One payment covering several entries that share its reference.
    groups = defaultdict(list)
    for i, row in open_ledger.items():
        if _reference(row["reference"]):
            groups[_reference(row["reference"])].append(i)
    paying = defaultdict(list)
    for b, row in open_bank.items():
        paying[_reference(row["reference"])].append(b)
    for reference, ids in groups.items():
        payers = paying.get(reference, [])
        if len(ids) > 1 and len(payers) == 1:
            payment = open_bank[payers[0]]
            if (sum(open_ledger[i]["amount"] for i in ids) == payment["amount"]
                    and all(near(payment, open_ledger[i]) for i in ids)):
                close(payers[0], ids, "sum of entries with this reference")

    one_to_one("only entry with this amount", lambda r: r["amount"])

    return matches, list(open_bank.values()), list(open_ledger.values())


def _show(row):
    return f"line {row['line']}: {row['date']} {row['amount']} {row['reference']}".rstrip()


def _cell(text: str) -> str:
    """Stop a spreadsheet from running a reference as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def write_open(path, bank, ledger):
    """The entries a person still has to look at, ready for a spreadsheet."""
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["side", "line", "date", "amount", "reference"])
        for side, rows in (("bank", bank), ("ledger", ledger)):
            for r in rows:
                writer.writerow([side, r["line"], r["date"], r["amount"], _cell(r["reference"])])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="matchbook", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("bank", help="bank statement CSV")
    parser.add_argument("ledger", help="ledger CSV")
    parser.add_argument("--days", type=int, default=3, help="allowed date difference")
    parser.add_argument("--decimal", choices=[".", ","], default=".")
    parser.add_argument("--date-column", default="date")
    parser.add_argument("--amount-column", default="amount")
    parser.add_argument("--reference-column", default="reference")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--open-csv", metavar="FILE", help="also write the open entries here")
    args = parser.parse_args(argv)
    if args.days < 0:
        parser.error("--days cannot be negative")
    columns = (args.date_column, args.amount_column, args.reference_column, args.decimal)
    try:
        matches, bank, ledger = match(
            read(args.bank, *columns), read(args.ledger, *columns), args.days)
        if args.open_csv:
            if any(os.path.exists(args.open_csv) and os.path.samefile(args.open_csv, source)
                   for source in (args.bank, args.ledger)):
                raise ValueError("--open-csv would overwrite an input file")
            write_open(args.open_csv, bank, ledger)
    except UnicodeError:
        print("matchbook: the file is not UTF-8; in Excel, save it as 'CSV UTF-8'", file=sys.stderr)
        return 2
    except (OSError, ValueError, csv.Error) as error:
        print(f"matchbook: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"matches": matches, "unmatched_bank": bank,
                          "unmatched_ledger": ledger}, indent=2, default=str))
    else:
        for m in matches:
            entries = ", ".join(str(r["line"]) for r in m["ledger"])
            print(f"matched  bank {m['bank']['line']} = ledger {entries}  ({m['rule']})")
        for row in bank:
            print(f"open in bank    {_show(row)}")
        for row in ledger:
            print(f"open in ledger  {_show(row)}")
        print(f"{len(matches)} matched, {len(bank)} open in bank, {len(ledger)} open in ledger")
    return 1 if bank or ledger else 0


if __name__ == "__main__":
    sys.exit(main())
