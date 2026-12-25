import { describe, expect, it } from "vitest";
import { bytes, compact, edge, percent } from "./format";
import { fromSearch, toRef, toSearch } from "./route";

describe("formatting", () => {
  it("never hides a small share or inflates an incomplete one", () => {
    expect(percent(1000 / 7_686_275_524, "en")).toBe("0.00001%");
    expect(percent(1e-9, "en")).toBe("<0.00001%");
    expect(percent(0.9999, "en")).toBe(">99.9%");
    expect(percent(0, "en")).toBe("0%");
    expect(percent(1, "en")).toBe("100%");
  });
  it("keeps round numbers intact", () => {
    expect(compact(100_000_000, "en")).toBe("100M");
    expect(bytes(530_000, "en")).toBe("530\u00a0KB");
    expect(compact(7_686_275_524, "fr")).toBe("7,69\u00a0Md");
  });
  it("shortens dates", () => expect(edge("1999-05-28 21:09:00", "en")).toBe("1999-05-28"));
});

describe("shareable address", () => {
  it("round-trips a selection", () => {
    const ref = { dataset: "a/b", config: "x y", split: "train" };
    expect(fromSearch(toSearch(ref, "fr"))).toEqual({ ref, lang: "fr" });
  });
  it("shortens pasted links", () => {
    expect(toRef(" https://huggingface.co/datasets/a/b/ ")).toEqual({ dataset: "a/b" });
    expect(toRef("hf.co/datasets/a/b/viewer/en%20x/test?row=3")).toEqual({ dataset: "a/b", config: "en x", split: "test" });
    expect(toRef("https://evil.com/datasets/a/b")).toEqual({ dataset: "https://evil.com/datasets/a/b" });
    expect(toRef("https://huggingface.co/datasets/imdb/tree/main")).toEqual({ dataset: "https://huggingface.co/datasets/imdb/tree/main" });
    expect(toSearch({ dataset: "a/b" }, "en")).toBe("?dataset=a/b");
  });
  it("defaults to English and no dataset", () => expect(fromSearch("")).toEqual({ ref: null, lang: "en" }));
});
