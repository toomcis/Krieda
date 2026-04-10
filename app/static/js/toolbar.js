/**
 * toolbar.js
 * Always anchored to one of 4 edges of the editor pane.
 * Default: left edge, vertically centered (Photoshop style).
 * Drag to any edge to re-anchor. Never free-floating.
 */

const MARGIN = 8;
const THRESHOLD = 80;

const ZONES = [
  { id:'left-start',    edge:'left',   align:'start'  },
  { id:'left-center',   edge:'left',   align:'center' },
  { id:'left-end',      edge:'left',   align:'end'    },
  { id:'right-start',   edge:'right',  align:'start'  },
  { id:'right-center',  edge:'right',  align:'center' },
  { id:'right-end',     edge:'right',  align:'end'    },
  { id:'top-start',     edge:'top',    align:'start'  },
  { id:'top-center',    edge:'top',    align:'center' },
  { id:'top-end',       edge:'top',    align:'end'    },
  { id:'bottom-start',  edge:'bottom', align:'start'  },
  { id:'bottom-center', edge:'bottom', align:'center' },
  { id:'bottom-end',    edge:'bottom', align:'end'    },
];

function nearest(relX, relY, W, H) {
  const dL=relX, dR=W-relX, dT=relY, dB=H-relY;
  const min=Math.min(dL,dR,dT,dB);
  if (min > THRESHOLD) return null;
  const edge = min===dL?'left': min===dR?'right': min===dT?'top':'bottom';
  const isVert = edge==='left'||edge==='right';
  const pos = isVert ? relY/H : relX/W;
  const align = pos<0.33?'start': pos>0.67?'end':'center';
  return ZONES.find(z=>z.edge===edge&&z.align===align);
}

function snapCSS(zone) {
  const m = MARGIN+'px';
  const css = { position:'absolute' };
  if (zone.edge==='left')   css.left   = m;
  if (zone.edge==='right')  css.right  = m;
  if (zone.edge==='top')    css.top    = m;
  if (zone.edge==='bottom') css.bottom = m;

  const vert = zone.edge==='left'||zone.edge==='right';
  if (vert) {
    if      (zone.align==='start')  css.top    = m;
    else if (zone.align==='end')    css.bottom = m;
    else { css.top='50%'; css.transform='translateY(-50%)'; }
  } else {
    if      (zone.align==='start')  css.left  = m;
    else if (zone.align==='end')    css.right = m;
    else { css.left='50%'; css.transform='translateX(-50%)'; }
  }
  return css;
}

function applyCSS(el, css) {
  // Reset first
  ['position','top','bottom','left','right','transform'].forEach(p => el.style[p]='');
  Object.assign(el.style, css);
}

function applySnap(el, zone) {
  el.dataset.edge    = zone.edge;
  el.dataset.align   = zone.align;
  el.dataset.vertical = (zone.edge==='left'||zone.edge==='right') ? 'true' : 'false';
  applyCSS(el, snapCSS(zone));
}

export function initToolbar(containerEl, toolbarEl) {
  if (!containerEl || !toolbarEl) return;

  // Ghost
  const ghost = document.createElement('div');
  ghost.className = 'toolbar-snap-ghost';
  ghost.style.display = 'none';
  containerEl.appendChild(ghost);

  let dragging = false, pendingZone = null;

  const handle = toolbarEl.querySelector('[data-handle]');
  if (!handle) return;

  // Default: left-center
  applySnap(toolbarEl, ZONES.find(z=>z.id==='left-center'));

  handle.addEventListener('mousedown', e => {
    dragging = true;
    // Switch to fixed for free dragging
    const r = toolbarEl.getBoundingClientRect();
    toolbarEl.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;z-index:901;transition:none;`;
    toolbarEl.dataset.vertical = toolbarEl.dataset.vertical; // keep
    e.preventDefault();
  });

  document.addEventListener('mousemove', e => {
    if (!dragging) return;
    // Clamp to viewport so it can't escape
    const tw = toolbarEl.offsetWidth, th = toolbarEl.offsetHeight;
    const x = Math.max(0, Math.min(e.clientX - tw/2, window.innerWidth  - tw));
    const y = Math.max(0, Math.min(e.clientY - th/2, window.innerHeight - th));
    toolbarEl.style.left = x+'px';
    toolbarEl.style.top  = y+'px';

    // Find snap zone
    const cr = containerEl.getBoundingClientRect();
    const zone = nearest(e.clientX - cr.left, e.clientY - cr.top, cr.width, cr.height);

    if (zone !== pendingZone) {
      pendingZone = zone;
      if (!zone) {
        ghost.style.display = 'none';
      } else {
        ghost.style.display = 'block';
        ghost.dataset.vertical = (zone.edge==='left'||zone.edge==='right') ? 'true' : 'false';
        applyCSS(ghost, snapCSS(zone));
        // Size ghost like toolbar
        const tw2 = toolbarEl.offsetWidth, th2 = toolbarEl.offsetHeight;
        if (ghost.dataset.vertical==='true') {
          ghost.style.width = th2+'px'; ghost.style.height = tw2+'px';
        } else {
          ghost.style.width = tw2+'px'; ghost.style.height = th2+'px';
        }
      }
    }
  });

  document.addEventListener('mouseup', () => {
    if (!dragging) return;
    dragging = false;
    ghost.style.display = 'none';

    const snapTo = pendingZone || ZONES.find(z=>z.id==='left-center');
    pendingZone = null;
    applySnap(toolbarEl, snapTo);
  });
}