/**
 * live-preview.js
 * CodeMirror 6 extension that renders markdown inline.
 * When cursor is ON a marked range, the raw syntax is shown.
 * When cursor is elsewhere, the syntax is hidden/styled.
 */
import { EditorView, Decoration, ViewPlugin, WidgetType }
  from 'https://esm.sh/@codemirror/view@6';
import { RangeSetBuilder } from 'https://esm.sh/@codemirror/state@6';
import { syntaxTree } from 'https://esm.sh/@codemirror/language@6';

// ── Widget: replace syntax markers with styled output ─────────────

class InlineWidget extends WidgetType {
  constructor(html, className) {
    super();
    this.html = html;
    this.className = className;
  }
  toDOM() {
    const span = document.createElement('span');
    span.className = this.className;
    span.innerHTML = this.html;
    return span;
  }
  ignoreEvent() { return false; }
}

// ── Helpers ───────────────────────────────────────────────────────

function cursorOverlaps(state, from, to) {
  for (const range of state.selection.ranges) {
    if (range.from <= to && range.to >= from) return true;
  }
  return false;
}

// ── Main decoration builder ───────────────────────────────────────

function buildDecorations(view) {
  const builder = new RangeSetBuilder();
  const { state } = view;
  const doc = state.doc.toString();

  // Patterns: [regex, openLen, closeLen, wrapTag, className]
  const PATTERNS = [
    // Bold+italic ***
    { re: /\*{3}([^*\n]+?)\*{3}/g,  oLen: 3, cLen: 3, tag: 'strong><em', cls: 'cm-preview-bolditalic' },
    // Bold **
    { re: /\*{2}([^*\n]+?)\*{2}/g,  oLen: 2, cLen: 2, tag: 'strong',    cls: 'cm-preview-bold' },
    // Italic * (not **)
    { re: /(?<!\*)\*([^*\n]+?)\*(?!\*)/g, oLen: 1, cLen: 1, tag: 'em',  cls: 'cm-preview-italic' },
    // Inline code
    { re: /`([^`\n]+?)`/g,           oLen: 1, cLen: 1, tag: 'code',      cls: 'cm-preview-code' },
    // Highlight ==
    { re: /==([^=\n]+?)==/g,         oLen: 2, cLen: 2, tag: 'mark',      cls: 'cm-preview-highlight' },
  ];

  // Collect all ranges to decorate, sorted by from
  const decorations = [];

  for (const p of PATTERNS) {
    p.re.lastIndex = 0;
    let m;
    while ((m = p.re.exec(doc)) !== null) {
      const from = m.index;
      const to   = m.index + m[0].length;
      if (cursorOverlaps(state, from, to)) continue; // show raw when cursor inside

      decorations.push({ from, to, inner: m[1], oLen: p.oLen, cLen: p.cLen, tag: p.tag, cls: p.cls });
    }
  }

  // Headings (line-level)
  for (let i = 1; i <= state.doc.lines; i++) {
    const line = state.doc.line(i);
    const m = line.text.match(/^(#{1,6})\s(.+)$/);
    if (!m) continue;
    const level = m[1].length;
    const from  = line.from;
    const to    = line.to;
    if (cursorOverlaps(state, from, to)) continue;

    decorations.push({
      from, to,
      isLine: true,
      html: `<span class="cm-preview-h${level}">${escHtml(m[2])}</span>`,
    });
  }

  // Sort by from position
  decorations.sort((a, b) => a.from - b.from);

  // Build non-overlapping range set
  let lastTo = -1;
  for (const d of decorations) {
    if (d.from < lastTo) continue;

    if (d.isLine) {
      builder.add(d.from, d.to, Decoration.replace({
        widget: new InlineWidget(d.html, 'cm-preview-line'),
      }));
    } else {
      // Hide open marker
      builder.add(d.from, d.from + d.oLen,
        Decoration.replace({}));
      // Style inner content
      builder.add(d.from + d.oLen, d.to - d.cLen,
        Decoration.mark({ class: d.cls }));
      // Hide close marker
      builder.add(d.to - d.cLen, d.to,
        Decoration.replace({}));
    }
    lastTo = d.to;
  }

  return builder.finish();
}

function escHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ── ViewPlugin ────────────────────────────────────────────────────

export const livePreviewPlugin = ViewPlugin.fromClass(
  class {
    constructor(view) {
      this.decorations = buildDecorations(view);
    }
    update(update) {
      if (update.docChanged || update.selectionSet || update.viewportChanged) {
        this.decorations = buildDecorations(update.view);
      }
    }
  },
  { decorations: v => v.decorations }
);

// ── Theme for preview classes ─────────────────────────────────────

export const livePreviewTheme = EditorView.theme({
  '.cm-preview-bold':       { fontWeight: '600' },
  '.cm-preview-italic':     { fontStyle: 'italic' },
  '.cm-preview-bolditalic': { fontWeight: '600', fontStyle: 'italic' },
  '.cm-preview-code': {
    fontFamily: 'var(--mono)',
    fontSize: '.88em',
    background: 'var(--bg2)',
    padding: '.05em .28em',
    borderRadius: '2px',
  },
  '.cm-preview-highlight': {
    background: 'rgba(255,255,150,.15)',
    padding: '.05em .15em',
    borderRadius: '2px',
  },
  '.cm-preview-h1': { fontSize: '1.4em', fontWeight: '600', color: 'var(--text)' },
  '.cm-preview-h2': { fontSize: '1.2em', fontWeight: '600', color: 'var(--text)' },
  '.cm-preview-h3': { fontSize: '1.05em', fontWeight: '600', color: 'var(--text)' },
  '.cm-preview-h4': { fontSize: '1em', fontWeight: '600', color: 'var(--text2)' },
  '.cm-preview-line': { display: 'block' },
});