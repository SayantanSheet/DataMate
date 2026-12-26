"use client";

import { useEffect, useRef, useState } from "react";
import type { Figure } from "@/lib/types";

/** The figure comes from our own code (agent/charts.py) and holds only values of the result table. */
export function Chart({ figure }: { figure: Figure }) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let gone = false;
    let clean = () => {};
    void (async () => {
      try {
        const { default: Plotly } = await import("plotly.js-basic-dist-min");
        const el = box.current;
        if (gone || !el) return;
        const { data, layout } = structuredClone(figure);
        await Plotly.react(el, data, { ...layout, autosize: true }, {
          responsive: true,
          displaylogo: false,
          // Only these buttons. By default Plotly adds one that uploads the chart to plotly.com.
          modeBarButtons: [["toImage", "zoom2d", "pan2d", "resetScale2d"]],
          plotlyServerURL: "",
        });
        clean = () => Plotly.purge(el);
        if (gone) clean();
      } catch {
        if (!gone) setFailed(true);
      }
    })();
    return () => {
      gone = true;
      clean();
    };
  }, [figure]);

  if (failed) return <p className="text-sm text-soft">The chart could not be drawn. The table has the same values.</p>;
  return (
    <div
      ref={box}
      data-testid="chart"
      role="img"
      aria-label="Chart of the table above"
      style={{ height: Number(figure.layout.height) || 440 }}
      className="w-full overflow-hidden rounded-lg border border-line"
    />
  );
}
