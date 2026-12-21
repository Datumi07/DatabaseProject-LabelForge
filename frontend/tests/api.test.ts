import test from "node:test";
import assert from "node:assert/strict";
import {
  login,
  logout,
  session,
  loadView,
  sendDecision,
  request,
  transport,
  imagePath,
  statuses,
  type Scope,
} from "../src/api.ts";
import { readFileSync } from "node:fs";
const d: Scope = {
  dataset_id: 7,
  project_id: 3,
  name: "Traffic",
  project_role: "ANNOTATOR",
};
const task = {
  dataset_id: 7,
  image_no: 4,
  assignment_id: 123,
  label_id: null,
  submitted_at: null,
};
const catalog = [
  { label_id: 47, project_id: 3, is_active: true, label_name: "Cấm đỗ xe" },
];
test("reject peer answers, reference flags, revisions and cross-dataset assignments", async (t) => {
  let row: object = task;
  t.mock.method(globalThis, "fetch", async (p: string) =>
    Response.json(p.endsWith("/tasks") ? [row] : catalog),
  );
  for (const k of [
    "groundtruth",
    "reference_item",
    "first_label_id",
    "peer_label",
    "label_revision",
    "source",
    "is_reference",
  ]) {
    row = { ...task, [k]: true };
    await assert.rejects(loadView(d, new AbortController().signal));
  }
  row = { ...task, dataset_id: 8 };
  await assert.rejects(loadView(d, new AbortController().signal));
});
test("annotator submits only assignment and label IDs, skips completed tasks", async (t) => {
  const calls: string[] = [];
  t.mock.method(
    globalThis,
    "fetch",
    async (path: string, options: RequestInit) => {
      calls.push(path);
      if (options.method === "POST") {
        assert.deepEqual(JSON.parse(String(options.body)), {
          assignment_id: 123,
          label_id: 47,
        });
        return new Response(null, { status: 204 });
      }
      return Response.json(
        path.endsWith("/tasks")
          ? [
              task,
              {
                ...task,
                image_no: 5,
                label_id: 47,
                submitted_at: "2026-12-20",
              },
            ]
          : catalog,
      );
    },
  );
  const view = await loadView(d, new AbortController().signal);
  assert.equal(view.rows.length, 1);
  await sendDecision(d, view, 0, 47, "");
  assert.deepEqual(calls, [
    "/api/projects/3/labels",
    "/api/datasets/7/tasks",
    "/api/datasets/7/images/4/annotations",
  ]);
});
test(
  "read-only smoke test against Thang's local seed",
  { skip: !process.env.LF_DEMO_ACCOUNTS },
  async (t) => {
    const accounts = readFileSync(process.env.LF_DEMO_ACCOUNTS!, "utf8");
    const photos = accounts.includes("manager@example.invalid");
    const domain = photos ? "@example.invalid" : "@example.test";
    t.after(logout);
    const port = Number(process.env.LF_DEMO_PORT ?? 5174);
    assert.ok(Number.isInteger(port) && port > 0 && port <= 65535);
    const real = globalThis.fetch;
    t.mock.method(globalThis, "fetch", (path: string, opts: RequestInit) =>
      real("http://127.0.0.1:" + port + path, opts),
    );
    for (const name of [
      "manager",
      "alice",
      "bao",
      "chi",
      "reviewer",
      "admin",
    ]) {
      const email = name + domain;
      const password = accounts
        .split("\n")
        .find((l) => l.includes(email))
        ?.split("`")[3];
      assert.ok(password, "Missing local credentials for " + email);
      await login(email, password);
      const signal = new AbortController().signal;
      const { me, projects } = await session(signal);
      assert.equal(me.email, email);
      if (me.is_admin) {
        assert.ok((await request<unknown[]>("/audit")).length);
        logout();
        continue;
      }
      const datasets = (
        await request<Scope[]>(
          "/projects/" + projects[0].project_id + "/datasets",
        )
      ).map((d) => ({ ...d, project_role: projects[0].project_role }));
      assert.equal(datasets.length, photos ? 1 : 2);
      const [d, other] = datasets;
      const view = await loadView(d, signal);
      const expectedRole =
        name === "manager"
          ? "MANAGER"
          : name === "reviewer"
            ? "REVIEWER"
            : "ANNOTATOR";
      assert.equal(view.role, expectedRole);
      t.diagnostic(name + " " + view.role + " " + view.rows.length);
      if (view.role === "MANAGER") {
        assert.deepEqual(
          new Set(view.rows.map((r) => r.workflow_status)),
          new Set(statuses.filter((s) => !photos || s !== "UNASSIGNED")),
        );
        assert.equal(view.rows.length, photos ? 400 : 10);
        assert.equal(view.labels.length, photos ? 12 : 3);
        if (!photos)
          assert.equal((await loadView(other, signal)).rows.length, 2);
        if (photos) {
          assert.equal(new Set(view.rows.map((r) => r.image_no)).size, 400);
          for (let i = 0; i < view.rows.length; i += 5) {
            await Promise.all(
              view.rows.slice(i, i + 5).map(async (row) => {
                const response = await transport(
                  imagePath(d, row.image_no) + "/content",
                );
                assert.equal(response.headers.get("content-type"), "image/png");
                const png = new Uint8Array(await response.arrayBuffer());
                assert.deepEqual(
                  [...png.slice(0, 8)],
                  [137, 80, 78, 71, 13, 10, 26, 10],
                );
              }),
            );
          }
        }
        const root = "/datasets/" + d.dataset_id + "/versions";
        const changes = await request<{ kind: string; image_no: number }[]>(
          root + "/compare?before=1&after=2",
        );
        assert.ok(
          changes.some((c) => c.kind === "CHANGED") &&
            changes.some((c) => c.kind === "ADDED"),
        );
        if (photos) {
          assert.deepEqual(changes.map((c) => c.kind).sort(), [
            "ADDED",
            "CHANGED",
            "REMOVED",
          ]);
          assert.equal(new Set(changes.map((c) => c.image_no)).size, 3);
        }
        assert.ok((await (await transport(root + "/1/csv")).blob()).size > 0);
        await request(root);
        await request("/projects/" + d.project_id + "/analytics");
        await request("/datasets/" + d.dataset_id + "/reviews?open_only=false");
      }
      if (view.role === "ANNOTATOR") {
        assert.ok(view.rows.every((r) => r.label_id === null));
        for (const resource of ["references", "images", "reviews"]) {
          await assert.rejects(
            request("/datasets/" + d.dataset_id + "/" + resource),
            { message: "403" },
          );
        }
      }
      if (view.role === "REVIEWER") assert.ok(view.rows.length > 0);
      if (view.rows.length)
        assert.equal(
          (
            await transport(imagePath(d, view.rows[0].image_no) + "/content")
          ).headers.get("content-type"),
          "image/png",
        );
      logout();
    }
  },
);

