import { useCallback, useEffect, useRef, useState } from "react";
import { useAudit } from "./audit";
import { Failure } from "./components/Failure";
import { Landing } from "./components/Landing";
import { Mark } from "./components/Mark";
import { ReportView } from "./components/ReportView";
import { Running } from "./components/Running";
import { SearchField } from "./components/SearchField";
import { fromSearch, pushRoute, toRef } from "./route";
import { LangContext, STRINGS } from "./strings";
import type { Lang, Ref } from "./types";

export function App() {
  const [route, setRoute] = useState(() => fromSearch(location.search));
  const [run, setRun] = useState(0);
  const main = useRef<HTMLElement>(null);
  const { ref, lang } = route;
  const audit = useAudit(ref, lang, run);
  const t = STRINGS[lang];

  useEffect(() => {
    const onPop = () => setRoute(fromSearch(location.search));
    addEventListener("popstate", onPop);
    return () => removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = ref ? `${ref.dataset.replace(/^https?:\/\/[^/]+\/datasets\//, "")}, DatasetDoctor` : `DatasetDoctor. ${t.headline}`;
  }, [lang, ref, t]);

  const open = useCallback((next: Ref | null) => {
    pushRoute(next, lang);
    setRoute({ ref: next, lang });
    scrollTo({ top: 0 });
    main.current?.focus({ preventScroll: true });
  }, [lang]);

  const speak = (next: Lang) => {
    pushRoute(ref, next, true);
    setRoute({ ref, lang: next });
  };

  return (
    <LangContext.Provider value={lang}>
      <header className="topbar">
        <a className="brand" href={lang === "fr" ? "?lang=fr" : "/"} onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); open(null); } }}>
          <Mark busy={audit.phase === "running"} />
          <span>DatasetDoctor</span>
        </a>
        {ref && <SearchField compact onSubmit={(text) => open(toRef(text))} />}
        <div className="langs" role="group" aria-label={t.language}>
          {(["en", "fr"] as const).map((code) => (
            <button key={code} type="button" aria-pressed={lang === code} onClick={() => speak(code)} lang={code}
              aria-label={code === "en" ? "English" : "Français"}>{code === "en" ? "EN" : "FR"}</button>
          ))}
        </div>
      </header>
      <main ref={main} tabIndex={-1}>
        {audit.phase === "idle" && !ref && <Landing onOpen={open} />}
        {audit.phase === "running" && ref && <Running target={ref} progress={audit.progress} />}
        {audit.phase === "done" && ref && <ReportView report={audit.report} onOpen={open} onAgain={() => setRun((n) => n + 1)} />}
        {audit.phase === "failed" && <Failure code={audit.error} onRetry={() => setRun((n) => n + 1)} onHome={() => open(null)} />}
      </main>
      <footer className="foot">
        <span>DissidentAI</span>
        <span>{t.footer}</span>
      </footer>
    </LangContext.Provider>
  );
}
