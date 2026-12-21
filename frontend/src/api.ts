export const statuses = [
  "UNASSIGNED",
  "VACANT",
  "ASSIGNED",
  "IN_PROGRESS",
  "IN_REVIEW",
  "APPROVED",
] as const;
export type Role = "ANNOTATOR" | "REVIEWER" | "MANAGER";
export type Scope = {
  dataset_id: number;
  project_id: number;
  name: string;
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
export class HttpError extends Error {}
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
    throw new HttpError(String(response.status));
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
  };
  return error instanceof HttpError
    ? (messages[error.message] ?? "Server error. Refresh the workspace.")
    : "Could not load data. Check the API connection.";
}
