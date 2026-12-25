import type { Status } from "../types";

/** Each status has its own shape, so meaning never depends on color alone. */
export function StatusIcon({ status }: { status: Status }) {
  return (
    <svg className={`status-icon ${status}`} viewBox="0 0 20 20" aria-hidden="true">
      {status === "warning" ? (
        <>
          <path d="M10 1.8 19 17.6H1z" />
          <path className="ink" d="M10 7.4v4.6M10 14.2v.9" />
        </>
      ) : status === "not_checked" ? (
        <>
          <circle className="ring" cx="10" cy="10" r="8" />
          <path className="ring" d="M6.4 10h7.2" />
        </>
      ) : (
        <>
          <circle cx="10" cy="10" r="9" />
          <path className="ink" d={status === "pass" ? "m5.9 10.3 2.8 2.8 5.4-6" : "m6.8 6.8 6.4 6.4m0-6.4-6.4 6.4"} />
        </>
      )}
    </svg>
  );
}
