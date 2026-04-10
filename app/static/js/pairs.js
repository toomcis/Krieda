/**
 * pairs.js
 * CodeMirror 6 extension for auto-closing pairs and markdown marker completion.
 *
 * Handles:
 *   ( → ()   [ → []   { → {}   " → ""   ' → ''   ` → ``
 *   * → **   ** → ****  (markdown bold/italic)
 *   = → == (highlight open, if followed by =)
 *
 * Also: skip-over closing char if already typed, backspace deletes pair.
 */
import { keymap }       from 'https://esm.sh/@codemirror/view@6';
import { EditorSelection } from 'https://esm.sh/@codemirror/state@6';

const PAIRS = {
  '(':  ')',
  '[':  ']',
  '{':  '}',
  '"':  '"',
  "'":  "'",
};

// Characters that should not auto-close ' when preceded by them (contractions)
const WORD_CHARS = /\w/;

function getContext(state) {
  const sel   = state.selection.main;
  const line  = state.doc.lineAt(sel.from);
  const before = state.sliceDoc(line.from, sel.from);
  const after  = state.sliceDoc(sel.to, line.to);
  const charBefore = before.slice(-1);
  const charAfter  = after.slice(0, 1);
  return { sel, before, after, charBefore, charAfter };
}

// ── Generic pair handler ──────────────────────────────────────────
function makePairHandler(open, close) {
  return ({ state, dispatch }) => {
    const { sel, charBefore, charAfter } = getContext(state);

    // If text selected → wrap selection
    if (!sel.empty) {
      const text = state.sliceDoc(sel.from, sel.to);
      dispatch(state.update({
        changes: { from: sel.from, to: sel.to, insert: open + text + close },
        selection: EditorSelection.cursor(sel.from + 1 + text.length),
      }));
      return true;
    }

    // Skip ' if preceded by word char (contraction: don't, it's)
    if (open === "'" && WORD_CHARS.test(charBefore)) return false;

    // Skip-over: if next char is the close char, just move cursor
    if (charAfter === close && open !== close) {
      dispatch(state.update({
        selection: EditorSelection.cursor(sel.from + 1),
      }));
      return true;
    }

    // For symmetric pairs (" " and ' '), toggle off if already inside
    if (open === close && charAfter === close) {
      dispatch(state.update({
        selection: EditorSelection.cursor(sel.from + 1),
      }));
      return true;
    }

    // Insert pair
    dispatch(state.update({
      changes: { from: sel.from, insert: open + close },
      selection: EditorSelection.cursor(sel.from + 1),
    }));
    return true;
  };
}

// ── Backspace: delete pair ────────────────────────────────────────
function backspacePair({ state, dispatch }) {
  const { sel, charBefore, charAfter } = getContext(state);
  if (!sel.empty) return false;

  const close = PAIRS[charBefore];
  const mdClose = charBefore === '*' && charAfter === '*'  ? '*'  : null;
  const mdClose4 = charBefore === '*' && state.sliceDoc(sel.from - 1, sel.from + 3) === '***' ? null : null;

  if (close && charAfter === close) {
    dispatch(state.update({
      changes: { from: sel.from - 1, to: sel.from + 1, insert: '' },
      selection: EditorSelection.cursor(sel.from - 1),
    }));
    return true;
  }

  // Delete ** pair
  if (charBefore === '*' && charAfter === '*') {
    dispatch(state.update({
      changes: { from: sel.from - 1, to: sel.from + 1, insert: '' },
      selection: EditorSelection.cursor(sel.from - 1),
    }));
    return true;
  }

  return false;
}

