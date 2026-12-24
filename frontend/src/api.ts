export const statuses = [
  "UNASSIGNED",
  "VACANT",
  "ASSIGNED",
  "IN_PROGRESS",
  "IN_REVIEW",
  "APPROVED",
] as const;
export type Role = "ANNOTATOR" | "REVIEWER" | "MANAGER";
export type Scope = Dataset & {
  project_role: Role;
};
export type Label = {
  label_id: number;
  label_name: string;
  is_active: boolean;
  project_id: number;
};
export type State = {
  dataset_id: number;
  image_no: number;
  workflow_status: (typeof statuses)[number];
  revision_no: number | null;
  approved_label_id: number | null;
};
export type Task = {
  dataset_id: number;
  image_no: number;
  assignment_id: number;
  label_id: number | null;
  submitted_at: string | null;
};
export type Review = {
  dataset_id: number;
  image_no: number;
  case_no: number;
  case_type: string;
  opened_at: string;
  decision_reason: string | null;
  first_label_id: number;
  second_label_id: number;
  previous_label_id: number | null;
  approved_label_id: number | null;
  resolved_at: string | null;
};
export type View = { labels: Label[] } & (
  | { role: "MANAGER"; rows: State[] }
  | { role: "ANNOTATOR"; rows: Task[]; done: number }
  | { role: "REVIEWER"; rows: Review[] }
);
export const archivedMessage =
  "This dataset is archived. Labeling is disabled. Select an active dataset or ask a manager to restore this one.";
