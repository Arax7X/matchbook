"""Match bank statement lines to ledger entries, and never guess."""

import argparse
import csv
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from xml.parsers import expat

__version__ = "0.3.1"


def parse_amount(text: str, decimal: str = ".") -> Decimal:
    """Read an amount strictly, so 1,23 is never silently read as 123."""
    thousands = "," if decimal == "." else "."
    t, d = re.escape(thousands), re.escape(decimal)
    # French exports put a narrow space between thousands, some others a true minus sign.
    value = re.sub(r"[ \u00a0\u202f\u2009]", "", text.strip()).replace("\u2212", "-")
    # Accounting exports write a negative amount in brackets.
    value = re.sub(r"^\(([^()+-]+)\)$", r"-\1", value)
    # SAP and other systems write the minus after the number.
    value = re.sub(r"^([^+-]+)-$", r"-\1", value)
    if not re.fullmatch(rf"[+-]?(\d{{1,3}}({t}\d{{3}})+|\d+)({d}\d+)?", value):
        raise ValueError(f"not an amount with '{decimal}' as decimal sign: {text!r}")
    return Decimal(value.replace(thousands, "").replace(decimal, "."))


def _reference(text: str) -> str:
    # Every letter counts, not only A to Z: two Cyrillic references are two references.
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFC", text).upper())


def parse_date(text: str, pattern: str = None) -> date:
    text = text.strip()
    if pattern:
        return datetime.strptime(text, pattern).date()
    # Database and spreadsheet exports often add a time, which says nothing here.
    stamp = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[ T]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?", text)
    try:
        return date.fromisoformat(stamp[1] if stamp else text)
    except ValueError:
        found = re.fullmatch(r"\d{1,2}([-/.])\d{1,2}\1\d{4}", text)
        hint = (f"; add --date-format %d{found[1]}%m{found[1]}%Y (day first) or "
                f"%m{found[1]}%d{found[1]}%Y (month first)" if found else "; write it like 2026-12-31")
        raise ValueError(f"date {text!r}{hint}") from None


def _in_minus_out(paid_out, paid_in, decimal):
    """One signed amount from two columns. Banks write money paid out with or without a minus."""
    out = parse_amount(paid_out, decimal) if (paid_out or "").strip() else None
    into = parse_amount(paid_in, decimal) if (paid_in or "").strip() else None
    if out is None and into is None:
        raise ValueError("no amount paid out or paid in")
    if out and into:
        raise ValueError("an amount both paid out and paid in")
    return (into or Decimal(0)) - abs(out or Decimal(0))


# What banks write in the column that says which way an amount went.
MONEY_OUT = {"debit", "dr", "d", "dbit", "out"}
MONEY_IN = {"credit", "cr", "c", "crdt", "in"}


def _with_direction(amount, mark):
    """The amount with the sign that a debit or credit column gives it."""
    word = (mark or "").strip().lower().rstrip(".")
    if word in MONEY_OUT:
        return -abs(amount)
    if word not in MONEY_IN:
        raise ValueError(f"not a debit or credit mark: {mark!r}")
    if amount < 0:
        raise ValueError(f"a negative amount marked {mark.strip()!r}; check the file")
    return amount


def _separator(handle):
    """(separator, lines to skip) for a CSV file, leaving it at the header line."""
    first = handle.readline()
    # Excel understands a first line such as "sep=;", and some exports write it.
    said = re.fullmatch(r'"?sep=(.)"?\r?\n?', first, re.IGNORECASE)
    if said:
        return said[1], 1
    handle.seek(0)
    return max(",;\t", key=first.count), 0


