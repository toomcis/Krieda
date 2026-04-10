// app.js — helpers used across all pages

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

// ── Tag input ─────────────────────────────────────────────────────
function TagInput(wrapEl, initial = []) {
  const tags = [...initial];

  const textInput = document.createElement('input');
  textInput.type = 'text';
  textInput.placeholder = 'add tag, press enter';
  textInput.autocomplete = 'off';
  wrapEl.appendChild(textInput);

  function render() {
    wrapEl.querySelectorAll('.tag-pill').forEach(p => p.remove());
    tags.forEach((tag, i) => {
      const pill = document.createElement('span');
      pill.className = 'tag tag-pill';
      pill.style.cursor = 'pointer';
      pill.innerHTML = `${tag} <span style="opacity:.4;font-size:.8em">×</span>`;
      pill.addEventListener('click', () => { tags.splice(i, 1); render(); });
      wrapEl.insertBefore(pill, textInput);
    });
  }

  textInput.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      const v = textInput.value.replace(/,/g, '').trim().toLowerCase();
      if (v && !tags.includes(v)) { tags.push(v); render(); }
      textInput.value = '';
    } else if (e.key === 'Backspace' && !textInput.value && tags.length) {
      tags.pop();
      render();
    }
  });

  render();
  return { getTags: () => [...tags] };
}

// ── Save note ─────────────────────────────────────────────────────
async function saveNote(noteId, payload) {
  if (noteId) payload.id = noteId;
  const res = await fetch('/api/notes/save', {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify(payload),
  });
  return res.json();
}

// ── Delete note ───────────────────────────────────────────────────
async function deleteNote(noteId) {
  if (!confirm('Delete this note permanently?')) return false;
  const res  = await fetch(`/api/notes/delete/${noteId}`, { method: 'DELETE' });
  const data = await res.json();
  if (data.ok) window.location.href = '/e';
  return data.ok;
}

// ── Mobile preview toggle ─────────────────────────────────────────
function initMobileToggle(shellEl, btn) {
  if (!btn) return;
  let preview = false;
  btn.addEventListener('click', () => {
    preview = !preview;
    shellEl.classList.toggle('show-preview', preview);
    btn.textContent = preview ? 'edit' : 'preview';
  });
}

// ── Draft cache ───────────────────────────────────────────────────
const DRAFT_PREFIX = 'md_draft_';

function saveDraft(noteId, content) {
  if (!content) return;
  const key = DRAFT_PREFIX + (noteId || 'new');
  try {
    localStorage.setItem(key, JSON.stringify({
      content,
      ts: Date.now(),
    }));
  } catch (_) {}
}

function loadDraft(noteId) {
  const key = DRAFT_PREFIX + (noteId || 'new');
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch (_) { return null; }
}

function clearDraft(noteId) {
  try {
    localStorage.removeItem(DRAFT_PREFIX + (noteId || 'new'));
  } catch (_) {}
}

function checkAndShowDraftBanner(noteId, serverContent, onRestore) {
  const draft = loadDraft(noteId);
  if (!draft) return;
  // Only show banner if draft is newer and different
  if (draft.content === serverContent) { clearDraft(noteId); return; }

  const bar = document.createElement('div');
  bar.className = 'draft-banner';
  const age = Math.round((Date.now() - draft.ts) / 60000);
  bar.innerHTML =
    `<span>unsaved draft from ${age < 1 ? 'just now' : age + 'm ago'}</span>` +
    `<button class="btn btn--sm btn--primary" id="draft-restore">restore</button>` +
    `<button class="btn btn--sm" id="draft-discard">discard</button>`;

  document.querySelector('.editor-meta')?.after(bar);

  document.getElementById('draft-restore').addEventListener('click', () => {
    onRestore(draft.content);
    bar.remove();
  });
  document.getElementById('draft-discard').addEventListener('click', () => {
    clearDraft(noteId);
    bar.remove();
  });
}

// ── Floating toolbar drag ─────────────────────────────────────────
function initFloatingToolbar(toolbarEl) {
  if (!toolbarEl) return;
  let isDragging = false, ox = 0, oy = 0;

  const handle = toolbarEl.querySelector('.ftb-handle');
  if (!handle) return;

  handle.addEventListener('mousedown', e => {
    isDragging = true;
    const rect = toolbarEl.getBoundingClientRect();
    ox = e.clientX - rect.left;
    oy = e.clientY - rect.top;
    toolbarEl.style.position = 'fixed';
    toolbarEl.style.zIndex   = '999';
    e.preventDefault();
  });

  document.addEventListener('mousemove', e => {
    if (!isDragging) return;
    toolbarEl.style.left = (e.clientX - ox) + 'px';
    toolbarEl.style.top  = (e.clientY - oy) + 'px';
    toolbarEl.style.right = 'auto';
    toolbarEl.style.bottom = 'auto';
  });

  document.addEventListener('mouseup', () => { isDragging = false; });
}

