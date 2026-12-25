import { useState } from "react";
import { compact, decimal, edge, integer } from "../format";
import { useStrings } from "../strings";
import type { ColumnStats } from "../types";

/** Counts spanning more than three orders of magnitude are unreadable on a linear scale. */
function isSkewed(counts: number[]): boolean {
  const filled = counts.filter((n) => n > 0);
  return filled.length > 1 && Math.max(...filled) / Math.min(...filled) > 1000;
}

function height(count: number, max: number, log: boolean): number {
  if (!count) return 0;
  return log ? (Math.log10(count) + 0.35) / (Math.log10(max) + 0.35) : count / max;
}

export function Spark({ stats }: { stats: ColumnStats }) {
  const counts = stats.histogram?.hist ?? stats.frequencies?.map(([, n]) => n) ?? [];
  if (!counts.length) return null;
  const max = Math.max(...counts, 1);
  const log = isSkewed(counts);
  const step = 64 / counts.length;
  return (
    <svg className="spark" viewBox="0 0 64 18" preserveAspectRatio="none" aria-hidden="true">
      {counts.map((n, i) => {
        const h = n ? Math.max(1, height(n, max, log) * 18) : 0;
        return <rect key={i} x={i * step} y={18 - h} width={Math.max(0.5, step - 1)} height={h} />;
      })}
    </svg>
  );
}

export function Distribution({ stats }: { stats: ColumnStats }) {
  const { t, lang } = useStrings();
  const counts = stats.histogram?.hist ?? [];
  const [log, setLog] = useState(() => isSkewed(counts));
  const [table, setTable] = useState(false);
  const [active, setActive] = useState<number | null>(null);
  const media = ["image", "audio", "video"].includes(stats.type);
  const title = media ? t.hist.media : stats.type === "string_text" ? t.hist.length : stats.type === "list" ? t.hist.items
    : stats.type === "datetime" ? t.hist.time : stats.frequencies ? t.hist.label : t.hist.value;
  const edges = stats.histogram?.bin_edges ?? [];
  const max = Math.max(...counts, 1);
  const range = (i: number) => {
    const from = edge(edges[i], lang), to = edge(edges[Math.min(i + 1, edges.length - 1)], lang);
    return from === to ? from : `${from} – ${to}`;
  };
  const summary = (["min", "median", "mean", "max", "n_unique"] as const).filter((k) => stats[k] !== undefined);

  return (
    <div className="distribution">
      <header>
        <h3 className="code">{stats.name}</h3>
        <p>{title}</p>
        {counts.length > 0 && (
          <div className="chart-tools">
            <button type="button" aria-pressed={log} onClick={() => setLog(!log)}>{log ? t.linear : t.logScale}</button>
            <button type="button" aria-pressed={table} onClick={() => setTable(!table)}>{table ? t.asChart : t.asTable}</button>
          </div>
        )}
      </header>
      {stats.frequencies ? (
        <ul className="bars">
          {stats.frequencies.map(([label, n]) => (
            <li key={label}>
              <span className="bar-label" title={label}>{label || "\u00a0"}</span>
              <span className="bar-track"><span style={{ transform: `scaleX(${Math.max(n / Math.max(...stats.frequencies!.map((f) => f[1]), 1), 0.004)})` }} /></span>
              <span className="bar-value">{integer(n, lang)}</span>
            </li>
          ))}
          {!!stats.frequencies_hidden && <li className="rest"><span className="bar-label">{t.others(stats.frequencies_hidden)}</span><span /><span className="bar-value">{integer(stats.frequencies_other ?? 0, lang)}</span></li>}
        </ul>
      ) : counts.length === 0 ? <p>{t.noDistribution}</p> : table ? (
        <table className="hist-table">
          <thead><tr><th scope="col">{t.range}</th><th scope="col">{t.count}</th></tr></thead>
          <tbody>{counts.map((n, i) => <tr key={i}><td>{range(i)}</td><td className="num">{integer(n, lang)}</td></tr>)}</tbody>
        </table>
      ) : (
        <div className="hist" onPointerLeave={() => setActive(null)}>
          <div className="hist-readout" aria-live="polite">
            {active !== null && <><strong>{integer(counts[active], lang)}</strong> <span>{range(active)}</span></>}
          </div>
          <div className="hist-plot">
            {counts.map((n, i) => (
              <button key={i} type="button" className={active === i ? "bin active" : "bin"} aria-label={`${range(i)}: ${integer(n, lang)} ${t.rows}`}
                onPointerEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
                {(n === max || counts.length <= 10) && <span className="bin-label">{compact(n, lang)}</span>}
                <span className="bin-bar" style={{ height: n ? `max(2px, ${height(n, max, log) * 100}%)` : "0" }} />
              </button>
            ))}
          </div>
          <div className="hist-axis"><span>{edge(edges[0], lang)}</span><span>{edge(edges.at(-1), lang)}</span></div>
          {log && <p className="hist-note">{t.scaleNote}</p>}
        </div>
      )}
      {summary.length > 0 && (
        <dl className="summary">
          {summary.map((k) => <div key={k}><dt>{t.stats[k]}</dt><dd>{typeof stats[k] === "number" ? decimal(stats[k], lang) : edge(stats[k], lang)}</dd></div>)}
        </dl>
      )}
    </div>
  );
}
