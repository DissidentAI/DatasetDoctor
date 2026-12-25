import { useRef, useState } from "react";
import { bytes, compact, integer, percent } from "../format";
import { useStrings } from "../strings";
import type { Ref, Report, Status } from "../types";
import { Columns } from "./Columns";
import { Core } from "./Core";
import { DatasetName } from "./DatasetName";
import { AllChecks, Attention } from "./Findings";
import { Method } from "./Method";
import { Share } from "./Share";

export function ReportView({ report, onOpen, onAgain }: { report: Report; onOpen: (ref: Ref) => void; onAgain: () => void }) {
  const { t, lang } = useStrings();
  const { dataset, size, coverage, selection } = report;
  const [filter, setFilter] = useState<Status | null>(null);
  const list = useRef<HTMLElement>(null);
  const show = (status: Status) => {
    setFilter(status);
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    list.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  };
  const configs = [...new Set(selection.available.map((s) => s.config))];
  const splits = selection.available.filter((s) => s.config === selection.config).map((s) => s.split);
  const read = bytes(coverage.bytes_read, lang);

  return (
    <article className="report">
      <header className="report-head">
        <DatasetName id={dataset.id} />
        <div className="report-line">
        <ul className="facts">
          {size.rows !== null && <li><strong>{compact(size.rows, lang)}</strong> {t.rows}{size.rows_estimated && ` (${t.estimated})`}</li>}
          {size.dataset_bytes !== null && <li><strong>{bytes(size.dataset_bytes, lang)}</strong></li>}
          {size.columns !== null && <li><strong>{integer(size.columns, lang)}</strong> {t.columns}</li>}
          <li>{dataset.license.length ? <>{t.license} <strong>{dataset.license.join(", ")}</strong></> : t.noLicense}</li>
          {dataset.last_modified && <li>{t.updated} <time dateTime={dataset.last_modified}>{new Date(dataset.last_modified).toLocaleDateString(lang === "fr" ? "fr-FR" : "en-US", { dateStyle: "medium" })}</time></li>}
        </ul>
          <div className="actions">
            <a className="secondary" href={dataset.url} target="_blank" rel="noopener">{t.viewOnHub}</a>
            {dataset.parquet_explorer_url && <a className="secondary" href={dataset.parquet_explorer_url} target="_blank" rel="noopener">{t.openExplorer}</a>}
            <button type="button" className="secondary" onClick={onAgain}>{t.again}</button>
          </div>
        </div>
        {(configs.length > 1 || splits.length > 1) && (
          <div className="selection">
            {configs.length > 1 && (
              <label>{t.subset}
                <select value={selection.config ?? ""} onChange={(e) => onOpen({ dataset: dataset.id, config: e.target.value })}>
                  {configs.map((c) => <option key={c}>{c}</option>)}
                </select>
              </label>
            )}
            {splits.length > 1 && (
              <label>{t.split}
                <select value={selection.split ?? ""} onChange={(e) => onOpen({ dataset: dataset.id, config: selection.config ?? undefined, split: e.target.value })}>
                  {splits.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
            )}
          </div>
        )}
        {report.degraded.length > 0 && <p className="notice" role="status">{report.degraded.every((s) => s === "rate_limited") ? t.throttled : t.degraded}</p>}
        {size.rows !== null && size.rows > 0 && (
          <div className="report-core">
            <Core legend rows={size.rows} windows={coverage.windows} statsRows={coverage.stats_rows} statsPartial={coverage.stats_partial} fullRead={coverage.full_read} />
            <p>
              <span>{coverage.full_read ? t.allRead(integer(coverage.sampled_rows, lang))
                : `${t.sampledOf(integer(coverage.sampled_rows, lang), integer(size.rows, lang))} (${percent(coverage.sampled_rows / size.rows, lang)})`}</span>
              <span>{size.dataset_bytes && size.dataset_bytes > coverage.bytes_read ? t.readOf(read, bytes(size.dataset_bytes, lang)) : t.readOnly(read)}</span>
            </p>
          </div>
        )}
      </header>
      <div className="report-body">
        <Attention report={report} onShow={show} />
        <Share report={report} />
      </div>
      <Columns key={`${dataset.id}/${selection.config}/${selection.split}`} report={report} />
      <AllChecks report={report} filter={filter} onFilter={setFilter} ref={list} />
      <Method report={report} />
    </article>
  );
}
