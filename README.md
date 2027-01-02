# Matchbook

Match bank statement lines to ledger entries from a CSV or camt.053 bank statement, and leave anything doubtful open for a person.

**Why I built it:** Reconciling by hand is slow, and a tool that guesses is worse than no tool.

At month end, `--until 2027-01-31` reports what was open then. A payment shortly after that day still settles an earlier entry.