def read(path, date_column="date", amount_column="amount",
         reference_column="reference", decimal=".", date_format=None,
         currency_column=None, out_column=None, in_column=None, direction_column=None):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        delimiter, skipped = _separator(handle)
        reader = csv.DictReader(handle, delimiter=delimiter)
        names = [name.strip().lower() for name in reader.fieldnames or []]
        headers = dict(zip(names, reader.fieldnames or []))
        # A file with "paid out" and "paid in" columns has no single amount column.
        split = bool(out_column and in_column and amount_column.lower() not in headers
                     and (out_column.lower() in headers or in_column.lower() in headers))
        amounts = (out_column, in_column) if split else (amount_column,)
        wanted = (date_column, *amounts, reference_column, currency_column, direction_column)
        twice = [c for c in wanted if c and names.count(c.lower()) > 1]
        if twice:
            raise ValueError(f"{path}: column appears twice: {', '.join(twice)}")
        missing = [c for c in wanted if c and c.lower() not in headers]
        if missing:
            raise ValueError(f"{path}: missing column(s): {', '.join(missing)}")
        currency = headers.get((currency_column or "currency").lower())
        rows = []
        for row in reader:
            line = reader.line_num + skipped
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue
            try:
                # An unquoted comma shifts the columns: 1,234.50 would be read as 1.
                if any((v or "").strip() for v in row.get(None, [])):
                    raise ValueError("more values than there are columns; put quotes around "
                                     "values that hold the separator")
                rows.append({
                    "line": line,
                    "date": parse_date(row[headers[date_column.lower()]] or "", date_format),
                    "amount": _in_minus_out(
                        row[headers[out_column.lower()]], row[headers[in_column.lower()]], decimal)
                    if split else parse_amount(row[headers[amount_column.lower()]] or "", decimal),
                    "reference": (row[headers[reference_column.lower()]] or "").strip(),
                })
                if direction_column:
                    rows[-1]["amount"] = _with_direction(
                        rows[-1]["amount"], row[headers[direction_column.lower()]])
                code = (row[currency] or "").strip().upper() if currency else ""
                if code:
                    rows[-1]["currency"] = code
            except ValueError as error:
                raise ValueError(f"{path}, line {line}: {error}") from None
    return rows


def is_xml(path) -> bool:
    with open(path, "rb") as handle:
        start = handle.read(200)
    return start.lstrip(b"\xef\xbb\xbf\xff\xfe\x00 \t\r\n").startswith(b"<")


def is_mt940(path) -> bool:
    with open(path, "rb") as handle:
        start = handle.read(200).lstrip(b"\xef\xbb\xbf\r\n ")
    # Some banks put their own lines first, such as ":940:" or a BIC.
    return start.startswith((b":20:", b"{1:")) or b"\n:20:" in start


# Value date, optional booking date, debit/credit mark, amount, type code, references.
MT940_LINE = re.compile(r"(\d{6})(\d{4})?(R?[CD])[A-Z]?(\d+,\d*)[A-Z][A-Z0-9]{3}([^\n]*)")


def _warn_balance(path, opening, moved, closing):
    """Say so when a statement's entries do not lead from its opening to its closing balance."""
    if opening is not None and closing is not None and opening + moved != closing:
        print(f"matchbook: {path}: the entries do not add up: opening {opening} plus {moved} "
              f"is not the closing {closing}; lines may be missing", file=sys.stderr)


def _mt940_balance(value):
    found = re.match(r"([CD])\d{6}[A-Z]{3}(\d+,\d*)", value)
    if not found:
        return None
    return Decimal(found[2].replace(",", ".")) * (1 if found[1] == "C" else -1)


def _mt940_text(value):
    """The payment text of an :86: field."""
    if re.match(r"\d{3}\?\d\d", value):
        # German banks number the parts; 20-29 and 60-63 are one text, cut every 27 characters.
        parts = re.split(r"\?(\d\d)", value.replace("\n", ""))
        purpose = "".join(text for number, text in zip(parts[1::2], parts[2::2])
                          if number[0] == "2" or number in ("60", "61", "62", "63"))
        if purpose:
            return re.sub(r"(EREF|KREF|MREF|CRED|DEBT|SVWZ|ABWA|ABWE|IBAN|BIC)\+",
                          r" \1+", purpose).strip()
    # A line of the full 65 characters was cut there, maybe in the middle of a word.
    text = "".join(line if len(line) >= 65 else line + " " for line in value.split("\n")).strip()
    if text.startswith("/"):
        # Dutch banks mark the parts with codes; a code is not part of the reference next to it.
        text = re.sub(r"/(?:TRTP|IBAN|BIC|NAME|REMI|USTD|STRD|EREF|KREF|MARF|CSID|ORDP|BENM|CNTP|PURP)"
                      r"(?=/|$)/*", " ", text).strip(" /")
    return text


