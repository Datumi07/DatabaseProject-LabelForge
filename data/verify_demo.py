"""Identify a team bundle and optionally export only the images and public metadata."""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from data.preparation.validate import validate

MANIFEST = {
    "images.csv": "5debbe7b90592048f324f58154cb4d96208f080325bbbf72c776f7fbd65a84c8",
    "labels.csv": "20e245f726583507070bc7d01bab904cafb200c042bb0251cb8e8d8dc67cf128",
    "private/source.csv": "7c2704165c6d02138a3293aa70040af4cdae696f87e7814a35c356d447cb05a4",
}
VARIANTS = {
    "ordinary": "ce9c056df439ac15fd0eefcdf2f417656f80f4ccbf863fde15090d1611a02ee3",
    "reviewed": "c7bf83dab6ab12dce8188116c0fe92f0fabba2e1c6c96b0e7b4b51218d846ee3",
}
NOTICE = """LabelForge teaching sample
Source: thanhhiepvos, vietnam_traffic_sign
https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/tree/d869116a5f89e9ba2aa36b1c0582a39c310e3d0c/archive
Changes: filtered, cropped and renumbered 400 signs as PNG files.
CC BY-SA 3.0 https://creativecommons.org/licenses/by-sa/3.0/
The class list contains no per-image answers. This subset cannot seed the private demo.
"""


def verify(root, variant=None):
    for path, digest in MANIFEST.items():
        if sha256((root / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Not the expected team file: {path}")
    ref = sha256((root / "private/reference_items.csv").read_bytes()).hexdigest()
    actual = next((k for k, v in VARIANTS.items() if v == ref), None)
    if not actual or (variant and variant != actual):
        raise ValueError("Unexpected reference set")
    validate(root)
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=Path("data/build"))
    parser.add_argument("--variant", choices=VARIANTS)
    parser.add_argument("--public-zip", type=Path)
    args = parser.parse_args()
    print("Verified", verify(args.bundle, args.variant))
    if args.public_zip:
        with ZipFile(args.public_zip, "x") as archive:
            archive.writestr(ZipInfo("NOTICE.txt"), NOTICE)
            for path in ["labels.csv", "images.csv"] + [
                f"images/{i:05}.png" for i in range(1, 401)
            ]:
                archive.writestr(ZipInfo(path), (args.bundle / path).read_bytes())
        print("Public subset SHA-256", sha256(args.public_zip.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
