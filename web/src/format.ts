import type { Lang } from "./types";

const trim = (s: string) => (s.includes(".") ? s.replace(/\.?0+$/, "") : s);
const local = (s: string, lang: Lang) => (lang === "fr" ? s.replace(".", ",") : s);

export function integer(value: number, lang: Lang): string {
  return new Intl.NumberFormat(lang === "fr" ? "fr-FR" : "en-US", { maximumFractionDigits: 0 }).format(value);
}

export function decimal(value: number, lang: Lang): string {
  const size = Math.abs(value);
  const options: Intl.NumberFormatOptions =
    size !== 0 && size < 1 ? { maximumSignificantDigits: 3 } : { maximumFractionDigits: size < 100 ? 2 : size < 10_000 ? 1 : 0 };
  return new Intl.NumberFormat(lang === "fr" ? "fr-FR" : "en-US", options).format(value);
}

export function compact(value: number, lang: Lang): string {
  if (lang === "fr" && value >= 1e12) return `${integer(value / 1e9, lang)}\u00a0Md`;
  const units: [number, string, string][] = [[1e12, "T", ""], [1e9, "B", "\u00a0Md"], [1e6, "M", "\u00a0M"]];
  for (const [size, en, fr] of units) {
    if (value >= size) return local(trim((value / size).toFixed(2)), lang) + (lang === "fr" ? fr : en);
  }
  return integer(value, lang);
}

export function bytes(value: number, lang: Lang): string {
  const units = lang === "fr" ? ["o", "Ko", "Mo", "Go", "To", "Po"] : ["B", "KB", "MB", "GB", "TB", "PB"];
  let i = 0;
  while (value >= 1000 && i < units.length - 1) { value /= 1000; i++; }
  const text = i === 0 || value >= 100 ? value.toFixed(0) : trim(value.toFixed(1));
  return `${local(text, lang)}\u00a0${units[i]}`;
}

/** Never rounds a small share down to zero, nor an incomplete one up to 100. */
export function percent(share: number, lang: Lang): string {
  const v = share * 100;
  const text =
    v === 0 || v >= 100 ? v.toFixed(0)
    : v > 99.9 ? ">99.9"
    : v >= 10 ? trim(v.toFixed(1))
    : v >= 0.01 ? trim(v.toFixed(2))
    : v >= 0.00001 ? trim(v.toFixed(5))
    : "<0.00001";
  return lang === "fr" ? `${local(text, lang)}\u00a0%` : `${text}%`;
}

/** Histogram edges are numbers, or date strings for time columns. */
export function edge(value: number | string | undefined, lang: Lang): string {
  if (value === undefined) return "?";
  if (typeof value === "number") return decimal(value, lang);
  const day = /^(\d{4}-\d{2}-\d{2})[ T]/.exec(value);
  return day ? day[1] : value;
}
