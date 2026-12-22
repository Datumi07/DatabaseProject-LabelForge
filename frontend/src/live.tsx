import { createRoot } from "react-dom/client";
import { useState, useEffect, lazy, Suspense } from "react";
import {
  Layers,
  LayoutDashboard,
  FolderKanban,
  Database,
  Users,
  ScanLine,
  ClipboardCheck,
  GitBranch,
  GitCompare,
  ChartColumn,
  History as Clock,
  LogOut,
  Menu,
  Images,
  RefreshCw,
  Tags,
  UserRound,
  FileClock,
  Undo2,
  ArrowRight,
  Eye,
  EyeOff,
} from "lucide-react";
import {
  archivedMessage,
  message,
  login,
  logout,
  session,
  request,
  loadView,
  type Project,
  type Account,
  type Dataset,
  type Scope,
  type Label,
} from "./api";
import { Catalog, Accounts, Audit } from "./Catalog";
import { Images as Gallery, History } from "./Manager";
import { Versions } from "./Versions";
import { Tasks, Corrections } from "./Tasks";
import { useGet, useRead, Pending, human } from "./ui";
import "./style.css";
import "./live.css";
const Reports = lazy(() =>
  import("./Reports").then((m) => ({ default: m.Reports })),
);
const icons: Record<string, typeof Layers> = {
  Dashboard: LayoutDashboard,
  Projects: FolderKanban,
  Datasets: Database,
  Labels: Tags,
  Images,
  Assignments: Users,
  Annotate: ScanLine,
  Review: ClipboardCheck,
  Corrections: Undo2,
  "Review history": FileClock,
  Versions: GitBranch,
  "Compare versions": GitCompare,
  Analytics: ChartColumn,
  Accounts: UserRound,
  "Audit history": Clock,
};
const logo = (
  <div className="brand">
    <Layers />
    LabelForge
  </div>
);
function App() {
  const [account, set] = useState<{ me: Account; projects: Project[] }>();
  const [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [visible, show] = useState(false);
  function exit(msg = "") {
    logout();
    set(undefined);
    fail(msg);
    show(false);
  }
  useEffect(() => {
    const expired = () => exit("Session expired. Please sign in again.");
    window.addEventListener("session-expired", expired);
    return () => window.removeEventListener("session-expired", expired);
  }, []);
  if (!account)
    return (
      <div className="login live-login">
        <section>
          {logo}
          <h1>Sign in</h1>
          <p>Access your labeling workspace</p>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              wait(true);
              fail("");
              try {
                await login(
                  String(f.get("email")).trim(),
                  String(f.get("password")),
                );
                set(await session(new AbortController().signal));
              } catch (e) {
                exit(
                  e instanceof Error && e.message === "401"
                    ? "Incorrect email or password."
                    : "Cannot connect to the API. Check the server and try again.",
                );
              } finally {
                wait(false);
              }
            }}
          >
            <label>
              Email address
              <input
                name="email"
                autoComplete="username"
                type="email"
                required
                placeholder="you@example.com"
              />
            </label>
            <label>
              Password
              <div className="find">
                <input
                  type={visible ? "text" : "password"}
                  name="password"
                  required
                  autoComplete="current-password"
                  placeholder="Enter your password"
                />
                <button
                  type="button"
                  aria-label={visible ? "Hide password" : "Show password"}
                  onClick={() => show(!visible)}
                >
                  {visible ? <EyeOff /> : <Eye />}
                </button>
              </div>
            </label>
            {error && <p role="alert">{error}</p>}
            <button disabled={busy} className="primary">
              {busy ? "Signing in…" : "Sign in"}
              <ArrowRight />
            </button>
          </form>
        </section>
      </div>
    );
  return <Shell {...account} exit={() => exit()} update={set} />;
}
function Shell({
  me,
  projects,
  exit,
  update,
}: {
  me: Account;
  projects: Project[];
  exit: () => void;
  update: (s: { me: Account; projects: Project[] }) => void;
}) {
  const [drafts, saveDrafts] = useState<import("./Tasks").Drafts>({});
  const [pid, project] = useState(0),
    [did, dataset] = useState(0),
    [page, pick] = useState(""),
    [menu, toggle] = useState(false),
    [version, bump] = useState(0),
    [notice, say] = useState("");
  const p = projects.find((p) => p.project_id === pid) ?? projects[0];
  const role = p?.project_role;
  const items = useRead<Dataset[]>(p?.project_id + ":" + version, (s) =>
    p ? importDatasets(p, s) : Promise.resolve([]),
  );
  const list = items.data ?? [];
  const active = list.find((x) => x.dataset_id === did) ?? list[0];
  const d = active ? { ...active, project_role: role } : undefined;
  const admin = me.is_admin ? ["Accounts", "Audit history"] : [];
  const manager = role === "MANAGER";
  const work = manager
    ? [
        "Dashboard",
        "Projects",
        "Datasets",
        "Labels",
        "Images",
        "Assignments",
        "Review history",
        "Versions",
        "Compare versions",
        "Analytics",
      ]
    : role === "ANNOTATOR"
      ? ["Annotate"]
      : role === "REVIEWER"
        ? ["Review", "Corrections", "Review history"]
        : me.is_admin
          ? ["Projects"]
          : [];
  const pages = [...work, ...admin];
  const current = pages.includes(page)
    ? page
    : me.is_admin && !p
      ? "Audit history"
      : manager && items.data && !d
        ? "Datasets"
        : pages[0];
  function go(name: string) {
    pick(name);
    toggle(false);
    say("");
    window.scrollTo(0, 0);
  }
  function change(id: number) {
    project(id);
    dataset(0);
    go("");
  }
  async function refresh(msg = "Changes saved") {
    try {
      update(await session(new AbortController().signal));
      bump((v) => v + 1);
      say(msg);
    } catch (error) {
      say(message(error));
    }
  }
  const catalog =
    current === "Projects" || current === "Datasets" || current === "Labels";
  return (
    <div className={"live " + (menu ? "show" : "")}>
      {menu && <div className="shade" onClick={() => toggle(false)} />}
      <aside>
        {logo}
        <nav>
          {pages.map((name, j) => {
            const Icon = icons[name];
            return (
              <div key={name}>
                {(j === 0 ||
                  ["Images", "Versions", "Accounts"].includes(name)) && (
                  <label>
                    {name === "Images"
                      ? "Labeling"
                      : name === "Versions"
                        ? "Releases & quality"
                        : name === "Accounts"
                          ? "Administration"
                          : "Workspace"}
                  </label>
                )}
                <button
                  className={name === current ? "active" : ""}
                  onClick={() => go(name)}
                >
                  <Icon />
                  {name}
                </button>
              </div>
            );
          })}
        </nav>
        <div className="profile flex">
          <span className="avatar">{me.email.slice(0, 2).toUpperCase()}</span>
          <div>
            {me.email.split("@")[0]}
            <small>
              {me.is_admin ? "Administrator" : human(role || "Member")}
            </small>
          </div>
          <button title="Sign out" onClick={exit}>
            <LogOut />
          </button>
        </div>
      </aside>
      <main>
        <header>
          <button
            className="mobile"
            aria-label="Navigation"
            onClick={() => toggle(true)}
          >
            <Menu />
          </button>
          {p && (
            <>
              <FolderKanban />
              <select
                aria-label="Project"
                value={p.project_id}
                onChange={(e) => change(+e.target.value)}
              >
                {projects.map((x) => (
                  <option key={x.project_id} value={x.project_id}>
                    {x.name}
                    {x.status === "ARCHIVED" ? " · Archived" : ""}
                  </option>
                ))}
              </select>
            </>
          )}
          {d && (
            <>
              <span>/</span>
              <select
                aria-label="Dataset"
                value={d.dataset_id}
                onChange={(e) => {
                  dataset(+e.target.value);
                  say("");
                }}
              >
                {list.map((x) => (
                  <option key={x.dataset_id} value={x.dataset_id}>
                    {x.name}
                    {x.status === "ARCHIVED" ? " · Archived" : ""}
                  </option>
                ))}
              </select>
            </>
          )}
          <span className="demo">
            {human(role ?? (me.is_admin ? "Admin" : "Member"))}
          </span>
          <button
            title="Refresh data"
            onClick={() => refresh("Data refreshed")}
          >
            <RefreshCw />
          </button>
        </header>
        <article>
          <div className="between title">
            <div>
              <h1>{current || "No membership"}</h1>
              <p>
                {admin.includes(current)
                  ? "Administration"
                  : current === "Analytics"
                    ? p.name + " · Project metrics"
                    : current === "Projects"
                      ? "Managed projects"
                      : p?.name + (d ? " / " + d.name : "")}
              </p>
            </div>
          </div>
          {notice && (
            <button className="notice" onClick={() => say("")}>
              {notice} ×
            </button>
          )}
          <div key={[p?.project_id, d?.dataset_id, current, version].join("-")}>
            {current === "Accounts" ? (
              <Accounts me={me} refresh={refresh} />
            ) : current === "Audit history" ? (
              <Audit />
            ) : !items.data ? (
              <Pending error={items.error} />
            ) : catalog ? (
              <CatalogPane
                kind={current}
                projects={projects}
                datasets={list}
                pid={p?.project_id ?? 0}
                refresh={refresh}
                open={(id) => {
                  if (current === "Projects") {
                    change(id);
                    go("Datasets");
                  } else {
                    dataset(id);
                    go("Dashboard");
                  }
                }}
              />
            ) : !d ? (
              <section>
                No datasets assigned.{" "}
                {manager && (
                  <button className="link" onClick={() => go("Datasets")}>
                    Create a dataset
                  </button>
                )}
              </section>
            ) : (
              <>
                {d.status === "ARCHIVED" && (
                  <section className="archive-note" role="status">
                    {archivedMessage}
                  </section>
                )}
                {!(
                  d.status === "ARCHIVED" &&
                  ["Annotate", "Review", "Corrections"].includes(current)
                ) && (
                  <Workspace
                    reviewerId={me.user_id}
                    drafts={drafts}
                    saveDrafts={saveDrafts}
                    d={d}
                    page={current}
                    go={go}
                    refresh={refresh}
                  />
                )}
              </>
            )}
          </div>
        </article>
      </main>
    </div>
  );
}

