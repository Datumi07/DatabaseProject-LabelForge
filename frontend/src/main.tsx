import { createRoot } from "react-dom/client";
import { useState } from "react";
import {
  Layers,
  Images,
  LayoutDashboard,
  FolderKanban,
  Database,
  Users,
  ScanLine,
  ClipboardCheck,
  GitBranch,
  GitCompare,
  ChartColumn,
  History,
  LogOut,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Menu,
  Plus,
  Download,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  demo,
  photoDataset,
  labels,
  people,
  status,
  submit,
  resolve,
  snapshot,
  compare,
  dateKey,
  type Dataset,
  type Item,
  type Release,
} from "./model";
import { Overview } from "./Overview";
import { Sign } from "./Sign";
import { Gallery } from "./Gallery";
import { photos, loadPhotos, fileName } from "./photos";
import "./style.css";

const pages = [
  "Dashboard",
  "Projects",
  "Datasets",
  "Images",
  "Assignments",
  "Annotate",
  "Review",
  "Versions",
  "Compare versions",
  "Quality analytics",
  "Audit history",
];
const icons = [
  LayoutDashboard,
  FolderKanban,
  Database,
  Images,
  Users,
  ScanLine,
  ClipboardCheck,
  GitBranch,
  GitCompare,
  ChartColumn,
  History,
];
const roles = [
  "Manager",
  ...people.map((name) => "Annotator · " + name),
  "Reviewer",
];
let storage = "labelforge.demo.v1";
const logo = (
  <div className="brand">
    <Layers />
    LabelForge
  </div>
);
type Save = (message: string) => void;

