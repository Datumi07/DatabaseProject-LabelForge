# Vietnam traffic signs for LabelForge

Run from the repository root with Python 3.10+ in a virtual environment.
The scripts produce CSVs for the [relational schema](../docs/erd-and-relational-schema.md).
They do not write to MySQL.

## Quick check

```sh
python -m pip install -r data/requirements.txt
python data/download.py --count 16
python data/prepare.py --out data/preview
python data/validate.py data/preview
```

## Prepare the demo

```sh
python data/download.py --count 600
python data/prepare.py --project 1 --dataset 1 --classes 12 --limit 400 --min-side 24
python data/validate.py
```

The downloader uses a fixed shuffled order. Count is the total sample size, including previously cached pairs. Rerun to resume. Use --workers 2 if rate limited. For all 3,216 photos use --count 3216. The full archive is about 794 MB. Wait for the download to finish before building.

Preparation uses **all** JPEGs in data/raw. Each YOLO box becomes one RGB PNG. The script clips boxes at image edges, skips tiny crops and removes exact pixel duplicates. It prioritizes the two parking restrictions if available, then classes with the most usable crops. Round-robin selection limits class imbalance. The requested count is a ceiling. Check private/counts.csv for actual totals. Blur and near duplicates need visual review.

The default output is data/build. To try another sample, use a fresh directory, e.g. --out data/build2, then run python data/validate.py data/build2. IDs may shift if inputs change. Never replace a previously imported bundle or reuse an image key for different bytes.

## Review and import

1. Check private/review_*.jpg by image number. Compare with private/source.csv (source JPEG and 1-based box line). Skip ambiguous signs for reference use. Source labels are suggestions.
2. Enter verified rows in private/reference_items.csv using dataset_id,image_no,verified_label_id. Use IDs from labels.csv. Leave unverified images out. Aim for about 10% reviewed. Run validation again. Empty references are allowed for a smoke test.
3. Use a fresh demo database. Create Project and Dataset first, matching the supplied IDs. Load labels.csv into Label, images.csv into Image, then private/reference_items.csv into ReferenceItem before assignment. Use UTF-8, skip headers and convert file_sha256 with UNHEX() for BINARY(32). Resolve paths relative to the bundle root. Image status is derived.
4. Label IDs are source class indices plus one and may have gaps. They are global. For existing databases map names to project-specific Label IDs and remap references before loading. Validate project ownership in MySQL.
5. Serve only authorized image files. Keep raw, CSVs and private/ outside the static web root. Never use source.csv to prefill Annotation or LabelRevision. Review sheets and IDs are for the manager.

## Source and reuse

[Vietnam Traffic Sign by thanhhiepvos](https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/tree/d869116a5f89e9ba2aa36b1c0582a39c310e3d0c/archive)
is marked [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
Changes include bounding-box cropping, filtering, renumbering and PNG conversion.
Retain attribution, source, license and modification notes when sharing adapted images under the same license. Generated files stay local by default.

For another compatible source use --raw data/other with classes_vie.txt (one name per zero-based class), images/*.jpg and labels/<same-stem>.txt (class cx cy width height, normalized). Check the source license and class order first. Build separate bundles for different catalogs.
