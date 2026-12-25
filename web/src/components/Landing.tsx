import { useEffect, useState } from "react";
import { bytes, compact, integer } from "../format";
import { toRef, toSearch } from "../route";
import { useStrings } from "../strings";
import type { Example, Ref, Status } from "../types";
import { Core } from "./Core";
import { SearchField } from "./SearchField";
import { StatusIcon } from "./StatusIcon";

const FALLBACK: Example[] = [
  "DissidentAI/OHLCV-1m-PARQUET_1992_2026_MARKET_DATA", "scikit-learn/adult-census-income", "stanfordnlp/imdb",
].map((id) => ({ id, summary: null }));

export function Landing({ onOpen }: { onOpen: (ref: Ref) => void }) {
  const { t } = useStrings();
  const [examples, setExamples] = useState(FALLBACK);

  useEffect(() => {
    const abort = new AbortController();
    let timer = 0;
    // Figures come from real, recent audits. On a cold start they arrive a few seconds later.
    const load = (attempt: number) => {
      fetch("/api/examples", { signal: abort.signal }).then((r) => r.json()).then((list: Example[]) => {
        setExamples(list);
        if (attempt < 4 && list.some((e) => !e.summary)) timer = window.setTimeout(() => load(attempt + 1), 3000);
      }).catch(() => undefined);
    };
    load(0);
    return () => { abort.abort(); clearTimeout(timer); };
  }, []);

  return (
    <div className="landing">
      <section className="hero">
        <h1>{t.headline}</h1>
        <SearchField onSubmit={(text) => onOpen(toRef(text))} />
        <p className="intro">{t.intro}</p>
      </section>
      <section className="examples" aria-labelledby="examples-title">
        <h2 id="examples-title">{t.examples}</h2>
        <ul>{examples.map((e) => <li key={e.id}><ExampleRow example={e} onOpen={onOpen} /></li>)}</ul>
      </section>
      <section className="about">
        <div>
          <h2>{t.scope}</h2>
          <p>{t.scopeText}</p>
          <dl>{t.scopeList.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
        </div>
        <div className="never">
          <h2>{t.never}</h2>
          <ul>{t.neverList.map((line) => <li key={line}>{line}</li>)}</ul>
        </div>
      </section>
    </div>
  );
}

function ExampleRow({ example, onOpen }: { example: Example; onOpen: (ref: Ref) => void }) {
  const { t, lang } = useStrings();
  const [owner, name] = example.id.split("/");
  const s = example.summary;
  return (
    <a className="example" href={toSearch({ dataset: example.id }, lang)}
      onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onOpen({ dataset: example.id }); } }}>
      <span className="example-name"><span>{owner} /</span> <strong>{name}</strong></span>
      <Core small rows={s?.size.rows ?? null} windows={s?.coverage.windows ?? []} statsRows={s?.coverage.stats_rows ?? null}
        statsPartial={s?.coverage.stats_partial} fullRead={s?.coverage.full_read} />
      {s ? (
        <span className="example-facts">
          {s.size.rows !== null && <span>{compact(s.size.rows, lang)} {t.rows}</span>}
          {s.size.dataset_bytes !== null && <span>{t.readOf(bytes(s.coverage.bytes_read, lang), bytes(s.size.dataset_bytes, lang))}</span>}
          <span className="example-tally">
            {(["pass", "warning", "not_checked", "error"] as Status[]).filter((k) => s.tally[k]).map((k) => (
              <span key={k}><StatusIcon status={k} />{integer(s.tally[k], lang)}</span>
            ))}
          </span>
        </span>
      ) : <span className="example-facts"><span>{t.notYet}</span></span>}
    </a>
  );
}