function importDatasets(p: Project, s: AbortSignal) {
  return request<Dataset[]>("/projects/" + p.project_id + "/datasets", s).then(
    (rows) => rows.filter((x) => x.project_id === p.project_id),
  );
}
function CatalogPane(props: Omit<Parameters<typeof Catalog>[0], "labels">) {
  const labels = useRead<Label[]>(String(props.pid), (s) =>
    props.kind === "Labels"
      ? request<Label[]>("/projects/" + props.pid + "/labels", s)
      : Promise.resolve([]),
  );
  return labels.data ? (
    <Catalog {...props} labels={labels.data} />
  ) : (
    <Pending error={labels.error} />
  );
}
function Workspace({
  reviewerId,
  drafts,
  saveDrafts,
  d,
  page,
  go,
  refresh,
}: {
  d: Scope;
  reviewerId: number;
  drafts: import("./Tasks").Drafts;
  saveDrafts: (drafts: import("./Tasks").Drafts) => void;
  page: string;
  go: (s: string) => void;
  refresh: (msg?: string) => void;
}) {
  const { data: view, error } = useRead(String(d.dataset_id), (s) =>
    loadView(d, s),
  );
  if (!view) return <Pending error={error} />;
  if (page === "Review history" && view.role !== "ANNOTATOR")
    return <History d={d} view={view} />;
  if (view.role === "REVIEWER" && page === "Corrections")
    return (
      <Corrections
        reviewerId={reviewerId}
        d={d}
        view={view}
        refresh={() => {
          refresh();
          go("Review");
        }}
      />
    );
  if (view.role !== "MANAGER")
    return (
      <Tasks
        drafts={drafts}
        set={saveDrafts}
        d={d}
        view={view}
        refresh={() => refresh("Queue refreshed")}
      />
    );
  if (page === "Images" || page === "Assignments")
    return (
      <Gallery
        d={d}
        view={view}
        assign={page === "Assignments"}
        refresh={refresh}
      />
    );
  if (page === "Versions" || page === "Compare versions")
    return (
      <Versions d={d} compare={page === "Compare versions"} refresh={refresh} />
    );
  return (
    <Suspense fallback={<Pending />}>
      <Reports d={d} view={view} analytics={page === "Analytics"} go={go} />
    </Suspense>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
