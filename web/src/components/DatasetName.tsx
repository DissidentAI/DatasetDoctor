import { Fragment } from "react";

/** Long identifiers may wrap, but only after a separator, never in the middle of a word. */
export function DatasetName({ id }: { id: string }) {
  const slash = id.lastIndexOf("/");
  const parts = id.slice(slash + 1).split(/(?<=[-_.])/);
  return (
    <h1 className="dataset-id">
      {slash > 0 && <span>{id.slice(0, slash)} /</span>}{" "}
      {parts.map((part, i) => <Fragment key={i}>{part}<wbr /></Fragment>)}
    </h1>
  );
}
