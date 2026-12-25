import { useState } from "react";
import { compact, integer } from "../format";
import { useStrings } from "../strings";
import type { WindowRead } from "../types";

interface Props {
  rows: number | null;
  windows: WindowRead[];
  statsRows: number | null;
  statsPartial?: boolean;
  fullRead?: boolean;
  scanning?: boolean;
  legend?: boolean;
  small?: boolean;
}

/**
 * The whole split drawn as one bar. Only what was read is lit: cyan marks for sampled rows,
 * a blue base for the reach of the official statistics. Everything dark was never looked at.
 */
export function Core({ rows, windows, statsRows, statsPartial, fullRead, scanning, legend, small }: Props) {
  const { t, lang } = useStrings();
  const [hover, setHover] = useState<number | null>(null);
  const total = rows ?? 0;
  const sampled = windows.reduce((n, w) => n + w.rows, 0);
  const sampleText = !sampled ? t.noRows : fullRead ? t.allRead(integer(sampled, lang)) : t.sampledOf(integer(sampled, lang), integer(total, lang));
  const statsText = !statsRows ? t.legendNoStats : statsPartial ? t.legendStats(compact(statsRows, lang)) : t.legendStatsFull;
  const enlarged = total > 0 && !fullRead && (windows[0]?.rows ?? 0) / total < 0.0025; // under 3 px on a 1200 px bar
  const active = hover === null ? null : windows[hover];

  return (
    <figure className={`core${small ? " small" : ""}${scanning ? " scanning" : ""}`}>
      <div className="core-bar" role="img" aria-label={t.coreLabel(sampleText, statsText)} onPointerLeave={() => setHover(null)}>
        {scanning && <span className="core-head" />}
        {total > 0 && !!statsRows && <span className="core-stats" style={{ transform: `scaleX(${Math.min(1, statsRows / total)})` }} />}
        {total > 0 && windows.map((w, i) => {
          const width = (Math.max(w.rows, w.length) / total) * 100;
          return (
            <span key={w.start} className={`core-mark${w.state === "ok" ? "" : " lost"}`} onPointerEnter={() => setHover(i)}
              style={{ left: `min(${(w.start / total) * 100}%, 100% - max(3px, ${width}%))`, width: `max(3px, ${width}%)`,
                       animationDelay: scanning ? undefined : `${i * 45}ms` }} />
          );
        })}
      </div>
      {!small && active && (
        <div className="core-tip" style={{ left: `clamp(90px, ${(active.start / total) * 100}%, 100% - 90px)` }}>
          {active.state === "ok" ? t.windowRows(integer(active.start, lang), integer(active.start + active.rows - 1, lang)) : t.windowFailed}
        </div>
      )}
      {legend && (
        <figcaption>
          {!!sampled && <span className="key sampled">{fullRead ? t.legendFull : t.legendSample}{enlarged && ` (${t.enlarged})`}</span>}
          <span className={statsRows ? "key stats" : "key none"}>{statsText}</span>
          {!fullRead && <span className="key unread">{t.legendUnread}</span>}
        </figcaption>
      )}
    </figure>
  );
}
