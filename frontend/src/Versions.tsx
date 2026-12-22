import { useState } from "react";
import { Download, ArrowRight, ArrowLeftRight, Plus } from "lucide-react";
import { request, transport, type Scope } from "./api";
import {
  useGet,
  useAction,
  Photo,
  Pending,
  Table,
  Paged,
  Badge,
  stamp,
  human,
} from "./ui";
type Release = {
  version_no: number;
  published_at: string;
  image_count: number;
  csv_sha256: string;
};
type Decision = { label: string; revision_no: number; source: string };
type Change = {
  image_no: number;
  kind: string;
  before: Decision | null;
  after: Decision | null;
};
export function Versions({
  d,
  compare,
  refresh,
}: {
  d: Scope;
  compare: boolean;
  refresh: () => void;
}) {
  const path = "/datasets/" + d.dataset_id + "/versions";
  const { data, error } = useGet<Release[]>(path);
  const action = useAction();
  if (!data) return <Pending error={error} />;
  if (compare)
    return data.length > 1 ? (
      <Comparison d={d} releases={data} path={path} />
    ) : (
      <section>Publish two versions to compare them.</section>
    );
  return (
    <section>
      <div className="between">
        <h2>{data.length} published versions</h2>
        <button
          className="primary"
          disabled={action.busy || d.status !== "ACTIVE"}
          onClick={() => {
            if (
              confirm(
                "Seal a new version with all eligible approvals? This may include zero images.",
              )
            )
              action.run(async () => {
                await request(path, undefined, {});
                refresh();
              });
          }}
        >
          <Plus />
          Publish version
        </button>
      </div>
      <p>
        Releases preserve approved decisions. Hidden references and open cases
        are excluded.
      </p>
      {action.error && <p role="alert">{action.error}</p>}
      <Table
        head={["Version", "Published", "Images", "CSV SHA-256", "Download"]}
      >
        {data.map((r) => (
          <tr key={r.version_no}>
            <td>V{r.version_no}</td>
            <td>{stamp(r.published_at)}</td>
            <td>{r.image_count}</td>
            <td>
              <code title={r.csv_sha256}>{r.csv_sha256.slice(0, 14)}…</code>
            </td>
            <td>
              <button
                disabled={action.busy}
                onClick={() =>
                  action.run(async () => {
                    const blob = await (
                      await transport(path + "/" + r.version_no + "/csv")
                    ).blob();
                    const a = document.createElement("a");
                    a.href = URL.createObjectURL(blob);
                    a.download =
                      "dataset-" + d.dataset_id + "-v" + r.version_no + ".csv";
                    a.click();
                    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
                  })
                }
              >
                <Download />
                CSV
              </button>
            </td>
          </tr>
        ))}
      </Table>
    </section>
  );
}
function Comparison({
  d,
  releases,
  path,
}: {
  d: Scope;
  releases: Release[];
  path: string;
}) {
  const [before, from] = useState(releases[1].version_no),
    [after, to] = useState(releases[0].version_no),
    [kind, filter] = useState("");
  const { data, error } = useGet<Change[]>(
    path + "/compare?before=" + before + "&after=" + after,
  );
  const select = (v: number, set: (n: number) => void, title: string) => (
    <label>
      {title}
      <select
        aria-label={title}
        value={v}
        onChange={(e) => {
          const n = +e.target.value;
          if (n === before || n === after) {
            from(after);
            to(before);
          } else set(n);
          filter("");
        }}
      >
        {releases.map((r) => (
          <option value={r.version_no} key={r.version_no}>
            V{r.version_no} · {r.image_count} images
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <section>
      <div className="flex tools compare">
        {select(before, from, "Before")}
        <button
          aria-label="Swap versions"
          onClick={() => {
            from(after);
            to(before);
            filter("");
          }}
        >
          <ArrowLeftRight />
        </button>
        {select(after, to, "After")}
      </div>
      {!data ? (
        <Pending error={error} />
      ) : (
        <>
          <div className="flex tools">
            {["", "CHANGED", "ADDED", "REMOVED"].map((k) => (
              <button
                key={k}
                className={k === kind ? "selected" : ""}
                onClick={() => filter(k)}
              >
                {human(k || "ALL DIFFERENCES")} ·{" "}
                {data.filter((c) => !k || c.kind === k).length}
              </button>
            ))}
          </div>
          <Paged
            key={[before, after, kind].join("-")}
            rows={data.filter((c) => !kind || c.kind === kind)}
            render={(rows) => (
              <Table head={["Image", "V" + before, "", "V" + after, "Change"]}>
                {rows.map((c) => (
                  <tr key={c.image_no}>
                    <td>
                      <div className="flex">
                        <span className="thumb">
                          <Photo d={d} no={c.image_no} />
                        </span>
                        #{c.image_no}
                      </div>
                    </td>
                    <td>
                      <Value item={c.before} />
                    </td>
                    <td>
                      <ArrowRight size={16} />
                    </td>
                    <td>
                      <Value item={c.after} />
                    </td>
                    <td>
                      <Badge value={c.kind} />
                    </td>
                  </tr>
                ))}
              </Table>
            )}
          />
        </>
      )}
    </section>
  );
}
function Value({ item }: { item: Decision | null }) {
  return item ? (
    <>
      <b>{item.label}</b>
      <small>
        r{item.revision_no} · {human(item.source)}
      </small>
    </>
  ) : (
    "—"
  );
}
