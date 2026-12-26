/** The mark: rows of a table that form the letter D. The same drawing as app/icon.svg. */
export function Mark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden className="shrink-0">
      <rect width="32" height="32" rx="7" fill="#0b6670" />
      <g strokeWidth="4" strokeLinecap="round">
        <path stroke="#fff" d="M9 8.5h7M9 23.5h7M9 13.5h14" />
        <path stroke="#8fe0e4" d="M9 18.5h14" />
      </g>
    </svg>
  );
}

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2 text-[1.0625rem] font-semibold tracking-tight">
      <Mark /> DataMate
    </span>
  );
}
