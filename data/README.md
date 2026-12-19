# Vietnam traffic signs for LabelForge

Traffic sign images are optional demo data. The [release tests](../README.md#run-the-release-tests) create their own records and use synthetic checksums. The repository contains no automated dataset download, preparation or import tools.

## Using an existing demo bundle

If you already have cropped PNGs and CSVs from an earlier demo, keep the original bundle intact. Treat its image and label numbers as local references when loading records into the [MySQL schema](../database/schema.sql).

1. Create the project and dataset. Match the names in `labels.csv` to labels in that project and record the corresponding database IDs.
2. Check each file in `images.csv` against its SHA-256 digest. Resolve the path relative to the bundle root and convert the hexadecimal digest with `UNHEX()` for storage in `Image.file_sha256`.
3. Omit `image_no` when inserting each image. Read the allocated number in the same transaction and retain the mapping from bundle numbers to committed image keys. Follow the [local number allocation protocol](../docs/erd-and-relational-schema.md#local-number-allocation).
4. Before assigning work, use the image and label mappings to register verified answers from `private/reference_items.csv` in `ReferenceItem`. Keep review sheets and source labels private. Annotators submit their own answers independently.

## Source and reuse

[Vietnam Traffic Sign by thanhhiepvos](https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/tree/d869116a5f89e9ba2aa36b1c0582a39c310e3d0c/archive)
is marked [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
Changes include bounding-box cropping, filtering, renumbering and PNG conversion.
Retain attribution, source, license and modification notes when sharing adapted images under the same license. Generated files stay local by default.
