"use client";

import { useEffect, useRef, useState } from "react";
import { chartHeight, dress } from "@/lib/figure";
import { useDark, useSlim } from "@/lib/theme";
import type { Figure } from "@/lib/types";

/** The figure comes from our own code (agent/charts.py) and holds only values of the result table. */
export function Chart({ figure }: { figure: Figure }) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const dark = useDark();
  const slim = useSlim();

  useEffect(() => {
    let gone = false;
    let clean = () => {};
    void (async () => {
      try {
        const [{ default: Plotly }] = await Promise.all([import("plotly.js-basic-dist-min"), document.fonts.ready]);
        const el = box.current;
        if (gone || !el) return;
        const { data, layout } = dress(figure, dark, slim);
        await Plotly.react(el, data, layout, {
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
  }, [figure, dark, slim]);

  if (failed) return <p className="text-sm text-soft">The chart could not be drawn. The Table tab has the same values.</p>;
  return (
    <div ref={box} data-testid="chart" role="img" aria-label="Chart. The Table tab has the same values."
      style={{ height: chartHeight(figure) }} className="w-full overflow-hidden" />
  );
}
