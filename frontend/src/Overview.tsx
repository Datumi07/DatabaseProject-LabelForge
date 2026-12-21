import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  Images,
  CheckCircle2,
  ScanLine,
  ClipboardCheck,
  ArrowRight,
} from "lucide-react";
import { useState } from "react";
import { dateKey, status, labels, type Dataset } from "./model";
import { Sign } from "./Sign";
import { photos, fileName } from "./photos";

const colors = ["#6058e8", "#28b69a", "#ffae49", "#dce2ef"];
export function Overview({
  d,
  go,
  analytics = false,
}: {
  d: Dataset;
  go: (page: string) => void;
  analytics?: boolean;
}) {
  const [days, setDays] = useState(7);
  const states = ["Approved", "Assigned", "In review", "Unassigned"];
  const stats = states.map((name) => ({
    name,
    value: d.rows.filter((i) => status(i) === name).length,
  }));
  const [approved, assigned, review] = stats.map((s) => s.value);
  const n = d.rows.length;
  const percent = Math.round((approved / n) * 100);
  const trend = Array.from({ length: days }, (_, j) => {
    const date = dateKey(j - days + 1);
    return {
      date: new Date(date + "T12:00").toLocaleDateString("en-US", {
        day: "numeric",
        month: "short",
      }),
      Approved: d.rows.filter((i) => !i.open && i.day && i.day <= date).length,
    };
  });
  const cards = [
    {
      icon: Images,
      title: "Total images",
      value: n,
      caption: labels.length + " label classes",
    },
    {
      icon: CheckCircle2,
      title: "Approved",
      value: approved,
      caption: percent + "% of dataset",
    },
    {
      icon: ScanLine,
      title: "Assigned",
      value: assigned,
      caption: "Awaiting submissions",
    },
    {
      icon: ClipboardCheck,
      title: "In review",
      value: review,
      caption: "Awaiting decisions",
    },
  ];
  const pairs = d.rows.filter(
    (i) => i.votes.length === 2 && !i.votes.includes(null),
  );
  const matches = pairs.filter((i) => i.votes[0] === i.votes[1]).length;
  return (
    <>
      <div className="cards">
        {cards.map(({ title, value, icon: Icon, caption }, j) => (
          <section key={title}>
            <div className="flex">
              <span className={"tile t" + j}>
                <Icon size={19} />
              </span>
              {title}
            </div>
            <strong>{value}</strong>
            <small>{caption}</small>
          </section>
        ))}
      </div>
      {photos && !analytics && (
        <section className="preview">
          <div className="between">
            <h2>Traffic sign photos</h2>
            <button className="link" onClick={() => go("Images")}>
              Browse all {n}
              <ArrowRight />
            </button>
          </div>
          <div className="strip">
            {d.rows.slice(0, 8).map((i) => (
              <Sign key={i.no} id={i.sign} no={i.no} />
            ))}
          </div>
        </section>
      )}
      <div className="charts">
        <section>
          <div className="between">
            <h2>Approval progress</h2>
            <select
              aria-label="Time period"
              value={days}
              onChange={(e) => setDays(+e.target.value)}
            >
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
            </select>
          </div>
          <div className="plot">
            <ResponsiveContainer>
              <AreaChart
                data={trend}
                margin={{ top: 12, right: 23, left: -20, bottom: 0 }}
              >
                <defs>
                  <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={colors[0]} stopOpacity=".24" />
                    <stop
                      offset="100%"
                      stopColor={colors[0]}
                      stopOpacity=".015"
                    />
                  </linearGradient>
                </defs>
                <CartesianGrid
                  vertical={false}
                  strokeDasharray="4 4"
                  stroke="#e6e9f3"
                />
                <XAxis
                  dataKey="date"
                  tickMargin={12}
                  axisLine={false}
                  tickLine={false}
                  minTickGap={18}
                />
                <YAxis
                  axisLine={false}
                  tickLine={false}
                  allowDecimals={false}
                />
                <Tooltip />
                <Area
                  isAnimationActive={false}
                  type="monotone"
                  dataKey="Approved"
                  stroke={colors[0]}
                  strokeWidth={3}
                  fill="url(#fill)"
                  dot={{ r: 3.5, strokeWidth: 2, fill: "white" }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section>
          <h2>Image status</h2>
          <div className="donut">
            <div className="ring">
              <PieChart width={166} height={166}>
                <Pie
                  data={stats}
                  dataKey="value"
                  innerRadius={62}
                  outerRadius={80}
                  startAngle={90}
                  endAngle={-270}
                  paddingAngle={2}
                  isAnimationActive={false}
                >
                  {stats.map((s, j) => (
                    <Cell key={s.name} fill={colors[j]} />
                  ))}
                </Pie>
              </PieChart>
              <div>
                <strong>{percent}%</strong>
                <small>Approved</small>
              </div>
            </div>
            <div className="legend">
              {stats.map((s, j) => (
                <div className="flex" key={s.name}>
                  <i style={{ background: colors[j] }} />
                  {s.name}
                  <b>{s.value}</b>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
      {analytics ? (
        <section>
          <h2>
            Annotator agreement ·{" "}
            {pairs.length
              ? Math.round((matches / pairs.length) * 100) + "%"
              : "No pairs yet"}
          </h2>
          <p>
            {matches} matching pairs out of {pairs.length} completed pairs
          </p>
          {labels.map((label, j) => (
            <div className="line" key={label}>
              {label}
              <b>
                {
                  d.rows.filter((i) => !i.open && i.decision?.label === j)
                    .length
                }{" "}
                approved
              </b>
            </div>
          ))}
        </section>
      ) : (
        <section>
          <div className="between">
            <h2>Review queue</h2>
            <button className="link" onClick={() => go("Review")}>
              View all <ArrowRight />
            </button>
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Image</th>
                  <th>Annotator A</th>
                  <th>Annotator B</th>
                  <th>Case type</th>
                </tr>
              </thead>
              <tbody>
                {d.rows
                  .filter((i) => i.open)
                  .slice(0, 4)
                  .map((i) => (
                    <tr key={i.no}>
                      <td>
                        <div className="flex">
                          <span className="thumb">
                            <Sign id={i.sign} no={i.no} />
                          </span>
                          {fileName(i.no)}
                        </div>
                      </td>
                      {i.votes.map((v, j) => (
                        <td key={j}>{labels[v!]}</td>
                      ))}
                      <td>
                        <mark>{i.open}</mark>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          {!review && <p>All caught up.</p>}
        </section>
      )}
    </>
  );
}
