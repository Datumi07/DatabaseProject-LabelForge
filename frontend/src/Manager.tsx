import { useList } from "./ListTools";
import { useState } from "react";
import { List, LayoutGrid, Upload } from "lucide-react";
import {
  request,
  statuses,
  imagePath,
  type Scope,
  type View,
  type State,
  type Review,
} from "./api";
import {
  useGet,
  useAction,
  Table,
  Modal,
  Photo,
  Paged,
  Pending,
  Badge,
  human,
  stamp,
  nameOf,
  type Member,
} from "./ui";
export type ManagerView = Extract<View, { role: "MANAGER" }>;
type Job = {
  assignment_id: number;
  image_no: number;
  annotator_id: number;
  slot_no: number;
  cancelled_at: string | null;
  cancel_reason: string | null;
  submitted_at: string | null;
  assigned_at: string;
};
export function Images({
  d,
  view,
  refresh,
  assign,
}: {
  d: Scope;
  view: ManagerView;
  refresh: () => void;
  assign: boolean;
}) {
  const root = "/datasets/" + d.dataset_id;
  const [status, filter] = useState(""),
    [actor, person] = useState(0),
    [grid, toggle] = useState(!assign),
    [selected, select] = useState<State>(),
    [upload, show] = useState(false);
  const jobs = useGet<Job[]>(root + "/assignments"),
    members = useGet<Member[]>("/projects/" + d.project_id + "/members"),
    refs = useGet<{ image_no: number; verified_label_id: number }[]>(
      root + "/references",
    );
  const { busy, error, run } = useAction();
  const list = useList<State>(
    root + "/images",
    { image_no: "Image number", workflow_status: "Status" },
    "Image number",
    { status, annotator_id: actor ? String(actor) : "" },
    () => {
      filter("");
      person(0);
    },
  );
  if (!jobs.data || !members.data || !refs.data)
    return <Pending error={jobs.error || members.error || refs.error} />;
  const visible = list.data ?? [];
  const label = (id: number | null) => nameOf(view.labels, id);
  const email = (id: number) =>
    members.data?.find((m) => m.user_id === id)?.email ?? "#" + id;
  const annotators = members.data.filter((m) => m.project_role === "ANNOTATOR");
  const live = (no: number) =>
    jobs.data!.filter((j) => j.image_no === no && !j.cancelled_at);
  const ref = (no: number) => refs.data!.find((r) => r.image_no === no);
  return (
    <section>
      <div className="between tools">
        <div className="flex tools">
          {list.tools}
          <select
            aria-label="Workflow status"
            value={status}
            onChange={(e) => filter(e.target.value)}
          >
            <option value="">All statuses</option>
            {statuses.map((s) => (
              <option key={s} value={s}>
                {human(s)}
              </option>
            ))}
          </select>
          <select
            aria-label="Assignee"
            value={actor}
            onChange={(e) => person(+e.target.value)}
          >
            <option value="0">All annotators</option>
            {annotators.map((a) => (
              <option key={a.user_id} value={a.user_id}>
                {a.email}
              </option>
            ))}
          </select>
        </div>
        <div className="flex">
          <button onClick={() => toggle(!grid)}>
            {grid ? <List /> : <LayoutGrid />}
            {grid ? "List" : "Grid"}
          </button>
          <button
            className="primary"
            disabled={d.status !== "ACTIVE"}
            onClick={() => show(true)}
          >
            <Upload />
            Upload PNG
          </button>
        </div>
      </div>
      {!list.data ? (
        <Pending error={list.error} />
      ) : (
        <>
          {" "}
          <small>
            {visible.length} of {view.rows.length} images
          </small>
          <Paged
            key={list.path + grid}
            rows={visible}
            size={grid ? 18 : 12}
            render={(rows) =>
              grid ? (
                <div className="photo-grid tools">
                  {rows.map((r) => (
                    <button key={r.image_no} onClick={() => select(r)}>
                      <Photo d={d} no={r.image_no} />
                      <b>Image #{r.image_no}</b>
                      <Badge value={r.workflow_status} />
                    </button>
                  ))}
                </div>
              ) : (
                <Table
                  head={[
                    "Image",
                    "Status",
                    "Annotators",
                    "Latest approval",
                    "",
                  ]}
                >
                  {rows.map((r) => (
                    <tr key={r.image_no}>
                      <td>
                        #{r.image_no}
                        {ref(r.image_no) && <small>Reference</small>}
                      </td>
                      <td>
                        <Badge value={r.workflow_status} />
                      </td>
                      <td>
                        {live(r.image_no).map((j) => (
                          <small key={j.assignment_id}>
                            {email(j.annotator_id)} {j.submitted_at ? "✓" : ""}
                          </small>
                        ))}
                      </td>
                      <td>
                        {label(r.approved_label_id)}
                        {r.revision_no && " · r" + r.revision_no}
                      </td>
                      <td>
                        <button onClick={() => select(r)}>
                          {d.status === "ACTIVE" ? "Manage" : "View"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </Table>
              )
            }
          />
        </>
      )}
      {d.status === "ACTIVE" && upload && (
        <Modal title="Upload a PNG" close={() => !busy && show(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const body = new FormData(e.currentTarget);
              run(async () => {
                await request(root + "/images", undefined, body);
                refresh();
              });
            }}
          >
            <p>One image up to 10 MiB. The server assigns the image number.</p>
            <input type="file" name="file" required accept="image/png" />
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy}>
              Upload
            </button>
          </form>
        </Modal>
      )}
      {selected && (
        <Manage
          d={d}
          view={view}
          row={selected}
          history={jobs.data.filter((j) => j.image_no === selected.image_no)}
          members={annotators.filter((m) => m.is_active)}
          reference={ref(selected.image_no)?.verified_label_id}
          email={email}
          close={() => select(undefined)}
          refresh={refresh}
        />
      )}
    </section>
  );
}
function Manage({
  d,
  view,
  row,
  history,
  members,
  reference,
  email,
  close,
  refresh,
}: {
  d: Scope;
  view: ManagerView;
  row: State;
  history: Job[];
  members: Member[];
  reference?: number;
  email: (n: number) => string;
  close: () => void;
  refresh: () => void;
}) {
  const { busy, error, run } = useAction();
  const [first, pick] = useState(0);
  const path = imagePath(d, row.image_no);
  const live = history.filter((j) => !j.cancelled_at);
  const save = (suffix: string, body: object) =>
    run(async () => {
      await request(path + suffix, undefined, body);
      refresh();
    });
  const options = (skip: number[]) =>
    members
      .filter((m) => !skip.includes(m.user_id))
      .map((m) => (
        <option key={m.user_id} value={m.user_id}>
          {m.email}
        </option>
      ));
  return (
    <Modal title={"Image #" + row.image_no} close={() => !busy && close()}>
      <div className="detail">
        <Photo d={d} no={row.image_no} />
        <div>
          <Badge value={row.workflow_status} />
          <p>Latest approval · {nameOf(view.labels, row.approved_label_id)}</p>
          {reference && (
            <p>Hidden reference · {nameOf(view.labels, reference)}</p>
          )}
        </div>
      </div>
      {error && <p role="alert">{error}</p>}
      {d.status === "ACTIVE" && !history.length && !reference && (
        <details>
          <summary>Set verified reference</summary>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              if (
                confirm(
                  "Exclude this image from releases as a hidden reference?",
                )
              )
                save("/reference", {
                  verified_label_id: Number(
                    new FormData(e.currentTarget).get("label"),
                  ),
                });
            }}
          >
            <select required name="label">
              <option value="">Verified label</option>
              {view.labels
                .filter((l) => l.is_active)
                .map((l) => (
                  <option key={l.label_id} value={l.label_id}>
                    {l.label_name}
                  </option>
                ))}
            </select>
            <button disabled={busy}>Register reference</button>
          </form>
        </details>
      )}
      {d.status === "ACTIVE" && row.workflow_status === "UNASSIGNED" && (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const second = Number(new FormData(e.currentTarget).get("second"));
            if (first && second && first !== second)
              save("/assignments", {
                first_annotator: first,
                second_annotator: second,
              });
          }}
        >
          <select
            required
            aria-label="First annotator"
            onChange={(e) => pick(+e.target.value)}
          >
            <option value="">First annotator</option>
            {options([])}
          </select>
          <select key={first} required name="second">
            <option value="">Second annotator</option>
            {options([first])}
          </select>
          <button className="primary" disabled={busy}>
            Assign pair
          </button>
        </form>
      )}
      {d.status === "ACTIVE" &&
        row.workflow_status !== "UNASSIGNED" &&
        [1, 2].map((slot) => {
          const old = live.find((j) => j.slot_no === slot);
          if (old?.submitted_at)
            return (
              <p key={slot}>
                Slot {slot} · {email(old.annotator_id)} · Submitted
              </p>
            );
          return (
            <form
              className="stack"
              key={slot}
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget),
                  reason = String(f.get("reason")).trim(),
                  replacement = Number(f.get("replacement"));
                if (!reason) {
                  const input = e.currentTarget.querySelector<HTMLInputElement>(
                    'input[name="reason" onInput={e=>e.currentTarget.setCustomValidity("")}]',
                  )!;
                  input.setCustomValidity(
                    "Enter a reason for changing this assignment.",
                  );
                  input.reportValidity();
                  return;
                }
                if (replacement)
                  save("/reassign", {
                    slot_no: slot,
                    replacement_annotator: replacement,
                    reason,
                  });
                else if (old && confirm("Cancel this pending assignment?"))
                  save("/assignments/" + old.assignment_id + "/cancel", {
                    reason,
                  });
              }}
            >
              <b>
                Slot {slot} · {old ? email(old.annotator_id) : "Vacant"}
              </b>
              <select name="replacement" required>
                <option value="">Choose action</option>
                {old && <option value="0">Cancel assignment</option>}
                {options(live.map((j) => j.annotator_id))}
              </select>
              <input
                required
                maxLength={512}
                name="reason"
                onInput={(e) => e.currentTarget.setCustomValidity("")}
                placeholder="Reason"
              />
              <button disabled={busy}>Update slot {slot}</button>
            </form>
          );
        })}
      {!!history.length && (
        <details>
          <summary>Assignment history ({history.length})</summary>
          {history.map((j) => (
            <p key={j.assignment_id}>
              {stamp(j.assigned_at)} · {email(j.annotator_id)} ·{" "}
              {j.cancelled_at
                ? "Cancelled · " + j.cancel_reason
                : j.submitted_at
                  ? "Submitted"
                  : "Pending"}
            </p>
          ))}
        </details>
      )}
    </Modal>
  );
}
export function History({ d, view }: { d: Scope; view: View }) {
  const { data, error, tools, path } = useList<Review>(
    "/datasets/" + d.dataset_id + "/reviews",
    { opened_at: "Date", image_no: "Image number", case_type: "Case type" },
    "Image, case type or reason",
    { open_only: "false" },
  );
  const label = (id: number | null) => nameOf(view.labels, id);
  return (
    <section>
      {tools}
      {!data ? (
        <Pending error={error} />
      ) : (
        <Paged
          key={path}
          rows={data}
          render={(rows) => (
            <Table
              head={[
                "Image / case",
                "Type",
                "Annotations",
                "Decision",
                "Reason",
              ]}
            >
              {rows.map((r) => (
                <tr key={r.image_no + "-" + r.case_no}>
                  <td>
                    #{r.image_no} / {r.case_no}
                    <small>{stamp(r.opened_at)}</small>
                  </td>
                  <td>
                    <Badge value={r.case_type} />
                  </td>
                  <td>
                    {label(r.first_label_id)}
                    <small>{label(r.second_label_id)}</small>
                  </td>
                  <td>
                    {r.resolved_at ? label(r.approved_label_id) : "Pending"}
                  </td>
                  <td className="wrap">{r.decision_reason ?? "—"}</td>
                </tr>
              ))}
            </Table>
          )}
        />
      )}
    </section>
  );
}
