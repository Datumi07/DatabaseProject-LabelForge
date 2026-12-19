"""Build a new, immutable import directory from a local YOLO archive."""
import argparse
import csv
import hashlib
import math
import random
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw
from download import ROOT


def write(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow(fields.split())
        table.writerows(rows)


def candidates(raw, labels, minimum, counts):
    seen = set()
    for path in sorted((raw / "images").glob("*.jpg")):
        source = raw / "labels" / (path.stem + ".txt")
        with Image.open(path) as photo:
            w, h = photo.size
            for line, row in enumerate(source.read_text(encoding="utf-8-sig").splitlines(), 1):
                if not row.strip():
                    continue
                c, *box = row.split()
                c = int(c)
                x, y, a, b = map(float, box)
                if not (0 <= c < len(labels) and 0 <= x <= 1 and 0 <= y <= 1
                        and 0 < a <= 1 and 0 < b <= 1):
                    raise ValueError(f"Invalid YOLO row at {source}:{line}")
                left = max(0, round(w * (x - a/2)))
                top = max(0, round(h * (y - b/2)))
                right = min(w, round(w * (x + a/2)))
                bottom = min(h, round(h * (y + b/2)))
                if min(right-left, bottom-top) < minimum:
                    counts["small"] += 1
                    continue
                crop = photo.crop((left, top, right, bottom)).convert("RGB")
                key = hashlib.sha256(str(crop.size).encode() + crop.tobytes()).digest()
                if key in seen:
                    counts["duplicate"] += 1
                    continue
                seen.add(key)
                yield c, path.name, line, crop


def build(args, dest):
    names = (args.raw / "classes_vie.txt").read_text(encoding="utf-8-sig").splitlines()
    names = [s.strip() for s in names]
    if not all(names) or len(set(names)) != len(names):
        raise ValueError("Check class names")
    groups = defaultdict(list)
    counts = Counter()
    for c, file, line, crop in candidates(args.raw, names, args.min_side, counts):
        groups[c].append((file, line, crop))
    if not groups:
        raise ValueError("No usable crops. Download more photos or check --min-side.")
    # Keep both parking signs in the demo if available.
    preferred = {"Cấm đỗ xe", "Cấm dừng và đỗ xe"}
    ranked = sorted(groups, key=lambda c: (names[c] not in preferred, -len(groups[c]), c))
    chosen = ranked[:min(args.classes, args.limit)]
    rng = random.Random(3030)
    for c in chosen:
        rng.shuffle(groups[c])
    selected = []
    for i in range(max(len(groups[c]) for c in chosen)):
        selected.extend((c, *groups[c][i]) for c in chosen if i < len(groups[c]))
        if len(selected) >= args.limit:
            break
    selected = selected[:args.limit]
    rng.shuffle(selected)
    private = dest / "private"
    private.mkdir()
    (dest / "images").mkdir()
    images, truth = [], []
    for n, (c, file, line, crop) in enumerate(selected, 1):
        rel = f"images/{n:05}.png"
        crop.save(dest / rel)
        digest = hashlib.sha256((dest / rel).read_bytes()).hexdigest()
        images.append((args.dataset, n, rel, digest))
        truth.append((args.dataset, n, c+1, names[c], file, line))
        if (n-1) % 50 == 0:
            sheet = Image.new("RGB", (800, 10*96), "white")
            draw = ImageDraw.Draw(sheet)
        thumb = crop.resize((max(1, round(crop.width*72/max(crop.size))),
                             max(1, round(crop.height*72/max(crop.size)))))
        x, y = ((n-1)%5)*160, ((n-1)%50//5)*96
        sheet.paste(thumb, (x+80-thumb.width//2, y))
        draw.text((x+60, y+74), str(n), fill="black")
        if n % 50 == 0 or n == len(selected):
            sheet.save(private / f"review_{math.ceil(n/50):02}.jpg", quality=95)
    write(dest/"images.csv", "dataset_id image_no file_path file_sha256", images)
    write(dest/"labels.csv", "label_id project_id label_name is_active",
          [(c+1, args.project, names[c], 1) for c in sorted(chosen)])
    write(private/"source.csv", "dataset_id image_no proposed_label_id label_name file box_line", truth)
    write(private/"reference_items.csv", "dataset_id image_no verified_label_id", [])
    used = Counter(row[2] for row in truth)
    write(private/"counts.csv", "label_name usable selected",
          [(names[c], len(groups[c]), used[c+1]) for c in ranked])
    print(f"{len(images)} crops, {len(chosen)} classes, skipped: {dict(counts)}")
    if len(images) < args.limit:
        print("Below target. Check counts.csv before importing.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=ROOT/"raw")
    p.add_argument("--out", type=Path, default=ROOT/"build")
    for flag, default in [("limit", 400), ("classes", 12), ("min-side", 24),
                          ("dataset", 1), ("project", 1)]:
        p.add_argument("--"+flag, type=int, default=default)
    args = p.parse_args()
    if min(args.limit, args.classes, args.min_side, args.dataset, args.project) < 1:
        p.error("Numeric arguments must be positive")
    if args.out.exists():
        p.error("Use a fresh --out directory to preserve previous IDs and reviews")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp)/"output"
        stage.mkdir()
        build(args, stage)
        stage.rename(args.out)
