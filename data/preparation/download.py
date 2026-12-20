"""Download the pinned Vietnam Traffic Sign archive. Safe to resume."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
import random
import time
import shutil
from PIL import Image

REV = "d869116a5f89e9ba2aa36b1c0582a39c310e3d0c"
URL = f"https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/resolve/{REV}/archive/"
ROOT = Path(__file__).resolve().parents[1]


def fetch(name):
    path = ROOT / "raw" / name
    # Empty YOLO files are valid for images with no annotated objects.
    is_label = name.startswith("labels/") and name.endswith(".txt")
    if path.is_file() and (path.stat().st_size or is_label):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    for attempt in range(5):
        try:
            with urlopen(URL + name, timeout=60) as response, tmp.open("wb") as out:
                shutil.copyfileobj(response, out)
                length = response.headers.get("Content-Length")
                if length and out.tell() != int(length):
                    raise OSError("Incomplete response")
            if name.endswith(".jpg"):
                with Image.open(tmp) as image:
                    image.load()
            else:
                text = tmp.read_text(encoding="utf-8-sig")
                if text.lstrip().startswith("<") or (not is_label and not text.strip()):
                    raise ValueError("Unexpected response")
            tmp.replace(path)
            return
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            if attempt == 4:
                raise RuntimeError(f"Failed to download {name}. Rerun to resume.") from exc
            delay = 2 ** attempt
            if isinstance(exc, HTTPError) and exc.code == 429:
                delay = max(60, int(exc.headers.get("Retry-After", 60)))
            time.sleep(delay + random.random())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int, default=40)
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    if not 1 <= args.count <= 3216 or not 1 <= args.workers <= 8:
        p.error("count must be 1..3216 and workers 1..8")
    ids = list(range(1, 3217))
    random.Random(3030).shuffle(ids)
    names = ["classes.txt", "classes_vie.txt", "classes_en.txt"]
    for i in ids[:args.count]:
        names.extend([f"labels/{i:04}.txt", f"images/{i:04}.jpg"])
    with ThreadPoolExecutor(args.workers) as pool:
        for i, _ in enumerate(pool.map(fetch, names), 1):
            if i % 50 == 0 or i == len(names):
                print(f"{i}/{len(names)} files ready", flush=True)


if __name__ == "__main__":
    main()
