import type { Progress } from "../audit";
import { bytes, compact, integer } from "../format";
import { useStrings } from "../strings";
import type { Ref } from "../types";
import { Core } from "./Core";
import { DatasetName } from "./DatasetName";

const ORDER = ["hub", "splits", "is-valid", "size", "readme", "info", "statistics", "parquet", "footer", "rows"];

export function Running({ target, progress }: { target: Ref; progress: Progress }) {
  const { t, lang } = useStrings();
  const id = progress.id ?? target.dataset.replace(/^https?:\/\/[^/]+\/datasets\//, "").replace(/[/?#]+$/, "");
  return (
    <section className="running" aria-busy="true">
      <p className="running-label" role="status">{t.checking}</p>
      <DatasetName id={id} />
      <Core rows={progress.rows} windows={progress.windows} statsRows={progress.statsRows} scanning />
      <p className="running-count">
        <span>{t.readSoFar}</span> <strong>{bytes(progress.bytes, lang)}</strong>
        {progress.rows !== null && <span className="running-total">{compact(progress.rows, lang)} {t.rows}</span>}
      </p>
      <ul className="steps">
        {ORDER.map((name) => {
          const rows = name === "rows";
          const seen = progress.steps.filter((s) => s.name === name || (rows && s.name === "row-groups"));
          const last = seen.at(-1);
          const read = progress.windows.reduce((n, w) => n + (w.state === "ok" ? w.rows : 0), 0);
          const bad = rows ? (last?.state === "ok" ? undefined : last) : seen.find((s) => s.state !== "ok");
          return (
            <li key={name} className={!last ? "waiting" : bad ? "bad" : "ok"}>
              <span>{t.stepNames[name]}{rows && read > 0 && ` (${integer(read, lang)})`}</span>
              <span>{last ? t.states[bad?.state ?? last.state] ?? last.state : t.states.waiting}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
