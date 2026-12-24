"""Read the pantry file: one food per row, a name and a use-by date that may be empty."""
import csv
import datetime


def read(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            day = row["use_by"].strip()
            rows.append((row["name"].strip(), datetime.date.fromisoformat(day) if day else None))
    return rows