export class HttpError extends Error {
  detail?: string;
  constructor(status: string, detail?: string) {
    super(status);
    this.detail = detail;
  }
}
function explain(detail: unknown, status: number, method: string) {
  if (status === 422 && Array.isArray(detail)) {
    return detail
      .map((e) => {
        if (typeof e?.msg !== "string" || !Array.isArray(e.loc)) return "";
        const field = String(e.loc.at(-1) ?? "Field").replaceAll("_", " ");
        return field + ": " + e.msg;
      })
      .filter(Boolean)
      .join(" ");
  }
  if (status === 404 && detail === "Not Found")
    return "This endpoint is unavailable on the current server.";
  if (status === 403) {
    if (detail === "Expected own live assignment")
      return "You can only submit a task currently assigned to you. Refresh your queue.";
    if (detail === "Annotators cannot review their own submissions")
      return detail + ".";
    if (detail === "Administrator required")
      return "Only an administrator can perform this action.";
    if (detail === "Dataset manager required")
      return "Only a dataset manager can perform this action.";
    return "You do not have permission for this action. Ask a project manager to check your role.";
  }
  if (
    status === 409 &&
    detail === "Duplicate, referenced or conflicting record. Refresh and retry."
  ) {
    return method === "DELETE"
      ? "This record may still be in use. Check linked records before deleting it."
      : "A record may already exist or have changed. Check the name and refresh before retrying.";
  }
  if (
    [404, 409, 413, 422].includes(status) &&
    typeof detail === "string" &&
    detail.length <= 250
  )
    return detail;
}
let token = "";
export const logout = () => {
  token = "";
};
export async function transport(
  path: string,
  signal?: AbortSignal,
  body?: unknown,
  method = body ? "POST" : "GET",
) {
  const auth = token;
  const form = body instanceof URLSearchParams || body instanceof FormData;
  const response = await fetch("/api" + path, {
    method,
    signal,
    redirect: "error",
    cache: "no-store",
    credentials: "omit",
    headers: {
      ...(auth ? { Authorization: "Bearer " + auth } : {}),
      ...(body && !form ? { "Content-Type": "application/json" } : {}),
    },
    body: form ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    if (response.status === 401 && auth && auth === token) {
      logout();
      globalThis.window?.dispatchEvent(new Event("session-expired"));
    }
    const data = await response.json().catch(() => null);
    // Stored procedures return the same 403 for a lost role and a newly archived dataset.
    const dataset = path.match(/^\/datasets\/(\d+)\//);
    if (
      response.status === 403 &&
      dataset &&
      (method !== "GET" || path.endsWith("/tasks")) &&
      auth === token
    ) {
      const current = await request<Dataset>(
        "/datasets/" + dataset[1],
        signal,
      ).catch(() => null);
      if (current?.status === "ARCHIVED")
        throw new HttpError("403", archivedMessage);
    }
    throw new HttpError(
      String(response.status),
      explain(data?.detail, response.status, method),
    );
  }
  return response;
}
export async function request<T>(
  path: string,
  signal?: AbortSignal,
  body?: unknown,
  method = body ? "POST" : "GET",
): Promise<T> {
  const response = await transport(path, signal, body, method);
  return response.status === 204 ? (undefined as T) : response.json();
}
export async function saveLabel(
  project: number,
  id: number,
  name: string,
  active: boolean,
) {
  if (/^[\t\r]/.test(name) || /^[=+@-]/.test(name.trimStart()))
    throw new HttpError(
      "422",
      "Label names cannot start with a tab, carriage return, =, +, - or @.",
    );
  name = name.trim();
  const base = "/projects/" + project + "/labels";
  try {
    await request(
      id ? base + "/" + id : base,
      undefined,
      { label_name: name, is_active: active },
      id ? "PUT" : "POST",
    );
  } catch (error) {
    if (error instanceof HttpError && error.message === "409") {
      // MySQL's generic conflict also covers non-duplicate errors. Check the latest catalog.
      const labels = await request<Label[]>(base).catch(() => []);
      if (
        labels.some(
          (l) =>
            l.label_id !== id &&
            l.label_name.localeCompare(name, "en", {
              sensitivity: "accent",
            }) === 0,
        )
      )
        throw new HttpError(
          "409",
          "A label with this name already exists in this project. Choose a different name.",
        );
    }
    throw error;
  }
}
export async function login(email: string, password: string) {
  const data = await request<{ access_token: string }>(
    "/auth/token",
    undefined,
    new URLSearchParams({ username: email, password }),
  );
  if (!data.access_token) throw Error("Invalid token");
  token = data.access_token;
}
export type Project = {
  project_id: number;
  name: string;
  project_role: Role;
  status: string;
  audit_rate: number;
};
export type Dataset = {
  dataset_id: number;
  project_id: number;
  name: string;
  status: string;
};
export type Account = {
  user_id: number;
  email: string;
  is_admin: boolean;
  is_active: boolean;
};
export async function session(signal: AbortSignal) {
  if (!token) throw new HttpError("401");
  const me = await request<Account>("/auth/me", signal);
  const projects = await request<Project[]>("/projects", signal);
  if (
    projects.some(
      (p) => !["MANAGER", "ANNOTATOR", "REVIEWER"].includes(p.project_role),
    )
  )
    throw Error("Unknown role");
  return { me, projects };
}
export const imagePath = (d: Scope, no: number) =>
  "/datasets/" + d.dataset_id + "/images/" + no;
function exact(row: object, fields: string[]) {
  if (
    Object.keys(row).length !== fields.length ||
    Object.keys(row).some((k) => !fields.includes(k))
  )
    throw Error("Unexpected fields");
}
function valid(n: unknown) {
  return Number.isSafeInteger(n) && Number(n) > 0;
}
export async function loadView(d: Scope, signal: AbortSignal): Promise<View> {
  if (d.status !== "ACTIVE" && d.project_role === "ANNOTATOR")
    throw new HttpError("409", archivedMessage);
  const root = "/datasets/" + d.dataset_id;
  const labels = await request<Label[]>(
    "/projects/" + d.project_id + "/labels",
    signal,
  );
  for (const l of labels) {
    exact(l, ["label_id", "project_id", "label_name", "is_active"]);
    if (l.project_id !== d.project_id || !valid(l.label_id))
      throw Error("Invalid catalog");
  }
  const role = d.project_role;
  const check = (rows: { dataset_id: number; image_no: number }[]) => {
    if (rows.some((r) => r.dataset_id !== d.dataset_id || !valid(r.image_no)))
      throw Error("Wrong image key");
  };
  if (role === "ANNOTATOR") {
    const tasks = await request<Task[]>(root + "/tasks", signal);
    check(tasks);
    for (const row of tasks) {
      exact(row, [
        "dataset_id",
        "image_no",
        "assignment_id",
        "label_id",
        "submitted_at",
      ]);
      if (
        !valid(row.assignment_id) ||
        (row.label_id === null) !== (row.submitted_at === null)
      )
        throw Error("Invalid task");
    }
    const rows = tasks.filter((r) => r.label_id === null);
    return {
      role,
      labels: labels.filter((l) => l.is_active),
      rows,
      done: tasks.length - rows.length,
    };
  }
  if (role === "REVIEWER") {
    const rows = await request<Review[]>(root + "/reviews", signal);
    check(rows);
    return { role, labels, rows: rows.filter((r) => !r.resolved_at) };
  }
  if (role !== "MANAGER") throw Error("Unknown role");
  const rows = await request<State[]>(root + "/images", signal);
  check(rows);
  if (rows.some((r) => !statuses.includes(r.workflow_status)))
    throw Error("Unknown status");
  return { role, labels, rows };
}
export function sendDecision(
  d: Scope,
  view: View,
  index: number,
  label: number,
  reason: string,
) {
  if (d.status !== "ACTIVE") throw new HttpError("409", archivedMessage);
  if (
    view.role !== d.project_role ||
    view.role === "MANAGER" ||
    !view.labels.some((l) => l.label_id === label && l.is_active) ||
    view.rows[index].dataset_id !== d.dataset_id
  )
    throw Error("Invalid decision");
  const path = imagePath(d, view.rows[index].image_no);
  if (view.role === "ANNOTATOR")
    return request(path + "/annotations", undefined, {
      assignment_id: view.rows[index].assignment_id,
      label_id: label,
    });
  if (!reason.trim()) throw Error("Missing reason");
  return request(
    path + "/reviews/" + view.rows[index].case_no + "/resolve",
    undefined,
    { label_id: label, reason: reason.trim() },
  );
}
export function message(error: unknown) {
  const messages: Record<string, string> = {
    "401": "Sign in again.",
    "403": "Your account lacks access.",
    "404": "Record or image unavailable.",
    "409": "Data changed. Refresh before retrying.",
    "413": "PNG exceeds the 10 MiB limit.",
    "422": "Check the submitted fields.",
    "429": "Too many login attempts. Please try again later.",
    "503": "Service temporarily unavailable. Try again later.",
  };
  return error instanceof HttpError
    ? error.detail ||
        messages[error.message] ||
        "Server error. Refresh the workspace."
    : "Could not load data. Check the API connection.";
}

export type Member = {
  user_id: number;
  email: string;
  project_role: string;
  is_active: boolean;
};

export function protectedManager(members: Member[]) {
  const managers = members.filter((m) => m.project_role === "MANAGER");
  const active = managers.filter((m) => m.is_active);
  if (active.length === 1) return active[0].user_id;
  if (managers.length === 1) return managers[0].user_id;
}

// Deactivation applies to every project, even when another project is selected.
export async function checkManagerAccess(userId: number, projectId?: number) {
  const projects = projectId
    ? [{ project_id: projectId, name: "this project" }]
    : await request<Pick<Project, "project_id" | "name">[]>("/admin/projects");
  for (const project of projects) {
    const members = await request<Member[]>(
      "/projects/" + project.project_id + "/members",
    );
    if (protectedManager(members) === userId)
      throw new HttpError(
        "409",
        "Assign another active manager to " +
          project.name +
          " before changing this account.",
      );
  }
}

export async function correctionCandidates(
  d: Scope,
  reviewerId: number,
  signal: AbortSignal,
) {
  if (
    d.project_role !== "REVIEWER" ||
    !valid(reviewerId) ||
    d.status !== "ACTIVE"
  )
    throw new HttpError(
      "403",
      "An active dataset and a reviewer role are required.",
    );
  const path = "/datasets/" + d.dataset_id + "/images?status=APPROVED";
  const [approved, own] = await Promise.all([
    request<State[]>(path, signal),
    request<State[]>(path + "&annotator_id=" + reviewerId, signal),
  ]);
  const excluded = new Set(
    own.filter((r) => r.dataset_id === d.dataset_id).map((r) => r.image_no),
  );
  return approved.filter(
    (r) =>
      r.dataset_id === d.dataset_id &&
      r.workflow_status === "APPROVED" &&
      !excluded.has(r.image_no),
  );
}

export type Period = "day" | "month" | "year";
export type Trend = {
  period: string;
  initial_approvals: number;
  corrections: number;
  cumulative_approvals: number;
  previous_approvals: number | null;
};
export function trendPath(project: number, period: Period) {
  return "/projects/" + project + "/analytics/trends?granularity=" + period;
}
export function listPath(
  base: string,
  query: string,
  sort: string,
  order: "asc" | "desc",
  filters: Record<string, string> = {},
) {
  const params = new URLSearchParams();
  if (query.trim()) params.set("q", query.trim());
  params.set("sort", sort);
  params.set("order", order);
  for (const [key, value] of Object.entries(filters))
    if (value) params.set(key, value);
  return base + "?" + params;
}
