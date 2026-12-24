import { useState } from "react";
import {
  Line,
  LineChart,
  Legend,
  Brush,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import {
  Images,
  CheckCircle2,
  ScanLine,
  ClipboardCheck,
  ArrowRight,
} from "lucide-react";
import {
  trendPath,
  type Trend,
  type Period,
  statuses,
  type Scope,
} from "./api";
import type { ManagerView } from "./Manager";
import {
  human,
  nameOf,
  Photo,
  Badge,
  Pending,
  useGet,
  Table,
  type Member,
} from "./ui";
const palette = [
  "#cfd6e6",
  "#ec7690",
  "#918bf5",
  "#529bee",
  "#efab49",
  "#18ae93",
];
function Cards({ items }: { items: [string, number | string, string][] }) {
  const icons = [Images, CheckCircle2, ScanLine, ClipboardCheck];
  return (
    <div className="cards">
      {items.map(([title, value, sub], i) => {
        const Icon = icons[i];
        return (
          <section key={title}>
            <div className="flex">
              <span className={"tile t" + i}>
                <Icon size={19} />
              </span>
              {title}
            </div>
            <strong>{value}</strong>
            <small>{sub}</small>
          </section>
        );
      })}
    </div>
  );
}
function Bars({ chart }: { chart: { name: string; value: number }[] }) {
  return chart.length ? (
    <div className="plot">
      <ResponsiveContainer>
        <BarChart data={chart} margin={{ left: -20, right: 10 }}>
          <CartesianGrid vertical={false} strokeDasharray="4 4" />
          <XAxis
            dataKey="name"
            tickLine={false}
            tickFormatter={(v) => String(v).slice(0, 20)}
          />
          <YAxis allowDecimals={false} axisLine={false} tickLine={false} />
          <Tooltip cursor={{ fill: "#f4f3ff" }} />
          <Bar
            dataKey="value"
            name="Count"
            fill="#655be7"
            maxBarSize={55}
            radius={[6, 6, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  ) : (
    <p className="empty">No data for this selection.</p>
  );
}
type Metrics = {
  images: number;
  approved: number;
  completed_pairs: number;
  agreements: number;
  agreement_rate: number | null;
  audits_resolved: number;
  audit_corrections: number;
  open_reviews: number;
  confused_pairs: { label_a: number; label_b: number; count: number }[];
  reference_results: {
    annotator_id: number;
    evaluated: number;
    correct: number;
  }[];
};
export function Reports({
  d,
  view,
  analytics,
  go,
}: {
  d: Scope;
  view: ManagerView;
  analytics: boolean;
  go: (s: string) => void;
}) {
  const [start, from] = useState(""),
    [end, to] = useState("");
  const qs = new URLSearchParams();
  if (start) qs.set("start", start + "T00:00:00Z");
  if (end) qs.set("end", new Date(Date.parse(end) + 86400000).toISOString());
  const root = "/projects/" + d.project_id;
  const metrics = useGet<Metrics>(root + "/analytics?" + qs);
  const members = useGet<Member[]>(root + "/members");
  const m = metrics.data;
  const label = (id: number) => nameOf(view.labels, id);
  if (analytics)
    return (
      <>
        <section className="between tools">
          <b>Project activity · UTC</b>
          <div className="flex tools">
            <label>
              From{" "}
              <input
                type="date"
                max={end || "9999-12-30"}
                value={start}
                onChange={(e) => from(e.target.value)}
              />
            </label>
            <label>
              Through{" "}
              <input
                type="date"
                min={start}
                max="9999-12-30"
                value={end}
                onChange={(e) => to(e.target.value)}
              />
            </label>
            <button
              onClick={() => {
                from("");
                to("");
              }}
            >
              All time
            </button>
          </div>
        </section>
        {!m ? (
          <Pending error={metrics.error} />
        ) : (
          <>
            <Cards
              items={[
                [
                  "Completed pairs",
                  m.completed_pairs,
                  "Excludes hidden references",
                ],
                [
                  "Agreement",
                  m.agreement_rate === null
                    ? "—"
                    : (100 * m.agreement_rate).toFixed(1) + "%",
                  m.agreements + " matching pairs",
                ],
                ["Resolved audits", m.audits_resolved, "Selected period"],
                ["Audit corrections", m.audit_corrections, "Selected period"],
              ]}
            />

            <div className="charts">
              <section>
                <h2>Frequently confused pairs</h2>
                <Bars
                  chart={m.confused_pairs.map((p) => ({
                    name: label(p.label_a) + " / " + label(p.label_b),
                    value: p.count,
                  }))}
                />
                {m.confused_pairs.map((p) => (
                  <div key={p.label_a + "-" + p.label_b} className="line">
                    {label(p.label_a)} / {label(p.label_b)}
                    <b>{p.count}</b>
                  </div>
                ))}
              </section>
              <section>
                <h2>Reference accuracy</h2>
                <Table head={["Annotator", "Correct", "Score"]}>
                  {m.reference_results.map((r) => (
                    <tr key={r.annotator_id}>
                      <td>
                        {members.data?.find((a) => a.user_id === r.annotator_id)
                          ?.email ?? "#" + r.annotator_id}
                      </td>
                      <td>
                        {r.correct} / {r.evaluated}
                      </td>
                      <td>
                        {r.evaluated
                          ? ((100 * r.correct) / r.evaluated).toFixed(1) + "%"
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </Table>
                {!m.reference_results.length && (
                  <p>
                    Accuracy unavailable. No verified reference checks in this
                    period. Check the date range or register verified references
                    before assigning images.
                  </p>
                )}
              </section>
            </div>
            <section>
              <h2>Current project backlog</h2>
              <p>
                {m.approved} of {m.images} approved · {m.open_reviews} open
                reviews across all datasets
              </p>
            </section>
          </>
        )}
        <Trends project={d.project_id} />
      </>
    );
  const stats = statuses.map((s) => ({
    name: human(s),
    value: view.rows.filter((r) => r.workflow_status === s).length,
  }));
  const n = view.rows.length,
    approved = stats[5].value,
    percent = n ? Math.round((100 * approved) / n) : 0;
  return (
    <>
      <Cards
        items={[
          [
            "Total images",
            n,
            view.labels.filter((l) => l.is_active).length + " active labels",
          ],
          ["Approved", approved, percent + "% complete"],
          ["In progress", stats[3].value, "One annotation received"],
          ["In review", stats[4].value, "Awaiting a decision"],
        ]}
      />
      <div className="charts">
        <section>
          <h2>Approved labels</h2>
          <p>Current dataset</p>
          <Bars
            chart={view.labels
              .map((l) => ({
                name: l.label_name,
                value: view.rows.filter(
                  (r) =>
                    r.workflow_status === "APPROVED" &&
                    r.approved_label_id === l.label_id,
                ).length,
              }))
              .filter((l) => l.value > 0)}
          />
        </section>
        <section>
          <h2>Workflow status</h2>
          <div className="donut">
            <div className="ring">
              <PieChart width={166} height={166}>
                <Pie
                  data={stats}
                  dataKey="value"
                  innerRadius={60}
                  outerRadius={80}
                  paddingAngle={2}
                  isAnimationActive={false}
                >
                  {stats.map((s, i) => (
                    <Cell key={s.name} fill={palette[i]} />
                  ))}
                </Pie>
              </PieChart>
              <div>
                <strong>{percent}%</strong>
                <small>Approved</small>
              </div>
            </div>
            <div className="legend">
              {stats.map((s, i) => (
                <div className="flex" key={s.name}>
                  <i style={{ background: palette[i] }} />
                  {s.name}
                  <b>{s.value}</b>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
      <section>
        <div className="between">
          <h2>Image overview</h2>
          <button className="link" onClick={() => go("Images")}>
            All images <ArrowRight />
          </button>
        </div>
        <div className="photo-grid tools">
          {view.rows.slice(0, 6).map((r) => (
            <button key={r.image_no} onClick={() => go("Images")}>
              <Photo d={d} no={r.image_no} />
              <b>#{r.image_no}</b>
              <Badge value={r.workflow_status} />
            </button>
          ))}
        </div>
      </section>
    </>
  );
}

function Trends({ project }: { project: number }) {
  const [period, choose] = useState<Period>("month");
  const { data, error } = useGet<Trend[]>(trendPath(project, period));
  const latest = data?.at(-1);
  const axes = (
    <>
      <CartesianGrid strokeDasharray="3 4" vertical={false} />
      <XAxis dataKey="period" minTickGap={20} tick={{ fontSize: 11 }} />
      <YAxis allowDecimals={false} width={42} />
      <Tooltip />
      <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
      {data && data.length > 24 && (
        <Brush
          dataKey="period"
          height={24}
          startIndex={Math.max(0, data.length - 36)}
          stroke="#496784"
        />
      )}
    </>
  );
  return (
    <section>
      <div className="between tools">
        <h2>Approval trends · Full project history (UTC)</h2>
        <select
          aria-label="Time interval"
          value={period}
          onChange={(e) => choose(e.target.value as Period)}
        >
          <option value="day">Daily</option>
          <option value="month">Monthly</option>
          <option value="year">Yearly</option>
        </select>
      </div>
      {error ? (
        <p role="alert">Approval trends unavailable. {error}</p>
      ) : !data ? (
        <Pending />
      ) : !latest ? (
        <p>No approval activity yet.</p>
      ) : (
        <>
          <p>
            {latest.period} · {latest.initial_approvals} initial approvals ·{" "}
            {latest.corrections} corrections
            {latest.previous_approvals != null &&
              " · " +
                latest.previous_approvals +
                " initial approvals in the previous recorded period"}
          </p>
          <div className="trend-grid">
            <div>
              <h3>Approval Activity</h3>
              <ResponsiveContainer width="100%" height={270}>
                <BarChart data={data}>
                  {axes}
                  <Bar
                    dataKey="initial_approvals"
                    name="Initial approvals"
                    fill="#2963ba"
                    radius={[3, 3, 0, 0]}
                  />
                  <Bar
                    dataKey="corrections"
                    name="Corrections"
                    fill="#d97706"
                    radius={[3, 3, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div>
              <h3>Cumulative Approvals</h3>
              <ResponsiveContainer width="100%" height={270}>
                <LineChart data={data}>
                  {axes}
                  <Line
                    type="linear"
                    dataKey="cumulative_approvals"
                    name="Cumulative approvals"
                    stroke="#087e72"
                    strokeWidth={3}
                    dot={data.length < 32}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
          <small>
            Counts first approvals across all datasets, excluding hidden
            references. Corrections do not add to the total. Current approval
            status is shown in the backlog.
          </small>
        </>
      )}
    </section>
  );
}
