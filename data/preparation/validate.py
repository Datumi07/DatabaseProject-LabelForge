"""Check a fresh LabelForge import bundle before loading MySQL."""
import csv
import hashlib
import sys
from pathlib import Path
from PIL import Image


def rows(path, header):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        if next(reader, []) != header.split():
            raise ValueError(f"Unexpected columns: {path}")
        yield from reader


def validate(root):
    labels, names, projects = set(), set(), set()
    for key, project, name, active in rows(root/"labels.csv", "label_id project_id label_name is_active"):
        if (int(key) <= 0 or int(project) <= 0 or int(key) in labels or active != "1"
                or not name.strip() or len(name) > 128 or name.casefold() in names):
            raise ValueError(f"Invalid label {key}")
        labels.add(int(key))
        names.add(name.casefold())
        projects.add(int(project))
    images, hashes, refs = set(), set(), set()
    for d, n, rel, digest in rows(root/"images.csv", "dataset_id image_no file_path file_sha256"):
        key = int(d), int(n)
        if min(key) <= 0 or key in images or rel != f"images/{int(n):05}.png":
            raise ValueError(f"Invalid image key/path {key}")
        path = root/rel
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest or digest in hashes:
            raise ValueError(f"Changed or duplicate image {rel}")
        with Image.open(path) as im:
            im.verify()
        images.add(key)
        hashes.add(digest)
    if len(projects) != 1 or len({d for d, n in images}) != 1:
        raise ValueError("Expected one nonempty project and dataset")
    for d, n, label in rows(root/"private/reference_items.csv", "dataset_id image_no verified_label_id"):
        key = int(d), int(n)
        if key not in images or int(label) not in labels or key in refs:
            raise ValueError(f"Invalid reference {key}")
        refs.add(key)
    print(f"OK: {len(images)} images, {len(labels)} labels, {len(refs)} references")
    if not refs:
        print("No references yet. Review crops before testing reference accuracy.")


if __name__ == "__main__":
    validate(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]/"build")
