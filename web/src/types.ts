export type Lang = "en" | "fr";
export type Status = "pass" | "warning" | "not_checked" | "error";
export type Group = "access" | "structure" | "completeness" | "sample" | "market" | "docs";

export interface Ref { dataset: string; config?: string; split?: string }

export interface Check {
  id: string;
  group: Group;
  status: Status;
  title: string;
  finding: string;
  advice: string | null;
  basis: string;
  columns: string[];
  rows: number[];
}

export interface WindowRead { start: number; length: number; state: string; rows: number }

export interface Column { name: string; type: string; kind: string }

export interface ColumnStats {
  name: string;
  type: string;
  nan_count?: number;
  nan_proportion?: number;
  min?: number | string;
  max?: number | string;
  mean?: number | string;
  median?: number | string;
  std?: number | string;
  n_unique?: number;
  histogram?: { hist: number[]; bin_edges: (number | string)[] };
  frequencies?: [string, number][];
  frequencies_other?: number;
  frequencies_hidden?: number;
}

export interface Size {
  rows: number | null;
  rows_estimated: boolean;
  viewer_rows: number | null;
  viewer_partial: boolean;
  columns: number | null;
  dataset_bytes: number | null;
}

export interface Coverage {
  sampled_rows: number;
  full_read: boolean;
  windows: WindowRead[];
  stats_rows: number | null;
  stats_partial: boolean;
  bytes_read: number;
  requests: number;
  duration_ms: number;
}

export interface Source { name: string; state: string; http: number | null; ms: number; bytes: number }

export interface Report {
  lang: Lang;
  generated_at: string;
  tool: { version: string };
  dataset: {
    id: string; url: string; revision: string | null; last_modified: string | null; gated: boolean;
    license: string[]; parquet_explorer_url: string | null;
  };
  selection: { config: string | null; split: string | null; available: { config: string; split: string }[] };
  size: Size;
  coverage: Coverage;
  columns: Column[];
  statistics: { state: string; partial: boolean; rows: number | null; columns: ColumnStats[] };
  parquet: {
    files: number;
    footers: { file: string; rows: number; row_groups: number; created_by: string; compression: string[] }[];
  };
  checks: Check[];
  tally: Record<Status, number>;
  sources: Source[];
  degraded: string[];
  limits: Record<string, number>;
  labels: { groups: Record<Group, string>; status: Record<Status, string> };
}

export interface Example {
  id: string;
  summary: null | { size: Size; coverage: Coverage; tally: Record<Status, number>; license: string[] };
}

export type AuditEvent =
  | { type: "step"; name: string; state: string; ms: number; bytes: number; total_bytes: number }
  | { type: "dataset"; id: string; gated: boolean }
  | { type: "size"; rows: number | null; estimated: boolean; viewer_rows: number | null; config: string; split: string }
  | ({ type: "window" } & WindowRead)
  | { type: "stats"; rows: number; partial: boolean }
  | { type: "report"; report: Report }
  | { type: "error"; error: string };