function App() {
  const [all, setAll] = useState<Dataset[]>(
    () =>
      JSON.parse(localStorage.getItem(storage) ?? "null") ?? [
        photos ? photoDataset() : demo(),
      ],
  );
  const [active, setActive] = useState(1);
  const [startNo, setStartNo] = useState(0);
  const [page, setPage] = useState("Dashboard");
  const [role, setRole] = useState(0);
  const [menu, setMenu] = useState(false);
  const [notice, setNotice] = useState("");
  const d = all.find((x) => x.id === active)!;
  const go = (p: string) => {
    setStartNo(0);
    setPage(p);
    setMenu(false);
    setNotice("");
    if (p === "Annotate") {
      if (role < 1 || role > 4) setRole(1);
    } else setRole(p === "Review" ? 5 : 0);
    window.scrollTo(0, 0);
  };
  const save: Save = (message) => {
    d.history.unshift(
      new Date().toLocaleString() + " · " + roles[role] + " · " + message,
    );
    localStorage.setItem(storage, JSON.stringify(all));
    setAll([...all]);
    setNotice(message);
  };
  const choose = (r: number) => {
    go(r === 0 ? "Dashboard" : r === 5 ? "Review" : "Annotate");
    setRole(r);
  };
  if (role < 0)
    return (
      <div className="login">
        <section>
          {logo}
          <h1>Sign in to demo</h1>
          <p>Select a local demo profile</p>
          {roles.map((r, j) => (
            <button key={r} onClick={() => choose(j)}>
              {r}
              <ArrowRight />
            </button>
          ))}
        </section>
      </div>
    );
  const reviews = d.rows.filter((i) => i.open).length;
  return (
    <div className={menu ? "show" : ""}>
      {menu && <div className="shade" onClick={() => setMenu(false)} />}
      <aside>
        {logo}
        <nav>
          {pages.map((p, j) => {
            if (page === "Annotate" && p !== "Annotate") return null;
            if (!photos && p === "Images") return null;
            const Icon = icons[j];
            return (
              <div key={p}>
                {[0, 4, 7].includes(j) && (
                  <label>
                    {j === 0 ? "Workspace" : j === 4 ? "Labeling" : "Insights"}
                  </label>
                )}
                <button
                  className={page === p ? "active" : ""}
                  onClick={() => go(p)}
                >
                  <Icon />
                  {p}
                  {p === "Review" && !!reviews && <em>{reviews}</em>}
                </button>
              </div>
            );
          })}
        </nav>
        <div className="profile flex">
          <span className="avatar">NK</span>
          <div>
            Nam Khánh<small>Demo workspace</small>
          </div>
          <button title="Sign out" onClick={() => setRole(-1)}>
            <LogOut />
          </button>
        </div>
      </aside>
      <main>
        <header>
          <button
            className="mobile"
            onClick={() => setMenu(true)}
            aria-label="Navigation"
          >
            <Menu />
          </button>
          <FolderKanban />
          <b>{d.project}</b>
          <ChevronRight />
          <select
            aria-label="Active dataset"
            value={active}
            onChange={(e) => {
              setActive(+e.target.value);
              setStartNo(0);
              setNotice("");
            }}
          >
            {all.map((x) => (
              <option key={x.id} value={x.id}>
                {x.name} · #{x.id}
              </option>
            ))}
          </select>
          <span className="demo">Demo</span>
          <select
            aria-label="Demo profile"
            disabled={page === "Annotate"}
            value={role}
            onChange={(e) => choose(+e.target.value)}
          >
            {roles.map((r, j) => (
              <option value={j} key={r}>
                {r}
              </option>
            ))}
          </select>
          {page === "Annotate" && (
            <button onClick={() => setRole(-1)}>Exit task</button>
          )}
        </header>
        <article key={active + page + role}>
          <div className="between title">
            <div>
              <h1>{page}</h1>
              <p>
                {page === "Dashboard"
                  ? "Track labeling progress and review activity across your dataset."
                  : d.project + " / " + d.name}
              </p>
            </div>
            {page === "Dashboard" && (
              <button className="primary" onClick={() => go("Annotate")}>
                <ScanLine />
                Start annotating
                <ArrowRight />
              </button>
            )}
          </div>
          {notice && (
            <button
              role="status"
              className="notice"
              onClick={() => setNotice("")}
            >
              {notice} ×
            </button>
          )}
          {(page === "Dashboard" || page === "Quality analytics") && (
            <Overview d={d} go={go} analytics={page !== "Dashboard"} />
          )}
          {(page === "Projects" || page === "Datasets") && (
            <Catalog
              all={all}
              project={page === "Projects"}
              open={(id) => {
                setActive(id);
                go("Dashboard");
              }}
              add={(project, name) => {
                const id = all.length + 1;
                all.push(demo(id, project, name, 12));
                localStorage.setItem(storage, JSON.stringify(all));
                setAll([...all]);
                setActive(id);
                go("Assignments");
              }}
            />
          )}
          {page === "Assignments" && <Assignments d={d} save={save} />}
          {page === "Images" && (
            <Gallery
              d={d}
              open={(no, actor) => {
                go("Annotate");
                setStartNo(no);
                setRole(actor + 1);
              }}
            />
          )}
          {(page === "Annotate" || page === "Review") && (
            <Workspace d={d} save={save} actor={role - 1} startNo={startNo} />
          )}
          {page === "Versions" && (
            <section>
              <div className="between">
                <h2>Published snapshots</h2>
                <button
                  className="primary"
                  disabled={!d.rows.some((i) => status(i) === "Approved")}
                  onClick={() => {
                    const release = snapshot(d);
                    d.versions.push(release);
                    save("Published v" + release.no);
                  }}
                >
                  <Plus />
                  Publish approved images
                </button>
              </div>
              {d.versions.map((v) => (
                <div className="line" key={v.no}>
                  <b>v{v.no}</b>
                  {Object.keys(v.items).length} images
                  <button onClick={() => download(d.id, v)}>
                    <Download />
                    Demo CSV
                  </button>
                </div>
              ))}
              <p>
                {photos
                  ? "CSV includes source PNG checksums."
                  : "Demo exports leave image checksums empty."}{" "}
                Official releases require the backend.
              </p>
            </section>
          )}
          {page === "Compare versions" && <Comparison d={d} />}
          {page === "Audit history" && (
            <section>
              <h2>Dataset activity</h2>
              {d.history.map((s, j) => (
                <div className="line" key={j}>
                  {s}
                </div>
              ))}
            </section>
          )}
          {photos && (
            <footer>
              Photos from{" "}
              <a href="https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign">
                Vietnam Traffic Sign by thanhhiepvos
              </a>{" "}
              · Cropped, filtered, renumbered and converted to PNG ·{" "}
              <a href="/vn-signs/LICENSE.txt">CC BY-SA 3.0</a>
            </footer>
          )}
        </article>
      </main>
    </div>
  );
}