// ── Markdown * handler ────────────────────────────────────────────
// * → **|**  (cursor between the pairs)
// ** → ***|***
function starHandler({ state, dispatch }) {
  const { sel, before, after } = getContext(state);
  if (!sel.empty) {
    // Wrap selection in ** bold
    const text = state.sliceDoc(sel.from, sel.to);
    dispatch(state.update({
      changes: { from: sel.from, to: sel.to, insert: '**' + text + '**' },
      selection: EditorSelection.cursor(sel.from + 2 + text.length),
    }));
    return true;
  }

  const twoBack  = before.slice(-2);
  const fourBack = before.slice(-4);

  // Already have **** → don't add more
  if (fourBack === '****') return false;

  // Typing 3rd * → make it *** ***
  if (twoBack === '**') {
    dispatch(state.update({
      changes: { from: sel.from, insert: '*' },
      selection: EditorSelection.cursor(sel.from + 1),
    }));
    return false; // let default handle, result is *** which is fine
  }

  // Typing 2nd * → complete to **** with cursor in middle
  if (before.slice(-1) === '*' && after.slice(0, 1) === '*') {
    // Already closing *, just move through
    dispatch(state.update({
      selection: EditorSelection.cursor(sel.from + 1),
    }));
    return true;
  }

  if (before.slice(-1) === '*' && after.slice(0, 2) !== '**') {
    // Second * typed, complete to **** cursor in middle
    // before ends with *, we're adding another *
    // Result should be: **|**
    dispatch(state.update({
      changes: { from: sel.from, insert: '**' },
      selection: EditorSelection.cursor(sel.from + 1),
    }));
    return true;
  }

  // First * → insert **  cursor in middle
  dispatch(state.update({
    changes: { from: sel.from, insert: '**' },
    selection: EditorSelection.cursor(sel.from + 1),
  }));
  return true;
}

// ── Backtick handler ─────────────────────────────────────────────
// ` → ``  (inline code)
// ``` (3 ticks at line start) → code block
function backtickHandler({ state, dispatch }) {
  const { sel, before, after } = getContext(state);

  if (!sel.empty) {
    const text = state.sliceDoc(sel.from, sel.to);
    dispatch(state.update({
      changes: { from: sel.from, to: sel.to, insert: '`' + text + '`' },
      selection: EditorSelection.cursor(sel.from + 1 + text.length),
    }));
    return true;
  }

  // Skip-over closing backtick
  if (after.slice(0, 1) === '`') {
    dispatch(state.update({
      selection: EditorSelection.cursor(sel.from + 1),
    }));
    return true;
  }

  // `` + ` at start of line → code block
  if (before.endsWith('``') && before.trimStart() === '``') {
    dispatch(state.update({
      changes: { from: sel.from - 2, to: sel.from, insert: '```\n\n```' },
      selection: EditorSelection.cursor(sel.from - 2 + 4),
    }));
    return true;
  }

  // Insert ``
  dispatch(state.update({
    changes: { from: sel.from, insert: '``' },
    selection: EditorSelection.cursor(sel.from + 1),
  }));
  return true;
}

// ── = handler for ==highlight== ───────────────────────────────────
function equalsHandler({ state, dispatch }) {
  const { sel, before, after } = getContext(state);
  if (!sel.empty) return false;

  // Skip-over == close
  if (before.slice(-1) === '=' && after.slice(0, 2) === '==') {
    dispatch(state.update({
      selection: EditorSelection.cursor(sel.from + 2),
    }));
    return true;
  }

  // Second = typed (before ends with =) → complete to ====, cursor in middle
  if (before.slice(-1) === '=' && after.slice(0, 1) !== '=') {
    dispatch(state.update({
      changes: { from: sel.from, insert: '==' },
      selection: EditorSelection.cursor(sel.from + 1),
    }));
    return true;
  }

  return false; // let default type the =
}

// ── Export the keymap extension ───────────────────────────────────
export const pairsKeymap = keymap.of([
  { key: '(',  run: makePairHandler('(', ')') },
  { key: '[',  run: makePairHandler('[', ']') },
  { key: '{',  run: makePairHandler('{', '}') },
  { key: '"',  run: makePairHandler('"', '"') },
  { key: "'",  run: makePairHandler("'", "'") },
  { key: '*',  run: starHandler },
  { key: '`',  run: backtickHandler },
  { key: '=',  run: equalsHandler },
  { key: 'Backspace', run: backspacePair },
]);