def read_mt940(path):
    """Entries of an MT940 statement: money in is positive."""
    with open(path, "rb") as handle:
        text = handle.read().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    # A field starts with its tag and runs until the next tag or the end of the message.
    fields = re.findall(r"^:(\d\d[A-Z]?):(.*?)(?=^:\d\d[A-Z]?:|^-\}?\s*$|\Z)", text, re.M | re.S)
    rows, currencies, accounts = [], set(), set()
    previous = None
    opening, moved = None, Decimal(0)
    try:
        for tag, value in fields:
            value = value.strip("\n")
            if tag == "25":
                accounts.add(value.strip())
            elif tag in ("60F", "60M"):
                currencies.add(value[7:10])
                opening, moved = _mt940_balance(value), Decimal(0)
            elif tag == "61":
                line = MT940_LINE.match(value)
                if not line:
                    raise ValueError(f"entry {len(rows) + 1}: cannot read the :61: line")
                day, _, mark, amount, rest = line.groups()
                try:
                    booked = datetime.strptime(day, "%y%m%d").date()
                except ValueError:
                    raise ValueError(f"entry {len(rows) + 1}: not a date: {day}") from None
                reference = rest.split("//")[0].strip()
                # A reversed credit takes money out again, a reversed debit brings it back.
                sign = 1 if mark in ("C", "RD") else -1
                rows.append({"line": len(rows) + 1, "unit": "entry", "date": booked,
                             "amount": Decimal(amount.replace(",", ".")) * sign,
                             "reference": "" if reference.upper() == "NONREF" else reference,
                             "text": "", "currency": ""})
                moved += rows[-1]["amount"]
            elif tag in ("62F", "62M"):
                _warn_balance(path, opening, moved, _mt940_balance(value))
                opening = None
            elif tag == "86" and previous == "61":
                rows[-1]["text"] = _mt940_text(value)
            previous = tag
        if not accounts:
            raise ValueError("this file is not an MT940 statement")
        if len(accounts) > 1:
            raise ValueError("the file holds more than one account; split it first")
        if len(currencies) > 1:
            raise ValueError("the file holds more than one currency; split it first")
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from None
    for row in rows:
        row["currency"] = next(iter(currencies), "")
    return rows


def _parse_xml(data: bytes):
    def refuse(*_):
        raise ValueError("a DOCTYPE is not allowed in a bank statement")

    checker = expat.ParserCreate()
    checker.StartDoctypeDeclHandler = refuse
    try:
        checker.Parse(data, True)
        root = ET.fromstring(data)
    except (expat.ExpatError, ET.ParseError, LookupError) as error:
        raise ValueError(f"not readable XML: {error}") from None
    for element in root.iter():
        element.tag = element.tag.rpartition("}")[2]
    return root


def _text(element, *paths) -> str:
    for path in paths:
        value = (element.findtext(path) or "").strip()
        if value:
            return value
    return ""


def _camt_reference(entry):
    """Return (reference, free text) for one booked entry."""
    details = entry.findall("NtryDtls/TxDtls")
    references, texts = set(), []
    for detail in details:
        reference = _text(detail, "RmtInf/Strd/CdtrRefInf/Ref", "Refs/EndToEndId")
        references.add("" if reference.upper() == "NOTPROVIDED" else reference)
        texts += [(t.text or "").strip() for t in detail.findall("RmtInf/Ustrd")]
    # A batch whose payments disagree has no single reference.
    reference = references.pop() if len(references) == 1 else ""
    return reference, " ".join(t for t in texts if t) if len(details) == 1 else ""


