/**
 * context-menu.js
 * Replaces the native context menu with a custom one.
 * Smart: shows different items based on what was right-clicked.
 */

let menuEl = null;
let currentItems = [];

// ── Build & show ──────────────────────────────────────────────────

function show(x, y, items) {
  dismiss();

  menuEl = document.createElement('div');
  menuEl.className = 'ctx-menu';
  menuEl.setAttribute('role', 'menu');

  for (const item of items) {
    if (item === 'sep') {
      const sep = document.createElement('div');
      sep.className = 'ctx-sep';
      menuEl.appendChild(sep);
      continue;
    }

    const btn = document.createElement('button');
    btn.className = 'ctx-item' + (item.danger ? ' ctx-item--danger' : '') + (item.disabled ? ' ctx-item--disabled' : '');
    btn.setAttribute('role', 'menuitem');
    if (item.disabled) btn.setAttribute('aria-disabled', 'true');

    const iconEl = document.createElement('span');
    iconEl.className = 'ctx-icon';
    iconEl.innerHTML = item.icon || '';

    const labelEl = document.createElement('span');
    labelEl.className = 'ctx-label';
    labelEl.textContent = item.label;

    if (item.shortcut) {
      const sc = document.createElement('span');
      sc.className = 'ctx-shortcut';
      sc.textContent = item.shortcut;
      btn.append(iconEl, labelEl, sc);
    } else {
      btn.append(iconEl, labelEl);
    }

    if (!item.disabled) {
      btn.addEventListener('click', e => {
        e.stopPropagation();
        dismiss();
        item.action?.();
      });
    }
    menuEl.appendChild(btn);
  }

  document.body.appendChild(menuEl);

  // Position — keep within viewport
  const vw = window.innerWidth, vh = window.innerHeight;
  const mw = menuEl.offsetWidth  || 200;
  const mh = menuEl.offsetHeight || 300;
  menuEl.style.left = Math.min(x, vw - mw - 8) + 'px';
  menuEl.style.top  = Math.min(y, vh - mh - 8) + 'px';

  // Animate in
  requestAnimationFrame(() => menuEl.classList.add('is-visible'));

  // Use pointerup to avoid firing on the same event that opened the menu
  // The 150ms delay ensures the right-click event is fully consumed first
  setTimeout(() => {
    document.addEventListener('pointerup', outsideClick);
    document.addEventListener('keydown',   onKeyDown);
  }, 150);
}

function dismiss() {
  if (!menuEl) return;
  menuEl.remove();
  menuEl = null;
  document.removeEventListener('keydown', onKeyDown);
  document.removeEventListener('pointerup', outsideClick);
}

function outsideClick(e) {
  if (menuEl && !menuEl.contains(e.target)) {
    dismiss();
  }
}

function onKeyDown(e) {
  if (!menuEl) return;
  if (e.key === 'Escape') { dismiss(); return; }
  const items = [...menuEl.querySelectorAll('.ctx-item:not(.ctx-item--disabled)')];
  const focused = menuEl.querySelector('.ctx-item:focus');
  const idx = items.indexOf(focused);
  if (e.key === 'ArrowDown') { items[(idx + 1) % items.length]?.focus(); e.preventDefault(); }
  if (e.key === 'ArrowUp')   { items[(idx - 1 + items.length) % items.length]?.focus(); e.preventDefault(); }
  if (e.key === 'Enter' && focused) { focused.click(); }
}

// ── Icons (Tabler outline SVGs, 16px) ────────────────────────────
const ICONS = {
  copy:    `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>`,
  cut:     `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="20" r="2"/><circle cx="6" cy="4" r="2"/><line x1="6" y1="6" x2="6" y2="18"/><path d="M6 6l12 8"/><path d="M6 18l12-8"/></svg>`,
  paste:   `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 2h6l2 4H7L9 2z"/><rect x="4" y="6" width="16" height="16" rx="2"/></svg>`,
  bold:    `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 4h8a4 4 0 0 1 0 8H6z"/><path d="M6 12h9a4 4 0 0 1 0 8H6z"/></svg>`,
  italic:  `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="4" x2="10" y2="4"/><line x1="14" y1="20" x2="5" y2="20"/><line x1="15" y1="4" x2="9" y2="20"/></svg>`,
  link:    `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
  notelink:`<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="9" y1="15" x2="15" y2="15"/></svg>`,
  ai:      `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96.44 2.5 2.5 0 0 1-2.96-3.08 3 3 0 0 1-.34-5.58 2.5 2.5 0 0 1 1.32-4.84A2.5 2.5 0 0 1 9.5 2"/><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96.44 2.5 2.5 0 0 0 2.96-3.08 3 3 0 0 0 .34-5.58 2.5 2.5 0 0 0-1.32-4.84A2.5 2.5 0 0 0 14.5 2"/></svg>`,
  fork:    `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><path d="M6 9v6"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>`,
  copylink:`<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
  hl:      `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 7l-4 10 3-1 4 2 4-2 3 1-4-10z"/><line x1="9" y1="7" x2="15" y2="7"/></svg>`,
  search:  `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>`,
};

