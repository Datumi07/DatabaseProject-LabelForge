import test from "node:test";
import assert from "node:assert/strict";
import { demo, submit, resolve, compare, snapshot } from "../src/model.ts";
test("independent pair, duplicate prevention and dispute", () => {
  const i = demo().rows[1];
  submit(i, 0, 1, false, "today");
  assert.throws(() => submit(i, 0, 2, false, "today"));
  assert.throws(() => submit(i, 2, 2, false, "today"));
  submit(i, 1, 2, false, "today");
  assert.equal(i.open, "Dispute");
  assert.throws(() => resolve(i, 2, " ", "today"));
  resolve(i, 2, "checked", "today");
  assert.equal(i.decision?.revision, 1);
});
test("matching votes auto-approve or route to audit", () => {
  const [i, , j] = demo().rows;
  submit(i, 0, i.sign, false, "today");
  submit(j, 0, j.sign, true, "today");
  assert.equal(i.decision?.label, i.sign);
  assert.equal(j.open, "Audit");
});
test("correction excludes image until resolved and preserves old snapshot", () => {
  const d = demo();
  const i = d.rows[100];
  const a = snapshot(d);
  i.open = "Correction";
  assert.equal(snapshot(d).items[i.no], undefined);
  const old = i.decision!.label;
  resolve(i, (old + 1) % 12, "correction", "today");
  assert.equal(a.items[i.no].label, old);
  assert.equal(
    compare(a, snapshot(d)).find((c) => c.no === i.no)?.kind,
    "Changed",
  );
});
test("same local image numbers are scoped to a dataset", () => {
  const a = demo(),
    b = demo(2, "Other", "Sample", 12);
  assert.equal(a.rows[0].no, b.rows[0].no);
  assert.deepEqual(snapshot(b).items, {});
  assert.equal(
    compare(...([a.versions[0], a.versions[1]] as const)).filter(
      (c) => c.kind === "Added",
    ).length,
    48,
  );
});
import { photoDataset } from "../src/model.ts";
test("photo workspace starts with 400 independent pairs without synthetic votes", () => {
  const d = photoDataset();
  assert.equal(d.rows.length, 400);
  assert.ok(
    d.rows.every(
      (row, index) =>
        row.no === index + 1 &&
        row.votes.length === 2 &&
        row.votes.every((v) => v === null),
    ),
  );
  assert.deepEqual(snapshot(d).items, {});
  const item = d.rows[399];
  submit(item, 0, 2, false, "today");
  submit(item, 1, 3, false, "today");
  resolve(item, 2, "reviewed", "today");
  assert.equal(snapshot(d).items[400].label, 2);
  assert.equal(d.rows[0].votes[0], null);
});
