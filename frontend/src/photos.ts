type Catalog = { version: string; labels: string[]; hashes: string[] };
export let photos: Catalog | undefined;
export async function loadPhotos() {
  if (new URLSearchParams(location.search).get("demo") === "svg") return;
  const res = await fetch("/vn-signs/catalog.json", { cache: "no-store" });
  if (
    res.status === 404 ||
    res.headers.get("content-type")?.includes("text/html")
  )
    return;
  if (!res.ok) throw Error("Cannot load traffic sign catalog");
  const catalog: Catalog = await res.json();
  if (
    !/^[a-f0-9]{16}$/.test(catalog.version) ||
    catalog.hashes.length !== 400 ||
    catalog.labels.length !== 12
  )
    throw Error("Invalid traffic sign catalog");
  photos = catalog;
}
export const fileName = (no: number) =>
  photos
    ? String(no).padStart(5, "0") + ".png"
    : "VN_" + String(no).padStart(4, "0") + ".png";
export const photoUrl = (no: number) =>
  "/vn-signs/" + photos?.version + "/" + fileName(no);
