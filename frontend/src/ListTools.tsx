import { useEffect, useState } from "react";
import { listPath } from "./api";
import { SearchBox, useGet } from "./ui";

export function useList<T>(
  base: string,
  fields: Record<string, string>,
  hint: string,
  filters: Record<string, string> = {},
  resetFilters?: () => void,
) {
  const first = Object.keys(fields)[0];
  const [input, set] = useState(""),
    [q, search] = useState(""),
    [sort, by] = useState(first),
    [order, direction] = useState<"asc" | "desc">("asc");
  useEffect(() => {
    const timer = setTimeout(() => search(input), 350);
    return () => clearTimeout(timer);
  }, [input]);
  const path = listPath(base, q, sort, order, filters);
  const result = useGet<T[]>(path);
  const tools = (
    <div className="flex tools list-controls">
      <SearchBox value={input} set={set} hint={hint} />
      <select
        aria-label="Sort by"
        value={sort}
        onChange={(e) => by(e.target.value)}
      >
        {Object.entries(fields).map(([key, label]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
      <button onClick={() => direction(order === "asc" ? "desc" : "asc")}>
        {order === "asc" ? "↑ Ascending" : "↓ Descending"}
      </button>
      <button
        onClick={() => {
          set("");
          search("");
          by(first);
          direction("asc");
          resetFilters?.();
        }}
      >
        Reset
      </button>
    </div>
  );
  return { ...result, tools, path };
}
