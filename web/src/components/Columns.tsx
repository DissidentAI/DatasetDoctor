import { useMemo, useState } from "react";
import { compact, integer, percent } from "../format";
import { useStrings } from "../strings";
import type { ColumnStats, Report } from "../types";
import { Distribution, Spark } from "./Distribution";
import { StatusIcon } from "./StatusIcon";

const FIRST = 14;

export function Columns({ report }: { report: Report }) {
  const { t, lang } = useStrings();
  const stats = useMemo(() => new Map(report.statistics.columns.map((c) => [c.name, c])), [report]);
  // Open on a column with something to say: one flagged in the statistics, else the first with a chart.
  const [selected, setSelected] = useState<string | null>(() => {
    const drawable = (name: string) => { const s = stats.get(name); return !!(s?.histogram || s?.frequencies); };
    const flagged = report.checks.filter((c) => c.status === "warning" && c.group === "completeness").flatMap((c) => c.columns);
    return flagged.find(drawable) ?? report.columns.find((c) => drawable(c.name))?.name ?? null;
  });
  const [all, setAll] = useState(false);
  const limit = report.columns.length <= FIRST + 3 ? report.columns.length : FIRST;
  const { columns } = report;
  if (!columns.length) return null;

  const kinds = Object.entries(Object.groupBy(columns, (c) => c.kind)).map(([kind, list]) => [kind, list!.length] as const).sort((a, b) => b[1] - a[1]);
  const missing = report.statistics.columns.filter((c) => (c.nan_proportion ?? 0) > 0).sort((a, b) => b.nan_proportion! - a.nan_proportion!);
  // Official statistics count "?" or "N/A" as real values, so say it next to the chart.
  const hidden = report.checks.find((c) => c.id === "sample.placeholders" && c.status === "warning");
  const shown = all ? columns : columns.slice(0, limit);
  const chosen = selected ? stats.get(selected) : undefined;

  return (
    <section className="columns" aria-labelledby="columns-title">
      <h2 id="columns-title">{t.columnsTitle}</h2>
      {report.statistics.state !== "ok" ? <p className="notice">{t.columnsNone}</p>
        : report.statistics.partial && report.statistics.rows !== null && <p className="notice">{t.columnsStats(compact(report.statistics.rows, lang))}</p>}
      <div className="overview">
        <section className="panel">
          <h3>{t.types}</h3>
          <ul className="bars">
            {kinds.map(([kind, n]) => <Bar key={kind} label={t.kinds[kind] ?? kind} share={n / columns.length} value={integer(n, lang)} />)}
          </ul>
        </section>
        {report.statistics.state === "ok" && (
          <section className="panel">
            <h3>{t.missing}</h3>
            {missing.length === 0 ? <p>{t.noMissing}</p> : (
              <ul className="bars">
                {missing.slice(0, 6).map((c) => <Bar key={c.name} code label={c.name} share={c.nan_proportion!} value={percent(c.nan_proportion!, lang)} />)}
              </ul>
            )}
            {hidden && <p className="aside"><StatusIcon status="warning" />{hidden.finding}</p>}
          </section>
        )}
      </div>
      <div className="explorer">
        <div className="column-list">
          <table>
            <thead><tr><th scope="col">{t.column}</th><th scope="col">{t.type}</th><th scope="col">{t.missingShare}</th><th scope="col">{t.distribution}</th></tr></thead>
            <tbody>
              {shown.map((c) => {
                const s: ColumnStats | undefined = stats.get(c.name);
                return (
                  <tr key={c.name} className={selected === c.name ? "selected" : ""} onClick={() => setSelected(c.name)}>
                    <th scope="row"><button type="button" aria-pressed={selected === c.name}>{c.name}</button></th>
                    <td className="type">{c.type}</td>
                    <td className="num">{s?.nan_proportion === undefined ? "" : percent(s.nan_proportion, lang)}</td>
                    <td>{s && <Spark stats={s} />}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {!all && columns.length > limit && <button type="button" className="secondary more" onClick={() => setAll(true)}>{t.moreColumns(columns.length - limit)}</button>}
        </div>
        <div className="panel detail">
          {selected && chosen ? <Distribution key={selected} stats={chosen} /> : <p>{selected ? t.noDistribution : t.chooseColumn}</p>}
        </div>
      </div>
    </section>
  );
}

function Bar({ label, share, value, code }: { label: string; share: number; value: string; code?: boolean }) {
  return (
    <li>
      <span className={code ? "bar-label code" : "bar-label"} title={label}>{label}</span>
      <span className="bar-track"><span style={{ transform: `scaleX(${Math.max(share, 0.004)})` }} /></span>
      <span className="bar-value">{value}</span>
    </li>
  );
}
