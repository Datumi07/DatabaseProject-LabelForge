import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { status, type Dataset } from "./model";
import { fileName, photoUrl } from "./photos";

export function Gallery({
  d,
  open,
}: {
  d: Dataset;
  open: (n: number, actor: number) => void;
}) {
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const filtered = d.rows.filter((i) => fileName(i.no).includes(query.trim()));
  const pages = Math.ceil(filtered.length / 40);
  const item = d.rows.find((i) => i.no === selected);
  return (
    <section>
      <div className="between tools">
        <input
          type="search"
          placeholder="Find image by number"
          aria-label="Find image"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setPage(0);
          }}
        />
        <div className="flex">
          <b>{filtered.length} images</b>
          <button
            title="Previous page"
            disabled={!page}
            onClick={() => setPage(page - 1)}
          >
            <ChevronLeft />
          </button>
          {pages ? page + 1 : 0} / {pages}
          <button
            title="Next page"
            disabled={page + 1 >= pages}
            onClick={() => setPage(page + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
      <div className="photo-grid">
        {filtered.slice(page * 40, page * 40 + 40).map((i) => (
          <button key={i.no} onClick={() => setSelected(i.no)}>
            <img src={photoUrl(i.no)} alt={fileName(i.no)} />
            <span>
              #{i.no} · {status(i)}
            </span>
          </button>
        ))}
      </div>
      {item && (
        <dialog
          ref={(el) => {
            if (el && !el.open) el.showModal();
          }}
          onCancel={() => setSelected(0)}
        >
          <div className="between">
            <b>{fileName(item.no)}</b>
            <button onClick={() => setSelected(0)}>Close</button>
          </div>
          <img
            className="large-photo"
            src={photoUrl(item.no)}
            alt={fileName(item.no)}
          />
          {item.votes.includes(null) ? (
            <button
              className="primary wide"
              onClick={() => open(item.no, item.pair[item.votes.indexOf(null)])}
            >
              Annotate image
            </button>
          ) : (
            <p>{status(item)}</p>
          )}
        </dialog>
      )}
    </section>
  );
}
