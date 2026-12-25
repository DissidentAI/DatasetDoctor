import type { Progress } from "../audit";
import { bytes, compact } from "../format";
import { useStrings } from "../strings";
import type { Ref } from "../types";
import { Core } from "./Core";
import { DatasetName } from "./DatasetName";

const ORDER = ["hub", "splits", "is-valid", "size", "readme", "info", "statistics", "parquet", "rows", "footer"];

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
          const seen = progress.steps.filter((s) => s.name === name);
          const last = seen.at(-1);
          const rows = name === "rows";
          const read = seen.filter((s) => s.state === "ok").length;
          const bad = rows ? (last?.state === "ok" ? undefined : last) : seen.find((s) => s.state !== "ok");
          return (
            <li key={name} className={!last ? "waiting" : bad ? "bad" : "ok"}>
              <span>{t.stepNames[name]}{rows && read > 0 && ` (${read}/10)`}</span>
              <span>{last ? t.states[bad?.state ?? last.state] ?? last.state : t.states.waiting}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
