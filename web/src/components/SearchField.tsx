import { useId, useState, type FormEvent } from "react";
import { useStrings } from "../strings";

export function SearchField({ onSubmit, compact = false }: { onSubmit: (dataset: string) => void; compact?: boolean }) {
  const { t } = useStrings();
  const [value, setValue] = useState("");
  const [empty, setEmpty] = useState(false);
  const id = useId();
  const isUrl = /^(https?:|huggingface\.co|hf\.co)/i.test(value.trim());

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = value.trim();
    setEmpty(!text);
    if (!text) return;
    onSubmit(text);
    if (compact) setValue("");
  }

  return (
    <form className={compact ? "search compact" : "search"} onSubmit={submit} role="search" noValidate>
      <label htmlFor={id} className={compact ? "sr" : undefined}>{t.field}</label>
      <div className="search-box">
        {!compact && !isUrl && <span className="search-prefix" aria-hidden="true">huggingface.co/datasets/</span>}
        <input id={id} value={value} onChange={(e) => { setValue(e.target.value); setEmpty(false); }} placeholder={compact ? t.placeholderShort : t.placeholder}
          autoComplete="off" autoCapitalize="none" autoCorrect="off" spellCheck={false} inputMode="url" maxLength={600}
          aria-invalid={empty} aria-describedby={empty ? `${id}-error` : undefined} />
        <button type="submit" className="primary">{t.submit}</button>
      </div>
      {empty && <p id={`${id}-error`} className="field-error" role="alert">{t.errors.empty[1]}</p>}
    </form>
  );
}
