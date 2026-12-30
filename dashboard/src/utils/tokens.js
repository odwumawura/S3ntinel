/* Design tokens, JS side (UI-5 sweep): raw color values SVG attributes
   need as strings. Class-side equivalents live in the @theme block in
   index.css (--color-ink, --color-panel, ...) — keep values in sync.
   After the sweep, hex literals exist ONLY here and in index.css. */
export const CHART = {
  up: '#34d399',
  down: '#fb7185',
  entry: '#38bdf8',
  entryText: '#7dd3fc',
  stopText: '#fda4af',
  grid: '#1e293b',
  dim: '#94a3b8',
  axis: '#334155',
  cursor: '#e2e8f0',
  panel: '#0b101c',
  focus: '#22d3ee',
  fillUpSoft: 'rgba(16,185,129,0.08)',
  fillUp: 'rgba(16,185,129,0.10)',
  fillDown: 'rgba(244,63,94,0.10)',
};
