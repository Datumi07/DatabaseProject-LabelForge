import { useList } from "./ListTools";
import { useState } from "react";
import { Plus, Pencil, Trash2 } from "lucide-react";
import {
  request,
  checkManagerAccess,
  protectedManager,
  saveLabel,
  HttpError,
  type Dataset,
  type Project,
  type Label,
  type Account,
} from "./api";
import {
  Badge,
  Table,
  Modal,
  SearchBox,
  Pending,
  useAction,
  useGet,
  Paged,
  stamp,
  human,
  type Member,
} from "./ui";
type Entry = { id: number; name: string; active: boolean; rate?: number };
export function Catalog({
  kind,
  pid,
  refresh,
  open,
}: {
  kind: string;
  pid: number;
  refresh: () => void;
  open: (id: number) => void;
}) {
  const [editing, edit] = useState<Entry>(),
    [deleting, remove] = useState<Entry>();
  const { busy, error, run, clearError } = useAction();
  const projectsPage = kind === "Projects",
    isLabel = kind === "Labels";
  const noun = kind.slice(0, -1).toLowerCase();
  const base = projectsPage
    ? "/projects"
    : "/projects/" + pid + "/" + kind.toLowerCase();

  const list = useList<Project | Dataset | Label>(
    base,
    isLabel
      ? { label_id: "ID", label_name: "Label name", is_active: "Active" }
      : { [noun + "_id"]: "ID", name: "Name", status: "Status" },
    "Search " + noun + " name",
  );
  const rows = list.data ?? [];
  const entries: Entry[] = projectsPage
    ? (rows as Project[])
        .filter((p) => p.project_role === "MANAGER")
        .map((p) => ({
          id: p.project_id,
          name: p.name,
          active: p.status === "ACTIVE",
          rate: p.audit_rate,
        }))
    : isLabel
      ? (rows as Label[]).map((l) => ({
          id: l.label_id,
          name: l.label_name,
          active: l.is_active,
        }))
      : (rows as Dataset[]).map((d) => ({
          id: d.dataset_id,
          name: d.name,
          active: d.status === "ACTIVE",
        }));
  const path = (id: number) =>
    id ? (!projectsPage && !isLabel ? "/datasets" : base) + "/" + id : base;
  return (
    <section>
      <div className="between tools">
        {list.tools}
        <button
          className="primary"
          onClick={() => edit({ id: 0, name: "", active: true, rate: 0.1 })}
        >
          <Plus />
          New {noun}
        </button>
      </div>
      {!list.data ? (
        <Pending error={list.error} />
      ) : (
        <Paged
          key={list.path}
          rows={entries}
          render={(rows) => (
            <Table
              head={[
                "ID",
                "Name",
                "Status",
                ...(projectsPage ? ["Audit rate"] : []),
                "Actions",
              ]}
            >
              {rows.map((e) => (
                <tr key={e.id}>
                  <td>#{e.id}</td>
                  <td>
                    {isLabel ? (
                      e.name
                    ) : (
                      <button className="link" onClick={() => open(e.id)}>
                        {e.name}
                      </button>
                    )}
                  </td>
                  <td>
                    <Badge
                      value={
                        e.active ? "ACTIVE" : isLabel ? "INACTIVE" : "ARCHIVED"
                      }
                    />
                  </td>
                  {projectsPage && (
                    <td>{Number((e.rate! * 100).toFixed(2))}%</td>
                  )}
                  <td>
                    <div className="flex">
                      <button onClick={() => edit(e)}>
                        <Pencil />
                        Edit
                      </button>
                      <button
                        aria-label={"Delete " + e.name}
                        onClick={() => remove(e)}
                      >
                        <Trash2 />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        />
      )}
      {editing && (
        <Modal
          title={(editing.id ? "Edit " : "New ") + noun}
          close={() => {
            if (!busy) {
              clearError();
              edit(undefined);
            }
          }}
        >
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget),
                rawName = String(f.get("name")),
                name = rawName.trim(),
                active = f.has("active");
              run(async () => {
                if (!name)
                  throw new HttpError("422", "Enter a " + noun + " name.");
                if (isLabel) await saveLabel(pid, editing.id, rawName, active);
                else
                  await request(
                    path(editing.id),
                    undefined,
                    {
                      name,
                      status: active ? "ACTIVE" : "ARCHIVED",
                      ...(projectsPage
                        ? { audit_rate: Number(f.get("rate")) / 100 }
                        : {}),
                    },
                    editing.id ? "PUT" : "POST",
                  );
                refresh();
              });
            }}
          >
            <label>
              Name
              <input
                autoFocus
                required
                name="name"
                maxLength={isLabel ? 128 : 160}
                defaultValue={editing.name}
              />
            </label>
            {projectsPage && (
              <label>
                Audit rate (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  step=".01"
                  required
                  name="rate"
                  defaultValue={Number((editing.rate! * 100).toFixed(2))}
                />
              </label>
            )}
            <label>
              <input
                type="checkbox"
                name="active"
                defaultChecked={editing.active}
              />{" "}
              Active
            </label>
            {error && <p role="alert">{error}</p>}
            <button disabled={busy} className="primary">
              Save {noun}
            </button>
          </form>
        </Modal>
      )}
      {deleting && (
        <Modal
          title={"Delete " + deleting.name + "?"}
          close={() => {
            if (!busy) {
              clearError();
              remove(undefined);
            }
          }}
        >
          <p>
            This permanently deletes an unused {noun}.{" "}
            {isLabel ? "Deactivate" : "Archive"} it instead if already
            referenced.
          </p>
          {error && <p role="alert">{error}</p>}
          <button
            className="danger wide"
            disabled={busy}
            onClick={() =>
              run(async () => {
                await request(
                  path(deleting.id),
                  undefined,
                  undefined,
                  "DELETE",
                );
                refresh();
              })
            }
          >
            Delete permanently
          </button>
        </Modal>
      )}
    </section>
  );
}
type EventRow = {
  log_id: number;
  actor_id: number | null;
  action: string;
  entity_type: string;
  entity_key: string;
  detail: string;
  occurred_at: string;
};
export function Audit() {
  const [q, set] = useState(""),
    [filter, kind] = useState("");
  const [cursors, move] = useState<number[]>([]);
  const { data, error } = useGet<EventRow[]>(
    "/audit?limit=500" + (cursors.length ? "&before=" + cursors.at(-1) : ""),
  );
  function jump(next: number[]) {
    move(next);
    set("");
    kind("");
  }
  if (!data) return <Pending error={error} />;
  return (
    <section>
      <div className="between tools">
        <SearchBox value={q} set={set} hint="Search loaded events" />
        <select value={filter} onChange={(e) => kind(e.target.value)}>
          <option value="">All actions</option>
          {[...new Set(data.map((e) => e.action))].map((a) => (
            <option key={a}>{a}</option>
          ))}
        </select>
      </div>
      <Paged
        key={q + filter}
        rows={data.filter(
          (r) =>
            (!filter || r.action === filter) &&
            Object.values(r).join(" ").toLowerCase().includes(q.toLowerCase()),
        )}
        render={(rows) => (
          <Table head={["Time", "Actor", "Action", "Record", "Details"]}>
            {rows.map((r) => (
              <tr key={r.log_id}>
                <td>{stamp(r.occurred_at)}</td>
                <td>{r.actor_id ?? "System"}</td>
                <td>{human(r.action)}</td>
                <td>
                  {r.entity_type} · {r.entity_key}
                </td>
                <td className="wrap">{r.detail}</td>
              </tr>
            ))}
          </Table>
        )}
      />
      {(data.length === 500 || cursors.length > 0) && (
        <div className="between tools">
          <button
            disabled={!cursors.length}
            onClick={() => jump(cursors.slice(0, -1))}
          >
            Newer events
          </button>
          <button
            disabled={data.length !== 500}
            onClick={() => jump([...cursors, data.at(-1)!.log_id])}
          >
            Older events
          </button>
        </div>
      )}
    </section>
  );
}
export function Accounts({
  selected,
  pick,
  me,
  refresh,
}: {
  selected: number;
  pick: (id: number) => void;
  me: Account;
  refresh: () => void;
}) {
  const users = useList<Account>(
      "/users",
      { user_id: "ID", email: "Email", is_active: "Active" },
      "Search email",
    ),
    projects = useList<Project>(
      "/admin/projects",
      { project_id: "ID", name: "Name", status: "Status" },
      "Search projects",
    );
  const id = projects.data?.find((p) => p.project_id === selected)?.project_id;
  const { busy, error, run } = useAction();

  return (
    <section>
      <h2>Accounts</h2>
      <form
        className="flex tools"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          run(async () => {
            await request("/users", undefined, {
              email: String(f.get("email")).trim(),
              password: f.get("password"),
            });
            refresh();
          });
        }}
      >
        <input
          type="email"
          maxLength={254}
          required
          placeholder="Email"
          name="email"
        />
        <input
          type="password"
          autoComplete="new-password"
          name="password"
          required
          minLength={12}
          maxLength={128}
          placeholder="Password · 12+ characters"
        />
        <button className="primary" disabled={busy}>
          Create account
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      <div role="group" aria-label="Project filters">
        <h3>Project membership</h3>
        {projects.tools}
        {!projects.data ? (
          <Pending error={projects.error} />
        ) : projects.data.length === 0 ? (
          <p role="status">
            No matching projects. Reset filters or try another name.
          </p>
        ) : (
          <select
            aria-label="Project membership"
            value={id ?? ""}
            onChange={(e) => pick(+e.target.value)}
          >
            <option value="">Choose a project to manage roles</option>
            {projects.data.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                #{p.project_id} · {p.name} · {human(p.status)}
              </option>
            ))}
          </select>
        )}
      </div>
      <h3>User accounts</h3>
      {users.tools}
      {!users.data ? (
        <Pending error={users.error} />
      ) : (
        <Paged
          key={users.path}
          rows={users.data}
          render={(items) => (
            <MemberTable
              key={id}
              id={id}
              users={items}
              me={me}
              refresh={refresh}
            />
          )}
        />
      )}
    </section>
  );
}
function MemberTable({
  id,
  users,
  me,
  refresh,
}: {
  id?: number;
  users: Account[];
  me: Account;
  refresh: () => void;
}) {
  const { busy, run, error } = useAction();
  const members = useGet<Member[]>(
    id ? "/projects/" + id + "/members" : "/users",
  );
  if (!members.data) return <Pending error={members.error} />;
  const lastManager = id ? protectedManager(members.data) : undefined;
  return (
    <>
      {error && <p role="alert">{error}</p>}
      <Table head={["User", "Account", "Project role"]}>
        {users.map((u) => (
          <tr key={u.user_id}>
            <td>{u.email}</td>
            <td>
              <button
                disabled={
                  busy ||
                  u.user_id === me.user_id ||
                  (u.is_active && u.user_id === lastManager)
                }
                onClick={() => {
                  if (confirm("Change access for " + u.email + "?"))
                    run(async () => {
                      if (u.is_active) await checkManagerAccess(u.user_id);
                      await request(
                        "/users/" + u.user_id + "/status",
                        undefined,
                        { is_active: !u.is_active },
                        "PUT",
                      );
                      refresh();
                    });
                }}
              >
                {u.is_active ? "Deactivate" : "Activate"}
              </button>
            </td>
            <td>
              {id && (
                <select
                  disabled={busy || u.user_id === lastManager}
                  aria-label={"Role of " + u.email}
                  value={
                    members.data?.find((m) => m.user_id === u.user_id)
                      ?.project_role ?? ""
                  }
                  onChange={(e) => {
                    const role = e.target.value;
                    if (confirm("Change membership for " + u.email + "?"))
                      run(async () => {
                        if (role !== "MANAGER")
                          await checkManagerAccess(u.user_id, id);
                        await request(
                          "/projects/" + id + "/members/" + u.user_id,
                          undefined,
                          role ? { project_role: role } : undefined,
                          role ? "PUT" : "DELETE",
                        );
                        refresh();
                      });
                  }}
                >
                  <option value="">No access</option>
                  {["MANAGER", "REVIEWER", "ANNOTATOR"].map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              )}
              {u.user_id === lastManager && (
                <small>
                  Assign another active manager before removing access or
                  changing this role.
                </small>
              )}
            </td>
          </tr>
        ))}
      </Table>
    </>
  );
}
