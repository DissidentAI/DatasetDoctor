import type { Lang, Ref } from "./types";

/** The address bar is the only state: any report can be reopened from its link. */
export function fromSearch(search: string): { ref: Ref | null; lang: Lang } {
  const q = new URLSearchParams(search);
  const lang: Lang = q.get("lang") === "fr" ? "fr" : "en";
  const dataset = q.get("dataset");
  if (!dataset) return { ref: null, lang };
  const ref: Ref = { dataset };
  if (q.get("config")) ref.config = q.get("config")!;
  if (q.get("split")) ref.split = q.get("split")!;
  return { ref, lang };
}

/**
 * Turn a pasted Hugging Face link into a short reference, so shared links stay clean.
 * Anything unusual goes to the server unchanged: it validates and explains what is wrong.
 */
export function toRef(text: string): Ref {
  const link = /^(?:https?:\/\/)?(?:www\.)?(?:huggingface\.co|hf\.co)\/datasets\/([\w.-]+)\/([\w.-]+)(?:\/viewer\/([^/?#]+)(?:\/([^/?#]+))?)?\/?(?:[?#].*)?$/i.exec(text.trim());
  if (!link || ["tree", "viewer", "blob", "resolve", "raw"].includes(link[2])) return { dataset: text.trim() };
  const ref: Ref = { dataset: `${link[1]}/${link[2]}` };
  try {
    if (link[3]) ref.config = decodeURIComponent(link[3]);
    if (link[4]) ref.split = decodeURIComponent(link[4]);
  } catch {
    return { dataset: text.trim() };
  }
  return ref;
}

export function query(ref: Ref, lang: Lang): string {
  const q = new URLSearchParams({ dataset: ref.dataset });
  if (ref.config) q.set("config", ref.config);
  if (ref.split) q.set("split", ref.split);
  if (lang !== "en") q.set("lang", lang);
  return q.toString().replaceAll("%2F", "/"); // a slash is legal here, and links stay readable
}

export function toSearch(ref: Ref | null, lang: Lang): string {
  if (ref) return `?${query(ref, lang)}`;
  return lang === "en" ? "" : `?lang=${lang}`;
}

export function pushRoute(ref: Ref | null, lang: Lang, replace = false): void {
  const search = toSearch(ref, lang);
  history[replace ? "replaceState" : "pushState"](null, "", location.pathname + search);
  // On huggingface.co the app sits in a frame: mirror the address so the visible URL is shareable too.
  if (window.parent !== window) {
    window.parent.postMessage({ queryString: search.slice(1) }, "https://huggingface.co");
  }
}
