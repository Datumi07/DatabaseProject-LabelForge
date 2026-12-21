import { useState, useEffect, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, X, Search } from "lucide-react";
import {
  imagePath,
  transport,
  message,
  request,
  type Scope,
  type Label,
} from "./api";
export const human = (s: string) =>
  s
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
export const stamp = (s: string) =>
  new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : s + "Z").toLocaleString();
export const nameOf = (ls: Label[], id: number | null) =>
  ls.find((l) => l.label_id === id)?.label_name ?? "—";
export function useRead<T>(key: string, read: (s: AbortSignal) => Promise<T>) {
  const [state, set] = useState<{ key: string; data?: T; error?: string }>();
  useEffect(() => {
    const c = new AbortController();
    read(c.signal)
      .then((data) => {
        if (!c.signal.aborted) set({ key, data });
      })
      .catch((e) => {
        if (!c.signal.aborted) set({ key, error: message(e) });
      });
    return () => c.abort();
  }, [key]);
  return state?.key === key ? state : { key };
}
export function useGet<T>(path: string) {
  return useRead<T>(path, (s) => request<T>(path, s));
}
export function useAction() {
  const [busy, wait] = useState(false),
    [error, fail] = useState("");
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(message(e));
    } finally {
      wait(false);
    }
  }
  return { busy, run, error };
}
export function Pending({ error }: { error?: string }) {
  return (
    <section role={error ? "alert" : "status"}>{error || "Loading…"}</section>
  );
}
export function Badge({ value }: { value: string }) {
  return <span className={"badge " + value}>{human(value)}</span>;
}
export function Photo({
  d,
  no,
  ready,
  zoom = 1,
}: {
  d: Scope;
  no: number;
  ready?: () => void;
  zoom?: number;
}) {
  const path = imagePath(d, no) + "/content";
  const [url, set] = useState(""),
    [err, fail] = useState("");
  useEffect(() => {
    const c = new AbortController();
    let src = "";
    set("");
    fail("");
    transport(path, c.signal)
      .then(async (res) => {
        const blob = await res.blob();
        if (blob.type !== "image/png") throw Error();
        if (!c.signal.aborted) {
          src = URL.createObjectURL(blob);
          set(src);
        }
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(message(e));
      });
    return () => {
      c.abort();
      if (src) URL.revokeObjectURL(src);
    };
  }, [path]);
  return err ? (
    <small role="alert">{err}</small>
  ) : url ? (
    <img
      className="photo"
      alt={"Image #" + no}
      style={{ width: zoom * 100 + "%" }}
      onLoad={ready}
      onError={() => fail("Missing image")}
      src={url}
    />
  ) : (
    <span>…</span>
  );
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  return (
    <dialog
      aria-label={title}
      ref={(el) => {
        if (el && !el.open) el.showModal();
      }}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <div className="between">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function SearchBox({
  value,
  set,
  hint = "Search",
}: {
  value: string;
  set: (s: string) => void;
  hint?: string;
}) {
  return (
    <label className="find">
      <Search size={16} />
      <input
        type="search"
        placeholder={hint}
        aria-label={hint}
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );
}
export function Paged<T>({
  rows,
  render,
  size = 12,
}: {
  rows: T[];
  render: (items: T[]) => ReactNode;
  size?: number;
}) {
  const [page, pick] = useState(0);
  const pages = Math.ceil(rows.length / size),
    p = Math.min(page, pages - 1);
  if (!rows.length) return <p className="empty">No matching records.</p>;
  return (
    <>
      {render(rows.slice(p * size, (p + 1) * size))}
      {pages > 1 && (
        <div className="flex tools">
          <button
            disabled={!p}
            aria-label="Previous page"
            onClick={() => pick(p - 1)}
          >
            <ChevronLeft />
          </button>
          {p + 1} / {pages}
          <button
            disabled={p === pages - 1}
            aria-label="Next page"
            onClick={() => pick(p + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      )}
    </>
  );
}
export function Table({
  head,
  children,
}: {
  head: string[];
  children: ReactNode;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {head.map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export type Member = {
  user_id: number;
  email: string;
  project_role: string;
  is_active: boolean;
};
