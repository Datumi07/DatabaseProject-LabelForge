import { useState, useEffect } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  ZoomOut,
  Check,
  CheckCircle2,
} from "lucide-react";
import {
  correctionCandidates,
  sendDecision,
  imagePath,
  request,
  type Scope,
  type View,
  type State,
} from "./api";
import {
  Photo,
  Badge,
  Modal,
  SearchBox,
  Pending,
  useAction,
  useRead,
  Table,
  Paged,
  nameOf,
} from "./ui";
const shortcuts = "1234567890-=";
type Queue = Exclude<View, { role: "MANAGER" }>;
export type Drafts = Record<string, { label: number; reason: string }>;
export function Tasks({
  drafts,
  set,
  d,
  view,
  refresh,
}: {
  d: Scope;
  view: Queue;
  drafts: Drafts;
  set: (v: Drafts) => void;
  refresh: () => void;
}) {
  const [index, pick] = useState(0);
  function draftKey(j: number) {
    const item = view.rows[j];
    return item
      ? [
          d.project_id,
          d.dataset_id,
          item.image_no,
          "assignment_id" in item
            ? "a" + item.assignment_id
            : "r" + item.case_no,
        ].join("/")
      : "";
  }
  const [ready, loaded] = useState(false),
    [zoom, scale] = useState(1),
    [confirming, confirm] = useState(false);
  const { busy, run, error } = useAction();
  const row = view.rows[index];
  const draft = drafts[draftKey(index)] ?? { label: 0, reason: "" };
  const review = view.role === "REVIEWER" ? view.rows[index] : undefined;
  const labels = view.labels.filter((l) => l.is_active);
  const label = (id: number | null) => nameOf(view.labels, id);
  function change(next: number) {
    if (next === index || next < 0 || next >= view.rows.length || busy) return;
    loaded(false);
    scale(1);
    pick(next);
  }
  function choose(id: number) {
    set({ ...drafts, [draftKey(index)]: { ...draft, label: id } });
  }
  useEffect(() => {
    const handle = (e: KeyboardEvent) => {
      if (
        !row ||
        confirming ||
        busy ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        (e.target as HTMLElement)?.matches("input,textarea,select")
      )
        return;
      if (e.key === "ArrowLeft") change(index - 1);
      if (e.key === "ArrowRight") change(index + 1);
      const i = e.key.length === 1 ? shortcuts.indexOf(e.key) : -1;
      if (i >= 0 && labels[i]) {
        e.preventDefault();
        choose(labels[i].label_id);
      }
    };
    window.addEventListener("keydown", handle);
    return () => window.removeEventListener("keydown", handle);
  });
  if (!row)
    return (
      <section className="empty">
        <CheckCircle2 />
        <h2>Queue complete</h2>
        <p>
          {view.role === "ANNOTATOR"
            ? view.done + " submitted · No pending assignments"
            : "No open cases in this dataset."}
        </p>
      </section>
    );
  return (
    <>
      <section className="between bar">
        <div className="flex">
          <b>{view.rows.length} pending</b>
          {view.role === "ANNOTATOR" && (
            <>
              <progress max={view.done + view.rows.length} value={view.done} />
              <span>{view.done} submitted</span>
            </>
          )}
        </div>
        <div className="flex">
          <button
            aria-label="Previous"
            disabled={!index}
            onClick={() => change(index - 1)}
          >
            <ChevronLeft />
          </button>
          <select
            aria-label="Task"
            value={index}
            onChange={(e) => change(+e.target.value)}
          >
            {view.rows.map((r, j) => (
              <option key={j} value={j}>
                {j + 1} / {view.rows.length} · Image #{r.image_no}
                {drafts[draftKey(j)]?.label ? " · Draft" : ""}
              </option>
            ))}
          </select>
          <button
            aria-label="Next"
            disabled={index === view.rows.length - 1}
            onClick={() => change(index + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      </section>
      <div className="workspace">
        <section className="viewer">
          <div className="between">
            <h2>Image #{row.image_no}</h2>
            <div className="flex">
              <button
                title="Zoom out"
                disabled={zoom <= 0.5}
                onClick={() => scale(zoom - 0.25)}
              >
                <ZoomOut />
              </button>
              <button title="Reset zoom" onClick={() => scale(1)}>
                {zoom * 100}%
              </button>
              <button
                title="Zoom in"
                disabled={zoom >= 2}
                onClick={() => scale(zoom + 0.25)}
              >
                <ZoomIn />
              </button>
            </div>
          </div>
          <div className="canvas">
            <Photo
              key={index}
              d={d}
              no={row.image_no}
              zoom={zoom * 0.48}
              ready={() => loaded(true)}
            />
          </div>
          <small>← → Navigate · Use the keys shown on labels to select</small>
        </section>
        <section>
          {review && (
            <>
              <div className="between">
                <h2>Case #{review.case_no}</h2>
                <Badge value={review.case_type} />
              </div>
              <div className="pair">
                {[review.first_label_id, review.second_label_id].map(
                  (id, i) => (
                    <div key={i}>
                      <small>Annotation {i + 1}</small>
                      <b>{label(id)}</b>
                    </div>
                  ),
                )}
              </div>
              {review.previous_label_id && (
                <p>Previous approval · {label(review.previous_label_id)}</p>
              )}
            </>
          )}
          <h2>{review ? "Final decision" : "Choose a label"}</h2>
          <small>Drafts stay until sign-out or browser reload.</small>
          <div className="stack label-list">
            {labels.map((l, j) => (
              <button
                key={l.label_id}
                aria-pressed={draft.label === l.label_id}
                className={draft.label === l.label_id ? "selected" : ""}
                onClick={() => choose(l.label_id)}
              >
                {shortcuts[j] && <kbd>{shortcuts[j]}</kbd>}
                {l.label_name}
                {draft.label === l.label_id && <Check />}
              </button>
            ))}
          </div>
          {review && (
            <label>
              Decision reason
              <textarea
                maxLength={512}
                value={draft.reason}
                onChange={(e) =>
                  set({
                    ...drafts,
                    [draftKey(index)]: { ...draft, reason: e.target.value },
                  })
                }
                placeholder="Explain the final choice"
              />
            </label>
          )}
          <button
            className="primary wide"
            disabled={
              !ready ||
              !labels.some((l) => l.label_id === draft.label) ||
              (!!review && !draft.reason.trim())
            }
            onClick={() => confirm(true)}
          >
            {review ? "Resolve case" : "Submit annotation"}
          </button>
        </section>
      </div>
      {confirming && (
        <Modal
          title={review ? "Confirm decision" : "Confirm annotation"}
          close={() => !busy && confirm(false)}
        >
          <p>
            Image #{row.image_no} · {label(draft.label)}
          </p>
          <p>{review ? draft.reason : "Submitted labels cannot be edited."}</p>
          {error ? (
            <>
              <p role="alert">{error}</p>
              <button onClick={refresh}>Reload queue</button>
            </>
          ) : (
            <button
              className="primary wide"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await sendDecision(d, view, index, draft.label, draft.reason);
                  const rest = { ...drafts };
                  delete rest[draftKey(index)];
                  set(rest);

                  refresh();
                })
              }
            >
              Confirm and submit
            </button>
          )}
        </Modal>
      )}
    </>
  );
}
export function Corrections({
  reviewerId,
  d,
  view,
  refresh,
}: {
  reviewerId: number;
  d: Scope;
  view: View;
  refresh: () => void;
}) {
  const { data, error } = useRead(d.dataset_id + "/" + reviewerId, (signal) =>
    correctionCandidates(d, reviewerId, signal),
  );
  const [q, set] = useState(""),
    [row, pick] = useState<State>(),
    [reason, explain] = useState("");
  const action = useAction();
  if (!data) return <Pending error={error} />;
  return (
    <section>
      <p>Only approved images you did not annotate can be reopened.</p>
      <SearchBox value={q} set={set} hint="Find approved image" />
      <Paged
        key={q}
        rows={data.filter((r) => String(r.image_no).includes(q))}
        render={(rows) => (
          <Table head={["Image", "Approved label", "Revision", ""]}>
            {rows.map((r) => (
              <tr key={r.image_no}>
                <td>#{r.image_no}</td>
                <td>{nameOf(view.labels, r.approved_label_id)}</td>
                <td>r{r.revision_no}</td>
                <td>
                  <button
                    onClick={() => {
                      pick(r);
                      explain("");
                    }}
                  >
                    Inspect
                  </button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      />
      {row && (
        <Modal
          title={"Correction · #" + row.image_no}
          close={() => !action.busy && pick(undefined)}
        >
          <div className="detail">
            <Photo d={d} no={row.image_no} />
            <b>{nameOf(view.labels, row.approved_label_id)}</b>
          </div>
          <textarea
            maxLength={512}
            value={reason}
            onChange={(e) => explain(e.target.value)}
            placeholder="Why should this approval be reopened?"
          />
          {action.error && <p role="alert">{action.error}</p>}
          <button
            className="primary wide"
            disabled={action.busy || !reason.trim()}
            onClick={() =>
              action.run(async () => {
                await request(
                  imagePath(d, row.image_no) + "/corrections",
                  undefined,
                  { reason: reason.trim() },
                );
                refresh();
              })
            }
          >
            Open correction case
          </button>
        </Modal>
      )}
    </section>
  );
}
