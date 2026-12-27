import type { Figure } from "./types.ts";

// Series colours of agent/charts.py. On the dark ground three of them are lightened to stay visible.
export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
export const SERIES_DARK = ["#4a97ee", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#2ea043", "#8f78f0", "#f06263"];
export const LOOK = {
  light: { ground: "#ffffff", ink: "#17191b", soft: "#5a5f63", grid: "#e4e4e0", accent: "#0b6670", bar: "#0b6670" },
  dark: { ground: "#1c2023", ink: "#eceeef", soft: "#a5acb2", grid: "#30363b", accent: "#63c5cb", bar: "#43a5ad" },
};
const FONT = '"IBM Plex Sans Variable", "Noto Sans Devanagari Variable", "Noto Sans Bengali Variable", sans-serif';

type Bag = Record<string, unknown>;

/** Horizontal bars need their full height (one row each); other charts fit on a laptop screen with their answer. */
export function chartHeight(figure: Figure): number {
  const height = Number(figure.layout.height) || 380;
  return (figure.data as Bag[]).some((t) => t.orientation === "h") ? height : Math.min(height, 380);
}

/** Upright bars on a phone: the top axis label would touch the label of the first bar, and more than
 *  five bar labels would touch each other. The Table tab has every value. */
function spaceOut(data: Bag[], layout: Bag): void {
  const bars = data.filter((t) => t.type === "bar" && t.orientation !== "h");
  const axis = layout.yaxis as Bag | undefined;
  if (!bars.length || !axis) return;
  const top = Math.max(...bars.flatMap((t) => (t.y as (number | null)[]).map((v) => v ?? 0)));
  if (Array.isArray(axis.tickvals) && Array.isArray(axis.ticktext))
    axis.ticktext = axis.ticktext.map((label, i) => (Number((axis.tickvals as number[])[i]) > top ? "" : label));
  if (bars.some((t) => (t.y as unknown[]).length > 5)) for (const t of bars) t.text = null;
}

/** The same figure in the colours and font of the page. Values, labels and order are not touched. */
export function dress(figure: Figure, dark: boolean, narrow = false): Figure {
  const { data, layout } = structuredClone(figure) as { data: Bag[]; layout: Bag };
  const look = dark ? LOOK.dark : LOOK.light;
  const paint = (c: unknown) => {
    if (data.length === 1) return look.bar;
    const i = SERIES.indexOf(String(c));
    return dark && i >= 0 ? SERIES_DARK[i] : c;
  };
  for (const trace of data) {
    const marker = trace.marker as Bag | undefined;
    const line = trace.line as Bag | undefined;
    if (marker) {
      marker.color = paint(marker.color);
      if (marker.line) (marker.line as Bag).color = look.ground;
    }
    if (line) line.color = paint(line.color);
    if (trace.textfont) Object.assign(trace.textfont, { color: look.ink }, narrow ? { size: 11 } : {});
  }
  for (const name of ["xaxis", "yaxis"]) {
    const axis = layout[name] as Bag | undefined;
    if (!axis) continue;
    if (axis.gridcolor) axis.gridcolor = look.grid;
    axis.zerolinecolor = look.soft;
    axis.tickfont = narrow ? { color: look.soft, size: 11 } : { color: look.soft };
  }
  if (narrow) spaceOut(data, layout);
  return {
    data,
    layout: {
      ...layout,
      autosize: true,
      // on a phone the plot gets the space of the right margin, so that labels don't overlap
      margin: narrow ? { ...(layout.margin as Bag), l: 48, r: 8 } : layout.margin,
      height: chartHeight(figure),
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: FONT, size: 13, color: look.ink },
      hoverlabel: { bgcolor: look.ink, bordercolor: look.ink, font: { family: FONT, size: 13, color: look.ground } },
      modebar: { bgcolor: "rgba(0,0,0,0)", color: look.soft, activecolor: look.accent },
    },
  };
}