test("manager status stays in step with ImageWorkflow even during correction", async (t) => {
  const rows = statuses.map((workflow_status, i) => ({
    dataset_id: 7,
    image_no: i + 1,
    workflow_status,
    approved_label_id: workflow_status === "IN_REVIEW" ? 47 : null,
    revision_no: workflow_status === "IN_REVIEW" ? 1 : null,
  }));
  t.mock.method(globalThis, "fetch", async (path: string) =>
    Response.json(path.endsWith("/labels") ? catalog : rows),
  );
  const view = await loadView(
    { ...d, project_role: "MANAGER" },
    new AbortController().signal,
  );
  assert.ok(view.role === "MANAGER");
  assert.deepEqual(view.rows, rows);
});
test("review decisions use both image and case numbers and keep the actor server-side", async (t) => {
  const reviewer = { ...d, project_role: "REVIEWER" as const };
  const review = {
    dataset_id: 7,
    image_no: 4,
    case_no: 8,
    case_type: "CORRECTION",
    first_label_id: 47,
    second_label_id: 15,
    previous_label_id: 15,
    resolved_at: null,
  };
  const sent: string[] = [];
  t.mock.method(
    globalThis,
    "fetch",
    async (path: string, options: RequestInit) => {
      if (options.method === "POST") {
        sent.push(path);
        assert.deepEqual(JSON.parse(String(options.body)), {
          label_id: 47,
          reason: "Checked",
        });
        return new Response(null, { status: 204 });
      }
      return Response.json(
        path.endsWith("/labels")
          ? catalog
          : [review, { ...review, case_no: 7, resolved_at: "2026-12-01" }],
      );
    },
  );
  const view = await loadView(reviewer, new AbortController().signal);
  assert.equal(view.rows.length, 1);
  assert.throws(() => sendDecision(reviewer, view, 0, 47, " "));
  assert.throws(() =>
    sendDecision({ ...reviewer, dataset_id: 9 }, view, 0, 47, "Checked"),
  );
  await sendDecision(reviewer, view, 0, 47, " Checked ");
  assert.deepEqual(sent, ["/api/datasets/7/images/4/reviews/8/resolve"]);
});
test("catalog edits send PUT and deletion sends DELETE without a body", async (t) => {
  const calls: RequestInit[] = [];
  t.mock.method(globalThis, "fetch", async (_: string, opts: RequestInit) => {
    calls.push(opts);
    return new Response(null, { status: 204 });
  });
  await request(
    "/datasets/7",
    undefined,
    { name: "Signs", status: "ARCHIVED" },
    "PUT",
  );
  await request("/datasets/7", undefined, undefined, "DELETE");
  assert.deepEqual(
    calls.map((c) => c.method),
    ["PUT", "DELETE"],
  );
  assert.equal(calls[1].body, undefined);
});