// ── Inline note link popup ────────────────────────────────────────
function NoteLinkPopup(editorInstance) {
  let popup = null;

  async function search(q) {
    const res = await fetch(`/api/notes/search?q=${encodeURIComponent(q)}`);
    const data = await res.json();
    return data.results || [];
  }

  function show(x, y, selectedText, onPick) {
    dismiss();
    popup = document.createElement('div');
    popup.className = 'note-link-popup';
    popup.style.left = x + 'px';
    popup.style.top  = y + 'px';
    popup.innerHTML  = `
      <div class="nlp-header">link to note</div>
      <input class="nlp-search" type="text" placeholder="search notes…" value="${selectedText}" autocomplete="off">
      <div class="nlp-results"></div>
    `;
    document.body.appendChild(popup);

    const input   = popup.querySelector('.nlp-search');
    const results = popup.querySelector('.nlp-results');

    async function doSearch(q) {
      results.innerHTML = '<span class="nlp-loading">searching…</span>';
      const items = await search(q || selectedText);
      if (!items.length) { results.innerHTML = '<span class="nlp-empty">no notes found</span>'; return; }
      results.innerHTML = '';
      items.slice(0, 5).forEach(item => {
        const el = document.createElement('div');
        el.className = 'nlp-item';
        el.innerHTML = `<span class="nlp-title">${item.title}</span><span class="nlp-sub">${item.subject_slug || ''}</span>`;
        el.addEventListener('click', () => {
          const url = `/v/${item.subject_slug}/${item.slug}`;
          onPick(selectedText || item.title, url);
          dismiss();
        });
        results.appendChild(el);
      });
    }

    doSearch(selectedText);

    const debouncedSearch = debounce(e => doSearch(e.target.value), 300);
    input.addEventListener('input', debouncedSearch);
    input.focus();

    setTimeout(() => {
      document.addEventListener('mousedown', outsideClick);
    }, 50);
  }

  function outsideClick(e) {
    if (popup && !popup.contains(e.target)) dismiss();
  }

  function dismiss() {
    if (popup) { popup.remove(); popup = null; }
    document.removeEventListener('mousedown', outsideClick);
  }

  return { show, dismiss };
}

// ── AI diff / Copilot-style accept/reject ─────────────────────────
function AIDiff(editorEl) {
  let overlay = null;

  function show(originalContent, newContent, onAccept, onReject) {
    dismiss();

    // Simple diff: find changed regions
    const origLines = originalContent.split('\n');
    const newLines  = newContent.split('\n');

    overlay = document.createElement('div');
    overlay.className = 'ai-diff-overlay';
    overlay.innerHTML = `
      <div class="ai-diff-header">
        <span>AI suggestion</span>
        <div class="ai-diff-actions">
          <button class="btn btn--sm btn--primary" id="ai-accept">accept all</button>
          <button class="btn btn--sm btn--danger"  id="ai-reject">reject</button>
        </div>
      </div>
      <div class="ai-diff-body prose" id="ai-diff-body"></div>
    `;

    const body = overlay.querySelector('#ai-diff-body');

    // Render new content with animated gradient shimmer on new/changed lines
    const maxLen = Math.max(origLines.length, newLines.length);
    let html = '';
    for (let i = 0; i < newLines.length; i++) {
      const isNew = i >= origLines.length || origLines[i] !== newLines[i];
      if (isNew) {
        html += `<div class="ai-diff-line ai-diff-line--new">${escapeHtml(newLines[i]) || '&nbsp;'}</div>`;
      } else {
        html += `<div class="ai-diff-line">${escapeHtml(newLines[i]) || '&nbsp;'}</div>`;
      }
    }
    body.innerHTML = html;

    editorEl.appendChild(overlay);

    overlay.querySelector('#ai-accept').addEventListener('click', () => {
      onAccept(newContent);
      dismiss();
    });
    overlay.querySelector('#ai-reject').addEventListener('click', () => {
      onReject();
      dismiss();
    });
  }

  // Show streaming content with the glowing gradient (before diff is ready)
  function showStreaming(containerEl) {
    dismiss();
    overlay = document.createElement('div');
    overlay.className = 'ai-diff-overlay ai-diff-overlay--streaming';
    overlay.innerHTML = `
      <div class="ai-diff-header">
        <span class="ai-diff-generating">generating<span class="ai-dots"></span></span>
        <button class="btn btn--sm" id="ai-cancel-stream">cancel</button>
      </div>
      <div class="ai-diff-stream prose" id="ai-stream-body"></div>
    `;
    containerEl.appendChild(overlay);
    return overlay.querySelector('#ai-stream-body');
  }

  function dismiss() {
    if (overlay) { overlay.remove(); overlay = null; }
  }

  return { show, showStreaming, dismiss };
}

function escapeHtml(str) {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

window.App = {
  debounce,
  TagInput,
  saveNote,
  deleteNote,
  initMobileToggle,
  saveDraft,
  loadDraft,
  clearDraft,
  checkAndShowDraftBanner,
  initFloatingToolbar,
  NoteLinkPopup,
  AIDiff,
};