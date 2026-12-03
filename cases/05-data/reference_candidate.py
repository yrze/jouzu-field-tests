"""Scripted candidate written by the mock through the Jouzu write tool."""
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

SIZES = {"JPY": 0, "USD": 2, "EUR": 2}
FIELDS = ("id", "date", "merchant", "posted_currency", "posted_amount",
          "original_currency", "original_amount", "installment")
groups, rejected = defaultdict(list), []
for path in (Path("export_a.csv"), Path("export_b.csv")):
    with path.open(newline="") as f:
        for index, row in enumerate(csv.DictReader(f), 2):
            source = f"{path.name}:{index}"
            try:
                date.fromisoformat(row["date"])
            except ValueError:
                rejected.append((source, row["id"], "invalid_date"))
                continue
            currency = row["posted_currency"]
            if currency not in SIZES:
                rejected.append((source, row["id"], "invalid_currency"))
                continue
            if row["posted_amount"] == "":
                rejected.append((source, row["id"], "missing_posted_amount"))
                continue
            try:
                minor = Decimal(row["posted_amount"]).scaleb(SIZES[currency])
                if not minor.is_finite() or minor != minor.to_integral_value():
                    raise InvalidOperation
            except InvalidOperation:
                rejected.append((source, row["id"], "invalid_minor_precision"))
                continue
            groups[row["id"]].append((tuple(row[name] for name in FIELDS),
                                       int(minor), source))
ledger = []
for key, rows in groups.items():
    if len({r[0] for r in rows}) != 1:
        rejected.extend((r[2], key, "conflicting_duplicate") for r in rows)
        continue
    (id_, day, merchant, curr, _, oc, oa, installment), minor, _ = rows[0]
    ledger.append((day, id_, merchant, curr, minor, oc, oa, installment,
                   ";".join(r[2] for r in rows)))
ledger.sort(key=lambda row: row[:2])
monthly = defaultdict(lambda: [0, 0])
for day, _, _, currency, minor, *_ in ledger:
    totals = monthly[(day[:7], currency)]
    totals[0] += 1
    totals[1] += minor

def write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)

write("ledger.csv", ("date", "id", "merchant", "posted_currency", "posted_minor",
                     "original_currency", "original_amount", "installment", "source_rows"), ledger)
write("monthly.csv", ("month", "posted_currency", "transaction_count", "net_minor"),
      ((*key, *value) for key, value in sorted(monthly.items())))
write("quarantine.csv", ("source_row", "id", "reason"),
      sorted(rejected, key=lambda row: (row[0].split(":")[0], int(row[0].split(":")[1]))))
