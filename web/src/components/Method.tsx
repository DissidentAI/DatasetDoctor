import { bytes, integer } from "../format";
import { useStrings } from "../strings";
import type { Report } from "../types";

export function Method({ report }: { report: Report }) {
  const { t, lang } = useStrings();
  const { limits, parquet, coverage } = report;
  const first = parquet.footers[0];
  // Ten row requests say the same thing: one line each, unless their outcome differs.
  const lines = [...Map.groupBy(report.sources, (s) => `${s.name}|${s.state}`).values()].map((list) => ({
    name: list[0].name, state: list[0].state, n: list.length, http: list[0].http,
    ms: Math.max(...list.map((s) => s.ms)), bytes: list.reduce((sum, s) => sum + s.bytes, 0),
  }));
  return (
    <section className="method" aria-labelledby="method-title">
      <h2 id="method-title">{t.method}</h2>
      <div className="method-grid">
        <div>
          <p>{t.methodText(integer(limits.sample_windows * limits.window_rows, lang), bytes(limits.max_bytes, lang), integer(limits.audit_deadline_s, lang))}</p>
          <ul>{t.limits.map((l) => <li key={l}>{l}</li>)}</ul>
          {first && <p>{t.parquetLine(integer(parquet.files, lang), integer(first.row_groups, lang), first.compression.join(", ") || "?")}</p>}
          <dl className="stamp">
            {report.dataset.revision && <div><dt>{t.revision}</dt><dd className="code">{report.dataset.revision.slice(0, 12)}</dd></div>}
            <div><dt>{t.generated}</dt><dd>{new Date(report.generated_at).toLocaleString(lang === "fr" ? "fr-FR" : "en-US", { dateStyle: "medium", timeStyle: "short" })}</dd></div>
          </dl>
        </div>
        <div className="table-scroll">
          <table>
            <caption>{t.methodRead}</caption>
            <thead><tr><th scope="col">{t.source}</th><th scope="col">{t.result}</th><th scope="col">{t.time}</th><th scope="col">{t.volume}</th></tr></thead>
            <tbody>
              {lines.map((s) => (
                <tr key={s.name + s.state} className={s.state === "ok" ? "" : "bad"}>
                  <th scope="row">{t.stepNames[s.name] ?? s.name}{s.n > 1 && ` × ${s.n}`}</th>
                  <td>{t.states[s.state] ?? s.state}{s.state !== "ok" && s.http ? ` (HTTP ${s.http})` : ""}</td>
                  <td className="num">{integer(s.ms, lang)} ms</td>
                  <td className="num">{bytes(s.bytes, lang)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot><tr><th scope="row">{integer(coverage.requests, lang)} {t.requests}</th><td /><td className="num">{integer(coverage.duration_ms, lang)} ms</td><td className="num">{bytes(coverage.bytes_read, lang)}</td></tr></tfoot>
          </table>
        </div>
      </div>
    </section>
  );
}
