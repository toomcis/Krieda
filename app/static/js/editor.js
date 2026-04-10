/**
 * editor.js — CodeMirror 6 factory
 * Features:
 *  - Live preview decorations (from live-preview.js)
 *  - Autocomplete pairs (from pairs.js)
 *  - Inline lint: wavy red underline on error lines
 *  - Thin right gutter with red dot markers (scrollbar-style)
 *  - Hover tooltip showing the error message
 *  - onStats({words,chars}) callback
 *  - rebuildEditor() for switching Live/Code mode
 */

import { EditorState }                       from 'https://esm.sh/@codemirror/state@6';
import { EditorView, keymap, lineNumbers,
         highlightActiveLine, drawSelection,
         gutter, GutterMarker }              from 'https://esm.sh/@codemirror/view@6';
import { history, historyKeymap,
         defaultKeymap, indentWithTab }      from 'https://esm.sh/@codemirror/commands@6';
import { markdown, markdownLanguage }        from 'https://esm.sh/@codemirror/lang-markdown@6';
import { syntaxHighlighting,
         defaultHighlightStyle }            from 'https://esm.sh/@codemirror/language@6';
import { StateField, RangeSetBuilder }       from 'https://esm.sh/@codemirror/state@6';
import { Decoration, ViewPlugin }            from 'https://esm.sh/@codemirror/view@6';

import { livePreviewPlugin, livePreviewTheme } from './live-preview.js';
import { pairsKeymap }                         from './pairs.js';