def read_camt(path):
    """Booked entries of a camt.053 statement: money in is positive."""
    with open(path, "rb") as handle:
        data = handle.read()
    try:
        root = _parse_xml(data)
        statements = root.findall("BkToCstmrStmt/Stmt")
        if not statements:
            raise ValueError("this XML is not a camt.053 statement")
        accounts = {_text(s, "Acct/Id/IBAN", "Acct/Id/Othr/Id") for s in statements}
        if len(accounts) > 1:
            raise ValueError("the file holds more than one account; split it first")
        rows, currencies, skipped = [], set(), 0
        entries = [e for s in statements for e in s.findall("Ntry")]
        for number, entry in enumerate(entries, 1):
            status = _text(entry, "Sts/Cd", "Sts")
            if status in ("PDNG", "INFO", "FUTR"):
                skipped += 1
                continue
            if status != "BOOK":
                raise ValueError(f"entry {number}: unknown status {status!r}")
            direction = _text(entry, "CdtDbtInd")
            if direction not in ("CRDT", "DBIT"):
                raise ValueError(f"entry {number}: CdtDbtInd must be CRDT or DBIT")
            amount = _text(entry, "Amt")
            if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", amount):
                raise ValueError(f"entry {number}: not an amount: {amount!r}")
            booked = _text(entry, "BookgDt/Dt", "BookgDt/DtTm")
            try:
                booked = date.fromisoformat(booked[:10])
            except ValueError:
                raise ValueError(f"entry {number}: no usable booking date") from None
            currencies.add(entry.find("Amt").get("Ccy"))
            reference, text = _camt_reference(entry)
            rows.append({"line": number, "unit": "entry", "date": booked,
                         "amount": Decimal(amount) * (1 if direction == "CRDT" else -1),
                         "reference": reference, "text": text,
                         "currency": entry.find("Amt").get("Ccy") or ""})
        if len(currencies) > 1:
            raise ValueError("the file holds more than one currency; split it first")
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from None
    for statement in statements:
        balances = {}
        for balance in statement.findall("Bal"):
            value = _text(balance, "Amt")
            if re.fullmatch(r"[0-9]+(\.[0-9]+)?", value):
                sign = -1 if _text(balance, "CdtDbtInd") == "DBIT" else 1
                balances[_text(balance, "Tp/CdOrPrtry/Cd")] = Decimal(value) * sign
        moved = sum((Decimal(_text(e, "Amt")) * (1 if _text(e, "CdtDbtInd") == "CRDT" else -1)
                     for e in statement.findall("Ntry") if _text(e, "Sts/Cd", "Sts") == "BOOK"),
                    Decimal(0))
        _warn_balance(path, balances.get("OPBD"), moved, balances.get("CLBD"))
    if skipped:
        print(f"matchbook: left out {skipped} entry(ies) that are not booked yet", file=sys.stderr)
    return rows


def use_text(bank, ledger):
    """Take a reference from the payment text when exactly one ledger reference is in it.

    Text naming none or several stays as the reference, so nothing is matched
    against it on amount alone.
    """
    every = {_reference(row["reference"]) for row in ledger} - {""}
    known = {}
    for row in ledger:
        raw = row["reference"]
        if len(_reference(raw)) >= 4 and re.search(r"[0-9]", raw):
            known[_reference(raw)] = raw
    for row in bank:
        text = row.get("text")
        # A reference the ledger knows is kept; a payer's own number is not one.
        if not text or _reference(row["reference"]) in every:
            continue
        found = [key for key, raw in known.items() if re.search(
            rf"(?<![^\W_])(?<![^\W_][-/.]){re.escape(raw)}(?![-/.]?[^\W_])",
            text, re.IGNORECASE)]
        if len(found) == 1:
            row["reference"] = known[found[0]]
        elif not row["reference"]:
            row["reference"] = text


