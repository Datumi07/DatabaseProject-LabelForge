"""Expose only checked PNGs, class catalog and public metadata to the local demo."""
import csv
import hashlib
import json
import shutil
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
BUILD = FRONTEND.parent / "data" / "build"
PUBLIC = FRONTEND / "public" / "vn-signs"


def read(name):
    with (BUILD / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    images = sorted(read("images.csv"), key=lambda row: int(row["image_no"]))
    labels = [r["label_name"] for r in read("labels.csv") if r["is_active"] == "1"]
    if len(images) != 400 or len(labels) != 12 or len(set(labels)) != 12:
        raise ValueError("Expected 400 images and 12 active classes")
    hashes = []
    for no, row in enumerate(images, 1):
        name = f"images/{no:05}.png"
        if row["file_path"] != name or int(row["image_no"]) != no or row["dataset_id"] != "1":
            raise ValueError(f"Unexpected image key or path at {no}")
        digest = hashlib.sha256((BUILD / name).read_bytes()).hexdigest()
        if digest != row["file_sha256"] or digest in hashes:
            raise ValueError(f"Duplicate or changed file at {no}")
        hashes.append(digest)

    version = hashlib.sha256(json.dumps([labels, hashes]).encode()).hexdigest()[:16]
    target = PUBLIC / version
    target.mkdir(parents=True, exist_ok=True)
    for row in images:
        source = BUILD / row["file_path"]
        shutil.copyfile(source, target / source.name)
    manifest = {"version": version, "labels": labels, "hashes": hashes}
    (PUBLIC / "catalog.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (PUBLIC / "LICENSE.txt").write_text(
        "Vietnam Traffic Sign by thanhhiepvos\n"
        "https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/tree/"
        "d869116a5f89e9ba2aa36b1c0582a39c310e3d0c/archive\n"
        "Cropped, filtered, renumbered and converted to PNG for LabelForge.\n"
        "Images and adaptations licensed under CC BY-SA 3.0.\n"
        "https://creativecommons.org/licenses/by-sa/3.0/\n", encoding="utf-8")
    print(f"Synced {len(images)} PNGs and {len(labels)} labels to {target}")


if __name__ == "__main__":
    main()
