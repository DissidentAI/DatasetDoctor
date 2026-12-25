/** Three by three table cells. The lit ones form a cross. While a check runs, they are read in turn. */
export function Mark({ busy = false }: { busy?: boolean }) {
  const order = [4, 1, 5, 7, 3]; // centre first, then clockwise
  return (
    <svg className={busy ? "mark busy" : "mark"} viewBox="0 0 34 34" aria-hidden="true">
      {Array.from({ length: 9 }, (_, i) => {
        const step = order.indexOf(i);
        return (
          <rect key={i} x={(i % 3) * 11.9} y={Math.floor(i / 3) * 11.9} width="10.2" height="10.2" rx="1.9"
            className={step >= 0 ? "lit" : "dim"} style={step >= 0 ? { animationDelay: `${step * (busy ? 160 : 70)}ms` } : undefined} />
        );
      })}
    </svg>
  );
}