// ── Lint ──────────────────────────────────────────────────────────
const RULES = [
  { test: s => /^#{1,6}\s+-\s+/.test(s),                          msg: 'heading + dash — did you mean a list?' },
  { test: s => (s.match(/\*\*/g)||[]).length % 2 !== 0,           msg: 'unclosed bold (**)' },
  { test: s => (s.replace(/\*\*/g,'').match(/\*/g)||[]).length%2, msg: 'unclosed italic (*)' },
  { test: s => (s.match(/`/g)||[]).length % 2 !== 0,              msg: 'unclosed inline code (`)' },
];

function lint(doc) {
  const errors = []; let fence = false;
  doc.split('\n').forEach((raw, i) => {
    if (raw.startsWith('```')) { fence = !fence; return; }
    if (fence) return;
    const s = raw.replace(/`[^`]*`/g, '');
    for (const r of RULES) { if (r.test(s)) { errors.push({ line: i+1, msg: r.msg }); break; } }
  });
  return errors;
}

const lintField = StateField.define({
  create: s  => lint(s.doc.toString()),
  update: (v, tr) => tr.docChanged ? lint(tr.state.doc.toString()) : v,
});

// ── Inline underline ──────────────────────────────────────────────
const lintUnderline = ViewPlugin.fromClass(class {
  constructor(v) { this.deco = this._build(v); }
  update(u) { if (u.docChanged) this.deco = this._build(u.view); }
  _build(view) {
    const b = new RangeSetBuilder();
    for (const { line } of view.state.field(lintField)) {
      if (line > view.state.doc.lines) continue;
      const l = view.state.doc.line(line);
      if (l.from < l.to) b.add(l.from, l.to, Decoration.mark({ class: 'cm-lint-mark' }));
    }
    return b.finish();
  }
}, { decorations: v => v.deco });

// ── Hover tooltip ─────────────────────────────────────────────────
const lintHover = EditorView.domEventHandlers({
  mousemove(e, view) {
    document.querySelector('.cm-lint-hover')?.remove();
    const errors = view.state.field(lintField);
    if (!errors.length) return;
    const pos = view.posAtCoords({ x: e.clientX, y: e.clientY });
    if (pos == null) return;
    const err = errors.find(er => er.line === view.state.doc.lineAt(pos).number);
    if (!err) return;
    const tip = document.createElement('div');
    tip.className = 'cm-lint-hover';
    tip.textContent = '⚠ ' + err.msg;
    tip.style.cssText = `position:fixed;z-index:900;left:${e.clientX+14}px;top:${e.clientY-36}px;`;
    document.body.appendChild(tip);
  },
  mouseleave() { document.querySelector('.cm-lint-hover')?.remove(); },
});

// ── Scrollbar-side gutter markers ─────────────────────────────────
class LintDot extends GutterMarker {
  constructor(msg) { super(); this.msg = msg; }
  toDOM() {
    const d = document.createElement('div');
    d.className = 'cm-lint-dot'; d.title = this.msg;
    return d;
  }
}
const lintGutter = gutter({
  class: 'cm-lint-gutter',
  markers(view) {
    const b = new RangeSetBuilder();
    for (const { line, msg } of view.state.field(lintField)) {
      if (line > view.state.doc.lines) continue;
      const l = view.state.doc.line(line);
      b.add(l.from, l.from, new LintDot(msg));
    }
    return b.finish();
  },
  initialSpacer: () => new LintDot(''),
});

// ── List continuation ─────────────────────────────────────────────
function listContinue({ state, dispatch }) {
  const sel = state.selection.main; if (!sel.empty) return false;
  const line = state.doc.lineAt(sel.from);
  const m = line.text.match(/^(\s*)([-*+]|\d+\.)\s+(.*)$/);
  if (!m) return false;
  const [, indent, marker, rest] = m;
  if (!rest.trim()) { dispatch(state.update({ changes:{from:line.from,to:line.to,insert:''}, selection:{anchor:line.from} })); return true; }
  const next = /^\d+$/.test(marker) ? String(parseInt(marker)+1)+'.' : marker;
  const ins = '\n'+indent+next+' ';
  dispatch(state.update({ changes:{from:sel.from,insert:ins}, selection:{anchor:sel.from+ins.length} }));
  return true;
}

// ── Wrap / prefix ─────────────────────────────────────────────────
function wrapSel(view, open, close=open) {
  const sel=view.state.selection.main, text=sel.empty?'':view.state.sliceDoc(sel.from,sel.to);
  view.dispatch({ changes:{from:sel.from,to:sel.to,insert:open+text+close}, selection:{anchor:sel.from+open.length+text.length+close.length} });
  view.focus();
}
function lineStart(view, prefix) {
  const line=view.state.doc.lineAt(view.state.selection.main.from), has=line.text.startsWith(prefix);
  view.dispatch({ changes: has ? {from:line.from,to:line.from+prefix.length,insert:''} : {from:line.from,insert:prefix} });
  view.focus();
}
export function insertNoteLink(view, displayText, url) {
  const sel=view.state.selection.main, selected=sel.empty?displayText:view.state.sliceDoc(sel.from,sel.to);
  const insert=`[${selected}](${url})`;
  view.dispatch({ changes:{from:sel.from,to:sel.to,insert}, selection:{anchor:sel.from+insert.length} });
  view.focus();
}
export function replaceContent(view, c) {
  view.dispatch({ changes:{from:0,to:view.state.doc.length,insert:c} }); view.focus();
}

// ── Stats ─────────────────────────────────────────────────────────
function calcStats(text) {
  return { words: text.trim() ? text.trim().split(/\s+/).length : 0, chars: text.length };
}

// ── Theme ─────────────────────────────────────────────────────────
const baseTheme = EditorView.theme({
  '&':             { background:'var(--bg)', color:'var(--text)', height:'100%' },
  '.cm-scroller':  { overflow:'auto' },
  '.cm-content':   { padding:'1.5rem 2rem 1.5rem 1.5rem', caretColor:'var(--text)', fontSize:'.95rem', lineHeight:'1.85', fontFamily:'var(--sans)' },
  '.cm-line':             { lineHeight:'1.85' },
  '.cm-activeLine':       { background:'rgba(255,255,255,.016)' },
  '.cm-cursor':           { borderLeftColor:'var(--text)', borderLeftWidth:'2px' },
  '.cm-gutters':          { background:'var(--bg1)', borderRight:'1px solid var(--border)', color:'var(--text3)', minWidth:'2.5rem' },
  '.cm-activeLineGutter': { background:'rgba(255,255,255,.03)' },
  '&.cm-focused .cm-selectionBackground, .cm-selectionBackground': { background:'var(--bg3) !important' },
  '.cm-lint-gutter': { width:'5px', background:'transparent' },
  '.cm-lint-dot':    { width:'3px', height:'8px', borderRadius:'2px', background:'#b94040', cursor:'pointer', marginLeft:'1px' },
  '.cm-lint-mark':   { textDecoration:'underline wavy #b94040', textUnderlineOffset:'3px' },
});

// ── Factory ───────────────────────────────────────────────────────
function buildExtensions(onChange, onStats, liveMode) {
  return [
    history(), highlightActiveLine(), drawSelection(),
    markdown({ base: markdownLanguage }),
    syntaxHighlighting(defaultHighlightStyle),
    baseTheme, lintField, lintUnderline, lintGutter, lintHover,
    pairsKeymap,
    keymap.of([
      { key:'Enter', run:listContinue },
      { key:'Mod-b', run:v=>{wrapSel(v,'**');return true;} },
      { key:'Mod-i', run:v=>{wrapSel(v,'*');return true;} },
      { key:'Mod-e', run:v=>{wrapSel(v,'`');return true;} },
      { key:'Mod-h', run:v=>{wrapSel(v,'==');return true;} },
      ...defaultKeymap, ...historyKeymap, indentWithTab,
    ]),
    EditorView.updateListener.of(u => {
      if (!u.docChanged) return;
      const txt = u.state.doc.toString();
      onChange?.(txt); onStats?.(calcStats(txt));
    }),
    ...(liveMode ? [livePreviewPlugin, livePreviewTheme] : [lineNumbers()]),
  ];
}

export function createEditor({ container, content='', onChange, onStats, liveMode=true }) {
  const state = EditorState.create({ doc:content, extensions:buildExtensions(onChange, onStats, liveMode) });
  const view  = new EditorView({ state, parent:container });
  onStats?.(calcStats(content));
  return {
    view,
    getContent:     ()     => view.state.doc.toString(),
    wrap:           (o,c)  => wrapSel(view,o,c),
    lineStart:      p      => lineStart(view,p),
    insertNoteLink: (t,u)  => insertNoteLink(view,t,u),
    replaceContent: c      => replaceContent(view,c),
    getLintErrors:  ()     => view.state.field(lintField),
  };
}

export function rebuildEditor({ container, content, onChange, onStats, liveMode }) {
  container.innerHTML = '';
  return createEditor({ container, content, onChange, onStats, liveMode });
}