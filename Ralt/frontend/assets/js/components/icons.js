/**
 * Crisp zero-dependency Lucide-style SVG icon factory (1.75px stroke, currentColor).
 * Uses createElementNS strictly — 100% XSS-safe and razor sharp on all DPIs.
 */
const SVG_NS = "http://www.w3.org/2000/svg";

const ICON_PATHS = {
  search: ['<circle cx="11" cy="11" r="8"/>', '<path d="m21 21-4.3-4.3"/>'],
  mapPin: ['<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/>', '<circle cx="12" cy="10" r="3"/>'],
  briefcase: ['<rect width="20" height="14" x="2" y="7" rx="2" ry="2"/>', '<path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>'],
  building: ['<rect width="16" height="20" x="4" y="2" rx="2"/>', '<path d="M9 22v-4h6v4M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/>'],
  home: ['<path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>', '<polyline points="9 22 9 12 15 12 15 22"/>'],
  book: ['<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>'],
  bell: ['<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/>', '<path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>'],
  bookmark: ['<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>'],
  clipboard: ['<rect width="8" height="4" x="8" y="2" rx="1"/>', '<path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>'],
  clock: ['<circle cx="12" cy="12" r="10"/>', '<polyline points="12 6 12 12 16 14"/>'],
  shield: ['<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>', '<path d="m9 12 2 2 4-4"/>'],
  menu: ['<line x1="4" x2="20" y1="6" y2="6"/>', '<line x1="4" x2="20" y1="12" y2="12"/>', '<line x1="4" x2="20" y1="18" y2="18"/>'],
  moon: ['<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>'],
  logout: ['<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>', '<polyline points="16 17 21 12 16 7"/>', '<line x1="21" x2="9" y1="12" y2="12"/>'],
  code: ['<polyline points="16 18 22 12 16 6"/>', '<polyline points="8 6 2 12 8 18"/>'],
  megaphone: ['<path d="m3 11 18-5v12L3 14v-3z"/>', '<path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>'],
  barChart: ['<line x1="12" x2="12" y1="20" y2="10"/>', '<line x1="18" x2="18" y1="20" y2="4"/>', '<line x1="6" x2="6" y1="20" y2="16"/>'],
  palette: ['<circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/>', '<circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/>', '<circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/>', '<circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/>', '<path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>'],
  wallet: ['<rect width="20" height="14" x="2" y="5" rx="2"/>', '<path d="M2 10h20"/>'],
  heartPulse: ['<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>'],
  graduation: ['<path d="M22 10v6M2 10l10-5 10 5-10 5z"/>', '<path d="M6 12v5c3 3 9 3 12 0v-5"/>'],
  settings: ['<circle cx="12" cy="12" r="3"/>', '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'],
  grid: ['<rect width="7" height="7" x="3" y="3" rx="1"/>', '<rect width="7" height="7" x="14" y="3" rx="1"/>', '<rect width="7" height="7" x="14" y="14" rx="1"/>', '<rect width="7" height="7" x="3" y="14" rx="1"/>'],
  flame: ['<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z"/>'],
  zap: ['<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>'],
  star: ['<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>'],
  award: ['<circle cx="12" cy="8" r="6"/>', '<path d="M15.477 12.89 17 22l-5-3-5 3 1.523-9.11"/>'],
  checkCircle: ['<circle cx="12" cy="12" r="10"/>', '<path d="m9 12 2 2 4-4"/>'],
  chevronRight: ['<path d="m9 18 6-6-6-6"/>'],
  arrowRight: ['<path d="M5 12h14"/>', '<path d="m12 5 7 7-7 7"/>'],
  rupee: ['<path d="M6 3h12M6 8h12M6 13l8.5 8M6 13h3a4 4 0 0 0 0-8"/>'],
  x: ['<path d="M18 6 6 18"/>', '<path d="m6 6 12 12"/>'],
  layoutDashboard: ['<rect width="7" height="9" x="3" y="3" rx="1"/>', '<rect width="7" height="5" x="14" y="3" rx="1"/>', '<rect width="7" height="9" x="14" y="12" rx="1"/>', '<rect width="7" height="5" x="3" y="16" rx="1"/>'],
};

// Simple attribute parser so we never touch innerHTML
const TAG_RE = /<([a-z]+)\s+([^>]*?)\/>/gi;
const ATTR_RE = /([a-zA-Z0-9-]+)="([^"]*)"/g;

export function icon(name, size = 18, color = "currentColor", strokeWidth = 1.8) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", color);
  svg.setAttribute("stroke-width", String(strokeWidth));
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.style.flexShrink = "0";

  const primitives = ICON_PATHS[name] || ICON_PATHS.briefcase;
  for (const raw of primitives) {
    TAG_RE.lastIndex = 0;
    const m = TAG_RE.exec(raw);
    if (!m) continue;
    const node = document.createElementNS(SVG_NS, m[1]);
    ATTR_RE.lastIndex = 0;
    let a;
    while ((a = ATTR_RE.exec(m[2])) !== null) {
      node.setAttribute(a[1], a[2]);
    }
    svg.appendChild(node);
  }
  return svg;
}
