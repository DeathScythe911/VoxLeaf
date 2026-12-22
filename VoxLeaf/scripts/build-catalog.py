"""Build the local index from https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv"""

import csv, gzip, sys, re
from pathlib import Path


def clean(x):
    return " ".join(x.split())


def author(s):
    s = re.sub(r", [0-9?].*", "", s.split(";")[0])
    return clean(" ".join(reversed(s.split(", ", 1))))


if __name__ == "__main__":
    count = 0
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as src, gzip.open(
        Path(__file__).resolve().parents[1] / "static" / "gutenberg.tsv.gz",
        "wt",
        encoding="utf8",
        compresslevel=6,
    ) as out:
        for r in csv.DictReader(src):
            if r["Type"] != "Text" or not r["Text#"].isdigit() or not r["Title"]:
                continue
            tags = ", ".join(
                t.strip()[10:]
                for t in r["Bookshelves"].split(";")
                if t.strip().startswith("Category: ")
            )
            fields = [
                r["Text#"],
                clean(r["Title"])[:175],
                author(r["Authors"])[:80],
                clean(r["Language"])[:10],
                clean(tags or r["Subjects"])[:95],
                r["Issued"],
            ]
            out.write("\t".join(fields) + "\n")
            count += 1
    print(count)
