import { test } from "node:test";
import assert from "node:assert/strict";
import { listPath, trendPath, message, HttpError } from "../src/api.ts";

test("Vietnamese label search preserves accents and encodes query delimiters", () => {
  const url = new URL(
    listPath("/projects/1/labels", " Cấm & đỗ + ", "label_name", "asc"),
    "http://localhost",
  );
  assert.deepEqual(Object.fromEntries(url.searchParams), {
    q: "Cấm & đỗ +",
    sort: "label_name",
    order: "asc",
  });
});
test("image and review searches retain active backend filters", () => {
  assert.equal(
    listPath("/datasets/2/images", "12", "image_no", "desc", {
      status: "APPROVED",
      annotator_id: "7",
    }),
    "/datasets/2/images?q=12&sort=image_no&order=desc&status=APPROVED&annotator_id=7",
  );
  assert.equal(
    listPath("/datasets/5/reviews", " ", "opened_at", "asc", {
      open_only: "false",
      status: "",
    }),
    "/datasets/5/reviews?sort=opened_at&order=asc&open_only=false",
  );
});
test("each approval interval uses the selected project", () => {
  for (const interval of ["day", "month", "year"] as const)
    assert.equal(
      trendPath(7, interval),
      "/projects/7/analytics/trends?granularity=" + interval,
    );
});
test("login throttling gives a specific retry message", () => {
  assert.match(message(new HttpError("429")), /Too many login attempts/);
});