def match(bank, ledger, days: int = 3, tolerance: Decimal = Decimal(0)):
    """Return (matches, unmatched_bank, unmatched_ledger).

    A pair is only made when exactly one candidate exists on both sides.
    """
    open_bank = {i: row for i, row in enumerate(bank)}
    open_ledger = {i: row for i, row in enumerate(ledger)}
    matches = []

    def close(bank_id, ledger_ids, rule):
        matches.append({"rule": rule, "bank": open_bank.pop(bank_id),
                        "ledger": [open_ledger.pop(i) for i in ledger_ids]})

    def close_unique(candidates, rule):
        # Every bank entry that could take a ledger line counts, also one that
        # has other options, so a pair is never forced.
        wanted = Counter(i for ids in candidates.values() for i in ids)
        for b, ids in candidates.items():
            if len(ids) == 1 and wanted[ids[0]] == 1:
                close(b, ids, rule(b, ids[0]))

    def near(a, b):
        # 100 USD never settles 100 EUR; a row without a currency matches either.
        one, two = a.get("currency"), b.get("currency")
        if one and two and one != two:
            return False
        return abs((a["date"] - b["date"]).days) <= days

    def compatible(a, b):
        one, two = _reference(a["reference"]), _reference(b["reference"])
        return not one or not two or one == two

    def one_to_one(rule, key):
        theirs = defaultdict(list)
        for i, row in open_ledger.items():
            if key(row) is not None:
                theirs[key(row)].append(i)
        close_unique({b: [i for i in theirs.get(key(row), [])
                          if near(row, open_ledger[i]) and compatible(row, open_ledger[i])]
                      for b, row in open_bank.items()}, lambda b, i: rule)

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
            # A payment without a currency must not add 100 EUR to 200 USD.
            if (len({open_ledger[i].get("currency") for i in ids} - {None}) < 2
                    and sum(open_ledger[i]["amount"] for i in ids) == payment["amount"]
                    and all(near(payment, open_ledger[i]) for i in ids)):
                close(payers[0], ids, "sum of entries with this reference")

    one_to_one("only entry with this amount", lambda r: r["amount"])

    # A small difference is only accepted when the reference agrees, and only once.
    if tolerance:
        def close_enough(a, b):
            return (_reference(a["reference"]) == _reference(b["reference"])
                    and near(a, b) and abs(a["amount"] - b["amount"]) <= tolerance
                    # A fee never turns money paid out into money received.
                    and (a["amount"] < 0) == (b["amount"] < 0))

        close_unique(
            {b: [i for i, other in open_ledger.items() if close_enough(row, other)]
             for b, row in open_bank.items() if _reference(row["reference"])},
            lambda b, i: "reference, amount differs by "
                         f"{open_bank[b]['amount'] - open_ledger[i]['amount']}")

    return matches, list(open_bank.values()), list(open_ledger.values())


def _show(row):
    money = f"{row['amount']} {row.get('currency', '')}".rstrip()
    return f"{row.get('unit', 'line')} {row['line']}: {row['date']} {money} {row['reference']}".rstrip()


