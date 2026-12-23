"""Combine current design sources into one Markdown document for review."""

import argparse
import re
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://github.com/Datumi07/DatabaseProject-LabelForge/blob/main/"


def read(path):
    return (ROOT / path).read_text(encoding="utf8")


def check_entities(erd, ddl):
    diagrams = dict(re.findall(r"^    (\w+) \{\n(.*?)^    \}", erd, re.M | re.S))
    tables = dict(
        re.findall(r"^CREATE TABLE (\w+) \(\n(.*?)^\) ENGINE", ddl, re.M | re.S)
    )
    if not tables or tables.keys() != diagrams.keys():
        raise ValueError(f"Check table names: {tables.keys() ^ diagrams.keys()}")
    for table, body in tables.items():
        # Virtual markers enforce uniqueness and are omitted from the logical ERD.
        body = "\n".join(
            line for line in body.splitlines() if "GENERATED ALWAYS" not in line
        )
        fields = set(re.findall(r"^    ([a-z]\w*)\s+", body, re.M))
        shown = set(re.findall(r"^        \w+\s+(\w+)", diagrams[table], re.M))
        if fields != shown:
            raise ValueError(f"Check {table} columns: {fields ^ shown}")
    print(f"Matched {len(tables)} tables and their non-generated column names")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    target = parser.parse_args().output
    intro = read("docs/design.md")
    erd = read("docs/erd-and-relational-schema.md")
    ddl = read("database/schema.sql")
    check_entities(erd, ddl)
    readme = read("README.md")
    requirements = readme[
        readme.index("## Functional and Non-Functional Requirements") : readme.index(
            "## Database design"
        )
    ]
    doc = (
        intro.replace("## Design documents", requirements + "## Design documents")
        + "\n"
        + erd
    )
    doc = re.sub(
        r"\]\(([^)]+)\)", lambda m: "](" + urljoin(BASE + "docs/", m[1]) + ")", doc
    )
    doc += "\n## Appendix · Executable MySQL DDL\n\n```sql\n" + ddl.rstrip() + "\n```\n"
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("x", encoding="utf8") as f:
        f.write(doc)


if __name__ == "__main__":
    main()
