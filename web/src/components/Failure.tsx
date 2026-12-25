import { useStrings } from "../strings";

const RETRYABLE = new Set(["hub_rate_limited", "hub_timeout", "hub_unavailable", "busy", "offline", "internal"]);

export function Failure({ code, onRetry, onHome }: { code: string; onRetry: () => void; onHome: () => void }) {
  const { t } = useStrings();
  const [title, text] = t.errors[code] ?? t.errors.internal;
  return (
    <section className="failure" role="alert">
      <h1>{title}</h1>
      <p>{text}</p>
      <div className="actions">
        {RETRYABLE.has(code) && <button type="button" className="primary" onClick={onRetry}>{t.retry}</button>}
        <button type="button" className={RETRYABLE.has(code) ? "secondary" : "primary"} onClick={onHome}>{t.home}</button>
      </div>
    </section>
  );
}
