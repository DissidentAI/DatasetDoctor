import { useState } from "react";
import { query, toSearch } from "../route";
import { useStrings } from "../strings";
import type { Ref, Report } from "../types";

export function Share({ report }: { report: Report }) {
  const { t, lang } = useStrings();
  const [copy, setCopy] = useState<"idle" | "done" | "failed">("idle");
  const { id } = report.dataset;
  const ref: Ref = { dataset: id };
  if (report.selection.available.length > 1) {
    ref.config = report.selection.config ?? undefined;
    ref.split = report.selection.split ?? undefined;
  }
  const link = `${location.origin}${location.pathname}${toSearch(ref, lang)}`;
  const q = query(ref, lang);
  const card = `/api/card.png?${q}&v=${encodeURIComponent(report.generated_at)}`;
  const text = t.shareText(id);
  const networks: [string, string][] = [
    ["X", `https://x.com/intent/post?${new URLSearchParams({ text, url: link })}`],
    ["Reddit", `https://www.reddit.com/submit?${new URLSearchParams({ url: link, title: text })}`],
    ["LinkedIn", `https://www.linkedin.com/sharing/share-offsite/?${new URLSearchParams({ url: link })}`],
  ];

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link);
      setCopy("done");
    } catch {
      setCopy("failed");
    }
    setTimeout(() => setCopy("idle"), 2500);
  }

  return (
    <aside className="share" aria-labelledby="share-title">
      <h2 id="share-title">{t.share}</h2>
      <img src={card} width="1200" height="630" alt={t.cardAlt(id)} loading="lazy" decoding="async" />
      <button type="button" className={`primary copy ${copy}`} onClick={copyLink}>
        <span aria-live="polite">{copy === "done" ? t.copied : copy === "failed" ? t.copyFailed : t.copy}</span>
      </button>
      <div className="share-row">
        <span>{t.download}</span>
        <a href={`${card}&download=true`} download>PNG</a>
        <a href={`/api/report.md?${q}`} download>Markdown</a>
        <a href={`/api/report.json?${q}`} download>JSON</a>
      </div>
      <div className="share-row">
        <span>{t.post}</span>
        {networks.map(([name, url]) => <a key={name} href={url} target="_blank" rel="noopener">{name}</a>)}
      </div>
    </aside>
  );
}
