export const labels = [
  "No entry",
  "No parking",
  "Speed limit 50",
  "Turn right",
  "Stop",
  "No stopping",
  "Speed limit 30",
  "Go straight",
  "Turn left",
  "Speed limit 60",
  "Speed limit 80",
  "Speed limit 40",
];
export const people = ["Khánh", "Minh", "Thắng", "Tú"];
export function photoDataset(): Dataset {
  return {
    id: 1,
    project: "Vietnam Traffic Signs",
    name: "Vietnam · 400 photos",
    rows: Array.from({ length: 400 }, (_, index) => ({
      no: index + 1,
      sign: -1,
      pair: [0, 1],
      votes: [null, null],
      caseNo: 0,
    })),
    versions: [],
    history: [
      "Manager · Assigned all 400 images to Khánh & Minh",
      "Manager · Imported 400 cropped photos",
    ],
  };
}
export type Decision = { label: number; revision: number };
export type Release = { no: number; items: Record<number, Decision> };
export type Item = {
  no: number;
  sign: number;
  pair: number[];
  votes: (number | null)[];
  decision?: Decision;
  open?: "Dispute" | "Correction" | "Audit";
  caseNo: number;
  day?: string;
};
export type Dataset = {
  id: number;
  project: string;
  name: string;
  rows: Item[];
  versions: Release[];
  history: string[];
};
export function status(i: Item) {
  return i.open
    ? "In review"
    : i.decision
      ? "Approved"
      : i.pair.length
        ? "Assigned"
        : "Unassigned";
}
export function submit(
  i: Item,
  actor: number,
  label: number,
  audit: boolean,
  day: string,
) {
  const slot = i.pair.indexOf(actor);
  if (slot < 0 || i.votes[slot] !== null || !labels[label])
    throw Error("Invalid submission");
  i.votes[slot] = label;
  if (i.votes.includes(null)) return;
  if (i.votes[0] !== i.votes[1] || audit) {
    i.open = i.votes[0] !== i.votes[1] ? "Dispute" : "Audit";
    i.caseNo++;
  } else {
    i.decision = { label, revision: 1 };
    i.day = day;
  }
}
export function resolve(i: Item, label: number, reason: string, day: string) {
  if (!i.open || !labels[label] || !reason.trim())
    throw Error("Invalid decision");
  i.decision = { label, revision: (i.decision?.revision ?? 0) + 1 };
  i.day = day;
  delete i.open;
}
export function snapshot(d: Dataset): Release {
  const items: Release["items"] = {};
  for (const i of d.rows)
    if (!i.open && i.decision) items[i.no] = { ...i.decision };
  return { no: d.versions.length + 1, items };
}
export function compare(a: Release, b: Release) {
  return [...new Set([...Object.keys(a.items), ...Object.keys(b.items)])]
    .map(Number)
    .sort((x, y) => x - y)
    .map((no) => {
      const before = a.items[no],
        after = b.items[no];
      const kind = !before
        ? "Added"
        : !after
          ? "Removed"
          : before.label !== after.label
            ? "Changed"
            : before.revision !== after.revision
              ? "Revised"
              : "Unchanged";
      return { no, before, after, kind };
    });
}
export function dateKey(offset = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  return d.toLocaleDateString("en-CA");
}
export function demo(
  id = 1,
  project = "Vietnam Traffic Signs",
  name = "Road signs · VN",
  count = 400,
): Dataset {
  const d: Dataset = { id, project, name, rows: [], versions: [], history: [] };
  for (let no = 1; no <= count; no++) {
    const sign = (no - 1) % labels.length;
    const i: Item = { no, sign, pair: [], votes: [], caseNo: 0 };
    d.rows.push(i);
    if (id !== 1 || no > 368) continue;
    i.pair = [0, 1];
    i.votes = [null, null];
    if (no <= 64) {
      if (no % 2) i.votes[1] = sign;
      continue;
    }
    i.votes = [sign, no <= 88 || no % 10 === 0 ? (sign + 1) % 12 : sign];
    if (no <= 88) {
      i.open = "Dispute";
      i.caseNo = 1;
      continue;
    }
    i.decision = { label: sign, revision: 1 };
    i.day = dateKey(-Math.floor(Math.sqrt((368 - no) / 1.45)));
    if (i.votes[0] !== i.votes[1]) i.caseNo = 1;
  }
  if (id === 1) {
    const first = snapshot(d);
    for (const row of d.rows) {
      if (row.no > 320) delete first.items[row.no];
      else if (row.decision && row.no % 17 === 0) {
        first.items[row.no].label = (row.sign + 1) % 12;
        row.decision.revision++;
        row.caseNo++;
      }
    }
    d.versions.push(first);
    d.versions.push(snapshot(d));
    d.history = [
      "Manager · Published v2 · 280 images",
      "Manager · Published v1 · 232 images",
      "Manager · Imported 400 demo images",
    ];
  }
  return d;
}