function Catalog({
  all,
  project,
  open,
  add,
}: {
  all: Dataset[];
  project: boolean;
  open: (id: number) => void;
  add: (p: string, n: string) => void;
}) {
  const projects = [...new Set(all.map((d) => d.project))];
  const [p, setP] = useState(project ? "" : projects[0]);
  const [name, setName] = useState("");
  return (
    <section>
      <h2>{project ? "New project" : "New dataset"}</h2>
      <form
        className="flex"
        onSubmit={(e) => {
          e.preventDefault();
          add(p.trim(), name.trim());
        }}
      >
        {project ? (
          <input
            placeholder="Project name"
            value={p}
            onChange={(e) => setP(e.target.value)}
          />
        ) : (
          <select value={p} onChange={(e) => setP(e.target.value)}>
            {projects.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        )}
        <input
          placeholder="Dataset name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button
          className="primary"
          disabled={
            !p.trim() ||
            !name.trim() ||
            (project && projects.includes(p.trim())) ||
            all.some((x) => x.project === p.trim() && x.name === name.trim())
          }
        >
          <Plus />
          Create with 12 samples
        </button>
      </form>
      {all
        .filter(
          (x) => !project || all.find((y) => y.project === x.project) === x,
        )
        .map((x) => (
          <div className="line" key={x.id}>
            <b>{x.project}</b>
            {project
              ? all.filter((y) => y.project === x.project).length +
                " dataset(s)"
              : x.name}
            <button onClick={() => open(x.id)}>
              Open <ArrowRight />
            </button>
          </div>
        ))}
    </section>
  );
}

function Assignments({ d, save }: { d: Dataset; save: Save }) {
  const [pair, setPair] = useState([0, 1]);
  const free = d.rows.filter((i) => !i.pair.length);
  const [no, setNo] = useState(0);
  return (
    <section>
      <h2>{free.length} unassigned images</h2>
      <form
        className="flex"
        onSubmit={(e) => {
          e.preventDefault();
          const selected = free.filter((i) => !no || i.no === no);
          selected.forEach((i) => {
            i.pair = [...pair];
            i.votes = [null, null];
          });
          save(
            "Assigned " +
              selected.length +
              " image(s) to " +
              pair.map((j) => people[j]).join(" & "),
          );
          setNo(0);
        }}
      >
        <select value={no} onChange={(e) => setNo(+e.target.value)}>
          <option value={0}>All unassigned</option>
          {free.map((i) => (
            <option key={i.no} value={i.no}>
              Image #{i.no}
            </option>
          ))}
        </select>
        {pair.map((actor, j) => (
          <select
            key={j}
            aria-label={"Slot " + (j + 1)}
            value={actor}
            onChange={(e) =>
              setPair(pair.map((x, k) => (k === j ? +e.target.value : x)))
            }
          >
            {people.map((name, k) => (
              <option key={k} value={k}>
                {name}
              </option>
            ))}
          </select>
        ))}
        <button
          className="primary"
          disabled={!free.length || pair[0] === pair[1]}
        >
          Assign pair
        </button>
      </form>
      {people.map((name, j) => (
        <div className="line" key={name}>
          {name}
          <b>
            {d.rows.filter((i) => i.votes[i.pair.indexOf(j)] === null).length}{" "}
            pending
          </b>
        </div>
      ))}
    </section>
  );
}

function Workspace({
  d,
  save,
  actor,
  startNo,
}: {
  d: Dataset;
  save: Save;
  actor: number;
  startNo: number;
}) {
  const review = actor === 4;
  const [correction, setCorrection] = useState(false);
  const queue = d.rows.filter((i) =>
    review
      ? correction
        ? status(i) === "Approved"
        : !!i.open
      : i.votes[i.pair.indexOf(actor)] === null,
  );
  const [index, setIndex] = useState(() =>
    Math.max(
      0,
      queue.findIndex((i) => i.no === startNo),
    ),
  );
  const pos = Math.min(index, queue.length - 1);
  const item = queue[pos];
  return (
    <>
      <div className="between tools">
        <div className="flex">
          <b>
            {queue.length} {correction ? "approved" : "pending"}
          </b>
          {review && (
            <button
              onClick={() => {
                setCorrection(!correction);
                setIndex(0);
              }}
            >
              {correction ? "Review queue" : "Open a correction"}
            </button>
          )}
        </div>
        {item && (
          <div className="flex">
            <button
              title="Previous"
              disabled={!pos}
              onClick={() => setIndex(pos - 1)}
            >
              <ChevronLeft />
            </button>
            {pos + 1} / {queue.length}
            <button
              title="Next"
              disabled={pos === queue.length - 1}
              onClick={() => setIndex(pos + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      {item ? (
        <Task
          key={item.no + String(correction)}
          item={item}
          review={review}
          correction={correction}
          finish={(label, reason) => {
            if (correction) {
              item.open = "Correction";
              item.caseNo++;
            } else if (review) resolve(item, label, reason, dateKey());
            else submit(item, actor, label, Math.random() < 0.1, dateKey());
            save(
              "Image #" +
                item.no +
                " · " +
                (correction
                  ? "Correction requested"
                  : (review ? "Resolved" : "Submitted") +
                    " · " +
                    labels[label]) +
                (reason ? " · " + reason : ""),
            );
            setIndex(Math.max(0, Math.min(pos, queue.length - 2)));
          }}
        />
      ) : (
        <section>No images in this queue.</section>
      )}
    </>
  );
}
function Task({
  item: i,
  review,
  correction,
  finish,
}: {
  item: Item;
  review: boolean;
  correction: boolean;
  finish: (label: number, reason: string) => void;
}) {
  const [choice, setChoice] = useState(-1);
  const [reason, setReason] = useState("");
  const [zoom, setZoom] = useState(1);
  return (
    <div className="workspace">
      <section className="viewer">
        <div className="between">
          <b>{fileName(i.no)}</b>
          <div className="flex">
            <button
              title="Zoom out"
              disabled={zoom <= 0.5}
              onClick={() => setZoom(zoom - 0.25)}
            >
              <ZoomOut />
            </button>
            {zoom * 100}%
            <button
              title="Zoom in"
              disabled={zoom >= 2}
              onClick={() => setZoom(zoom + 0.25)}
            >
              <ZoomIn />
            </button>
          </div>
        </div>
        <div className="canvas">
          <div style={{ width: zoom * 46 + "%" }}>
            <Sign id={i.sign} no={i.no} />
          </div>
        </div>
      </section>
      <section>
        <h2>
          {correction
            ? "Request correction"
            : review
              ? i.open + " · Case #" + i.caseNo
              : "Choose a label"}
        </h2>
        {review &&
          i.votes.map((v, j) => (
            <div className="line" key={j}>
              {people[i.pair[j]]}
              <b>{labels[v!]}</b>
            </div>
          ))}
        {review && i.decision && (
          <p>Current approval · {labels[i.decision.label]}</p>
        )}
        {!correction && (
          <div className="choices">
            {labels.map((label, j) => (
              <button
                key={label}
                className={choice === j ? "selected" : ""}
                onClick={() => setChoice(j)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {review && (
          <textarea
            placeholder="Reason (required)"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        )}
        <button
          className="primary wide"
          disabled={(!correction && choice < 0) || (review && !reason.trim())}
          onClick={() => finish(choice, reason.trim())}
        >
          {correction
            ? "Reopen case"
            : review
              ? "Resolve case"
              : "Submit annotation"}
          <ArrowRight />
        </button>
      </section>
    </div>
  );
}

function Comparison({ d }: { d: Dataset }) {
  const [from, setFrom] = useState(d.versions.length - 2);
  const [to, setTo] = useState(d.versions.length - 1);
  const [filter, setFilter] = useState("Differences");
  if (d.versions.length < 2)
    return <section>Publish two versions to compare them.</section>;
  const changes = compare(d.versions[from], d.versions[to]);
  const options = d.versions.map((v, j) => (
    <option key={j} value={j}>
      Version {v.no}
    </option>
  ));
  return (
    <section>
      <div className="flex tools">
        <select
          aria-label="From version"
          value={from}
          onChange={(e) => setFrom(+e.target.value)}
        >
          {options}
        </select>
        <ArrowRight />
        <select
          aria-label="To version"
          value={to}
          onChange={(e) => setTo(+e.target.value)}
        >
          {options}
        </select>
      </div>
      <div className="flex tools">
        {[
          "Differences",
          "Added",
          "Removed",
          "Changed",
          "Revised",
          "Unchanged",
        ].map((f) => (
          <button
            key={f}
            className={f === filter ? "selected" : ""}
            onClick={() => setFilter(f)}
          >
            {f}{" "}
            {
              changes.filter((c) =>
                f === "Differences" ? c.kind !== "Unchanged" : c.kind === f,
              ).length
            }
          </button>
        ))}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Image</th>
              <th>Before</th>
              <th>After</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {changes
              .filter((c) =>
                filter === "Differences"
                  ? c.kind !== "Unchanged"
                  : c.kind === filter,
              )
              .map((c) => (
                <tr key={c.no}>
                  <td>
                    <div className="flex">
                      <span className="thumb">
                        <Sign
                          id={d.rows.find((i) => i.no === c.no)!.sign}
                          no={c.no}
                        />
                      </span>
                      #{c.no}
                    </div>
                  </td>
                  {[c.before, c.after].map((v, j) => (
                    <td key={j}>
                      {v ? labels[v.label] + " · r" + v.revision : "—"}
                    </td>
                  ))}
                  <td>
                    <mark>{c.kind}</mark>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function download(id: number, v: Release) {
  const lines = [
    "dataset_id,image_no,image_sha256,revision_no,label",
    ...Object.entries(v.items).map(([n, i]) =>
      [
        id,
        n,
        photos?.hashes[Number(n) - 1] ?? "",
        i.revision,
        '"' + labels[i.label].replaceAll('"', '""') + '"',
      ].join(","),
    ),
  ];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([lines.join("\n") + "\n"], { type: "text/csv" }),
  );
  a.download = "demo-" + id + "-v" + v.no + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const root = createRoot(document.getElementById("root")!);
loadPhotos()
  .then(() => {
    if (photos) {
      labels.splice(0, labels.length, ...photos.labels);
      storage = "labelforge.photos." + photos.version;
    }
    root.render(<App />);
  })
  .catch(() =>
    root.render(
      <section>
        Photo catalog unavailable. Check the dataset and reload.
      </section>,
    ),
  );