// ── Context detection ─────────────────────────────────────────────

function getSelection() {
  const sel = window.getSelection();
  return sel && !sel.isCollapsed ? sel.toString().trim() : '';
}

function isInEditor() {
  return !!document.querySelector('.cm-editor');
}

function isViewPage() {
  return !!document.querySelector('.note-view');
}

// ── Build item list based on context ─────────────────────────────

async function buildItems(e, opts = {}) {
  const selected = getSelection();
  const hasText  = selected.length > 0;
  const inEditor = isInEditor();
  const inView   = isViewPage();

  // Check clipboard
  let hasClipboard = false;
  try {
    const text = await navigator.clipboard.readText();
    hasClipboard = text.length > 0;
  } catch (_) {
    hasClipboard = true; // can't detect, show anyway
  }

  const items = [];

  // ── Editor context ──────────────────────────────────────────
  if (inEditor) {
    if (hasText) {
      items.push({
        icon: ICONS.bold,
        label: 'Bold',
        shortcut: 'Ctrl+B',
        action: () => opts.onBold?.(),
      });
      items.push({
        icon: ICONS.italic,
        label: 'Italic',
        shortcut: 'Ctrl+I',
        action: () => opts.onItalic?.(),
      });
      items.push({
        icon: ICONS.hl,
        label: 'Highlight',
        shortcut: 'Ctrl+H',
        action: () => opts.onHighlight?.(),
      });
      items.push('sep');
      items.push({
        icon: ICONS.link,
        label: 'Add link…',
        action: () => opts.onLink?.(),
      });
      items.push({
        icon: ICONS.notelink,
        label: 'Link to note…',
        action: () => opts.onNoteLink?.(),
      });
      items.push('sep');
      if (opts.aiEnabled) {
        items.push({
          icon: ICONS.ai,
          label: 'AI: format selection',
          action: () => opts.onAiFormat?.(),
        });
        items.push('sep');
      }
    }

    items.push({
      icon: ICONS.copy,
      label: 'Copy',
      shortcut: 'Ctrl+C',
      disabled: !hasText,
      action: () => document.execCommand('copy'),
    });
    items.push({
      icon: ICONS.cut,
      label: 'Cut',
      shortcut: 'Ctrl+X',
      disabled: !hasText,
      action: () => document.execCommand('cut'),
    });
    items.push({
      icon: ICONS.paste,
      label: 'Paste',
      shortcut: 'Ctrl+V',
      disabled: !hasClipboard,
      action: async () => {
        try {
          const text = await navigator.clipboard.readText();
          opts.onPaste?.(text);
        } catch (_) {
          document.execCommand('paste');
        }
      },
    });

    if (opts.aiEnabled) {
      items.push('sep');
      items.push({
        icon: ICONS.ai,
        label: 'Open AI tools',
        shortcut: 'Ctrl+K',
        action: () => window.openAiPopup?.(),
      });
    }
  }

  // ── View page context ───────────────────────────────────────
  if (inView) {
    if (hasText) {
      items.push({
        icon: ICONS.copy,
        label: 'Copy selection',
        action: () => document.execCommand('copy'),
      });
      if (opts.aiEnabled) {
        items.push({
          icon: ICONS.search,
          label: 'Search for this…',
          action: () => {
            window.location.href = `/search?q=${encodeURIComponent(selected)}`;
          },
        });
      }
      items.push('sep');
    }
    items.push({
      icon: ICONS.copylink,
      label: 'Copy link to note',
      action: () => navigator.clipboard.writeText(location.href),
    });
    if (opts.noteId) {
      items.push({
        icon: ICONS.fork,
        label: 'Fork this note',
        action: () => opts.onFork?.(),
      });
    }
  }

  // ── Generic (browse, search, etc.) ─────────────────────────
  if (!inEditor && !inView) {
    if (hasText) {
      items.push({
        icon: ICONS.copy,
        label: 'Copy',
        action: () => document.execCommand('copy'),
      });
    }
    items.push({
      icon: ICONS.copylink,
      label: 'Copy page link',
      action: () => navigator.clipboard.writeText(location.href),
    });
  }

  return items;
}

// ── Mount ─────────────────────────────────────────────────────────

export function initContextMenu(opts = {}) {
  document.addEventListener('contextmenu', async e => {
    // Allow native context menu on input fields
    const tag = e.target.tagName.toLowerCase();
    if (tag === 'input' || tag === 'select') return;

    e.preventDefault();
    const items = await buildItems(e, opts);
    if (items.length === 0) return;
    show(e.clientX, e.clientY, items);
  });
}

export { dismiss as dismissMenu };