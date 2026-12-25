import type { Ref as ReactRef } from "react";
import { integer } from "../format";
import { useStrings } from "../strings";
import type { Check, Report, Status } from "../types";
import { StatusIcon } from "./StatusIcon";

const STATUSES: Status[] = ["pass", "warning", "not_checked", "error"];

/** Counts, plus every finding that deserves attention, with what to do about it. */
export function Attention({ report, onShow }: { report: Report; onShow: (status: Status) => void }) {
  const { t, lang } = useStrings();
  const urgent = report.checks.filter((c) => c.status === "error" || c.status === "warning");
  return (
    <section className="attention" aria-labelledby="attention-title">
      <div className="tally" role="group" aria-label={t.allChecks}>
        {STATUSES.map((s) => (
          <button key={s} type="button" className={report.tally[s] ? "" : "none"} disabled={!report.tally[s]} onClick={() => onShow(s)}>
            <StatusIcon status={s} />
            <strong>{integer(report.tally[s], lang)}</strong>
            <span>{report.labels.status[s]}</span>
          </button>
        ))}
      </div>
      <p className="tally-note">{t.notScore}</p>
      <h2 id="attention-title">{t.lookAt}</h2>
      {urgent.length === 0 ? <p className="tally-note">{t.nothingToSee}</p> : (
        <ul className="alerts">{urgent.map((c) => <Alert key={c.id} check={c} report={report} />)}</ul>
      )}
    </section>
  );
}

function Alert({ check, report }: { check: Check; report: Report }) {
  const { t, lang } = useStrings();
  const { dataset, selection } = report;
  const viewer = `${dataset.url}/viewer/${encodeURIComponent(selection.config ?? "")}/${encodeURIComponent(selection.split ?? "")}`;
  return (
    <li className="panel alert">
      <h3><StatusIcon status={check.status} />{check.title}<span className="sr">: {report.labels.status[check.status]}</span></h3>
      <p className="found">{check.finding}</p>
      {check.advice && <p>{check.advice}</p>}
      {check.rows.length > 0 && (
        <p className="rows">{t.exampleRows}{" "}
          {check.rows.map((r) => <a key={r} href={`${viewer}?row=${r}`} target="_blank" rel="noopener">{integer(r, lang)}</a>)}
        </p>
      )}
      <p className="basis">{check.basis}</p>
    </li>
  );
}

interface AllProps { report: Report; filter: Status | null; onFilter: (status: Status | null) => void; ref: ReactRef<HTMLElement> }

export function AllChecks({ report, filter, onFilter, ref }: AllProps) {
  const { t, lang } = useStrings();
  const shown = filter ? report.checks.filter((c) => c.status === filter) : report.checks;
  const groups = [...new Set(shown.map((c) => c.group))];
  return (
    <section className="all-checks" aria-labelledby="checks-title" ref={ref}>
      <div className="all-head">
        <h2 id="checks-title">{t.allChecks}</h2>
        <div className="filter" role="group" aria-label={t.filter}>
          <button type="button" aria-pressed={filter === null} onClick={() => onFilter(null)}>{t.all}</button>
          {STATUSES.filter((s) => report.tally[s]).map((s) => (
            <button key={s} type="button" aria-pressed={filter === s} onClick={() => onFilter(s)}>
              {report.labels.status[s]} <span>{integer(report.tally[s], lang)}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="groups">
        {groups.map((group) => (
          <section key={group} className="panel group">
            <h3>{report.labels.groups[group]}</h3>
            <ul>
              {shown.filter((c) => c.group === group).map((c) => (
                <li key={c.id}>
                  <StatusIcon status={c.status} />
                  <div>
                    <h4>{c.title}<span className="sr">: {report.labels.status[c.status]}</span></h4>
                    <p>{c.finding}{c.status === "not_checked" && c.advice && ` ${c.advice}`}</p>
                    <p className="basis">{c.basis}</p>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </section>
  );
}