def _cell(text: str) -> str:
    """Stop a spreadsheet from running a reference as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def write_open(path, bank, ledger):
    """The entries a person still has to look at, ready for a spreadsheet."""
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["side", "line", "date", "amount", "reference", "currency"])
        for side, rows in (("bank", bank), ("ledger", ledger)):
            for r in rows:
                writer.writerow([side, r["line"], r["date"], r["amount"], _cell(r["reference"]),
                                 _cell(r.get("currency", ""))])


def write_matched(path, matches):
    """Which bank entry was settled against which ledger lines, and why."""
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["bank_line", "ledger_line", "date", "amount", "reference", "rule", "currency"])
        for m in matches:
            for r in m["ledger"]:
                writer.writerow([m["bank"]["line"], r["line"], r["date"], r["amount"],
                                 _cell(r["reference"]), m["rule"],
                                 _cell(r.get("currency") or m["bank"].get("currency", ""))])


def _money(text):
    try:
        value = Decimal(text)
    except ArithmeticError:
        raise argparse.ArgumentTypeError(f"not an amount: {text}") from None
    if not value.is_finite():
        raise argparse.ArgumentTypeError(f"not an amount: {text}")
    return value


def annotation(source, row):
    """One warning on the line of the file that holds an open entry."""
    def escape(text, extra=""):
        for old, new in [("%", "%25"), ("\r", "%0D"), ("\n", "%0A")] + [(c, f"%{ord(c):02X}") for c in extra]:
            text = text.replace(old, new)
        return text

    # Only a CSV row is a line of its file; in XML and MT940 the number counts entries.
    line = "" if row.get("unit") == "entry" else f",line={row['line']}"
    money = f"{row['amount']} {row.get('currency') or ''}".strip()
    return f"::warning file={escape(source, ':,')}{line}::open: {escape(money + ' ' + row['reference'])}"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="matchbook", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("bank", help="bank statement: CSV, camt.053 XML or MT940")
    parser.add_argument("ledger", help="ledger CSV")
    parser.add_argument("--days", type=int, default=3, help="allowed date difference")
    parser.add_argument("--decimal", choices=[".", ","], default=".")
    parser.add_argument("--date-format", metavar="PATTERN",
                        help="how CSV dates are written, such as %%d-%%m-%%Y (default: 2026-12-31)")
    parser.add_argument("--date-column", default="date")
    parser.add_argument("--amount-column", default="amount")
    parser.add_argument("--reference-column", default="reference")
    parser.add_argument("--paid-out-column", metavar="HEADER",
                        help="for a CSV with money out and in in two columns instead of one amount")
    parser.add_argument("--paid-in-column", metavar="HEADER")
    parser.add_argument("--currency-column", help="header of the currency column (default: currency)")
    parser.add_argument("--until", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="leave out everything dated after this day, such as at month end")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--github", action="store_true", help="mark open entries in a GitHub Actions run")
    parser.add_argument("--markdown", action="store_true", help="the open entries as a table")
    parser.add_argument("--summary", action="store_true", help="print counts and totals only")
    parser.add_argument("--tolerance", type=_money, default=Decimal(0),
                        help="accept this much difference when the reference matches")
    parser.add_argument("--open-csv", metavar="FILE", help="also write the open entries here")
    parser.add_argument("--matched-csv", metavar="FILE", help="also write the matched pairs here")
    for name, what in (("date-column", "date column"), ("amount-column", "amount column"),
                       ("reference-column", "reference column"), ("date-format", "date pattern")):
        parser.add_argument(f"--bank-{name}", metavar="NAME", help=f"{what} of the bank CSV, if it differs")
    parser.add_argument("--bank-direction-column", metavar="HEADER",
                        help="column of the bank CSV that says debit or credit, when amounts have no minus")
    args = parser.parse_args(argv)
    if not args.tolerance.is_finite() or args.tolerance < 0:
        parser.error("--tolerance must be a positive amount")
    if args.github and (args.json or args.markdown):
        parser.error("--github cannot be combined with --json or --markdown")
    if args.days < 0:
        parser.error("--days cannot be negative")
    if bool(args.paid_out_column) != bool(args.paid_in_column):
        parser.error("--paid-out-column and --paid-in-column go together")
    columns = (args.date_column, args.amount_column, args.reference_column, args.decimal,
               args.date_format, args.currency_column, args.paid_out_column, args.paid_in_column)
    try:
        entries = read(args.ledger, *columns)
        if args.bank_direction_column and (is_xml(args.bank) or is_mt940(args.bank)):
            raise ValueError("--bank-direction-column is only for a CSV bank file")
        if is_xml(args.bank):
            statement = read_camt(args.bank)
            use_text(statement, entries)
        elif is_mt940(args.bank):
            statement = read_mt940(args.bank)
            use_text(statement, entries)
        else:
            statement = read(args.bank, args.bank_date_column or args.date_column,
                             args.bank_amount_column or args.amount_column,
                             args.bank_reference_column or args.reference_column, args.decimal,
                             args.bank_date_format or args.date_format, *columns[5:],
                             direction_column=args.bank_direction_column)
        if args.until:
            # A payment a few days after the cut-off may still settle an entry from before it.
            entries = [r for r in entries if r["date"] <= args.until]
            statement = [r for r in statement if (r["date"] - args.until).days <= args.days]
        matches, bank, ledger = match(statement, entries, args.days, args.tolerance)
        if args.until:
            bank = [r for r in bank if r["date"] <= args.until]
        for flag, target in (("--open-csv", args.open_csv), ("--matched-csv", args.matched_csv)):
            if target and any(os.path.exists(target) and os.path.samefile(target, source)
                              for source in (args.bank, args.ledger)):
                raise ValueError(f"{flag} would overwrite an input file")
        if args.open_csv:
            write_open(args.open_csv, bank, ledger)
        if args.matched_csv:
            write_matched(args.matched_csv, matches)
    except UnicodeError:
        print("matchbook: the file is not UTF-8; in Excel, save it as 'CSV UTF-8'", file=sys.stderr)
        return 2
    except (OSError, ValueError, csv.Error) as error:
        print(f"matchbook: {error}", file=sys.stderr)
        return 2
    if args.github:
        for source, rows in ((args.bank, bank), (args.ledger, ledger)):
            for r in rows:
                print(annotation(source, r))
    if args.json:
        print(json.dumps({"matches": matches, "unmatched_bank": bank,
                          "unmatched_ledger": ledger}, indent=2, default=str))
    elif args.markdown:
        print("| Open in | Line | Date | Amount | Reference |")
        print("|---|---|---|---|---|")
        for side, rows in (("bank", bank), ("ledger", ledger)):
            for r in rows:
                money = " ".join(filter(None, [str(r["amount"]), r.get("currency")]))
                reference = " ".join(r["reference"].split()).replace("|", "\\|")
                print("| " + " | ".join([side, str(r["line"]), str(r["date"]), money, reference]) + " |")
        print()
        print(f"{len(matches)} matched, {len(bank)} open in bank, {len(ledger)} open in ledger")
    else:
        for m in [] if args.summary else matches:
            entries = ", ".join(str(r["line"]) for r in m["ledger"])
            print(f"matched  bank {m['bank']['line']} = ledger {entries}  ({m['rule']})")
        for row in [] if args.summary else bank:
            print(f"open in bank    {_show(row)}")
        for row in [] if args.summary else ledger:
            print(f"open in ledger  {_show(row)}")
        print(f"{len(matches)} matched, {len(bank)} open in bank, {len(ledger)} open in ledger")
        # Euros and dollars do not add up, so each currency has its own totals.
        codes = sorted({r.get("currency", "") for r in bank + ledger} - {""})
        # A file without a currency column is in the one currency the other file names.
        for code in codes if len(codes) > 1 else [None] if bank or ledger else []:
            in_bank = sum(r["amount"] for r in bank if code in (None, r.get("currency")))
            in_ledger = sum(r["amount"] for r in ledger if code in (None, r.get("currency")))
            label = f"open totals {code}" if code else "open totals"
            print(f"{label}: bank {in_bank}, ledger {in_ledger}, "
                  f"difference {in_bank - in_ledger}")
        if len(codes) > 1 and any(not r.get("currency") for r in bank + ledger):
            print("entries without a currency are not in these totals")
    return 1 if bank or ledger else 0


def run():
    """main(), but quiet when the reader of a pipe stops early, as `head` does."""
    # Redirected output on Windows cannot hold every letter that a name can.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        code = main()
        sys.stdout.flush()
        return code
    except BrokenPipeError:
        # Send what is still buffered nowhere, so that exiting stays quiet too.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 141


if __name__ == "__main__":
    sys.exit(run())
