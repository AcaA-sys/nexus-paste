window.Nexus = window.Nexus || {};

(function() {
  const canvas = document.getElementById('boardCanvas');
  const wrap = document.getElementById('canvasWrap');
  const ctx = canvas.getContext('2d');
  let isPanning = false, panStart = { x: 0, y: 0 }, hoverPad = null;
  let boxStart = null, boxEnd = null, boxDeselect = false;

  function isBottomMirror() {
    return document.getElementById('layerFilter').value === 'B';
  }

  function toScreen(wx, wy) {
    const c = Nexus.state.cam;
    const sx = isBottomMirror() ? (canvas.width - (c.x + wx * c.scale)) : (c.x + wx * c.scale);
    return [sx, canvas.height - (c.y + wy * c.scale)];
  }

  function toWorld(sx, sy) {
    const c = Nexus.state.cam;
    const rawX = isBottomMirror() ? (canvas.width - sx) : sx;
    return [(rawX - c.x) / c.scale, (canvas.height - sy - c.y) / c.scale];
  }

  Nexus.fitView = function() {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const curLayBox = document.getElementById('layerFilter').value; Nexus.state.pads.forEach(p => { if (curLayBox !== 'ALL' && p.layer !== curLayBox) return;
      minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x);
      minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y);
    });
    Nexus.state.paths.forEach(path => path.points.forEach(pt => {
      minX = Math.min(minX, pt[0]); maxX = Math.max(maxX, pt[0]);
      minY = Math.min(minY, pt[1]); maxY = Math.max(maxY, pt[1]);
    }));
    if (!isFinite(minX)) return;
    const w = Math.max(10, maxX - minX);
    const h = Math.max(10, maxY - minY);
    const sc = Math.min((canvas.width - 80) / w, (canvas.height - 80) / h);
    Nexus.state.cam.scale = Math.max(1, Math.min(40, sc));
    Nexus.state.cam.x = 40 - minX * Nexus.state.cam.scale;
    Nexus.state.cam.y = 40 - minY * Nexus.state.cam.scale;
    Nexus.draw();
  };

  Nexus.draw = function() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const c = Nexus.state.cam;
    const layer = document.getElementById('layerFilter').value;
    const showLabels = document.getElementById('showLabels').checked;
    const showRoute = document.getElementById('showRoute').checked;

    // Сетка 10 мм
    ctx.strokeStyle = '#1e222b';
    ctx.lineWidth = 1;
    const stepPx = 10 * c.scale;
    if (stepPx > 8) {
      for (let x = c.x % stepPx; x < canvas.width; x += stepPx) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height); ctx.stroke();
      }
      for (let y = (canvas.height - c.y) % stepPx; y < canvas.height; y += stepPx) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(canvas.width, y); ctx.stroke();
      }
    }

    // Векторные контуры (DXF / SVG)
    Nexus.state.paths.forEach(path => {
      if (path.points.length < 2) return;
      ctx.strokeStyle = path.selected ? '#63b3ed' : '#4a5568';
      ctx.lineWidth = Math.max(2, (parseFloat(document.getElementById('beadWidth').value) || 0.8) * c.scale);
      ctx.beginPath();
      path.points.forEach((pt, idx) => {
        const [sx, sy] = toScreen(pt[0], pt[1]);
        if (idx === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
      });
      ctx.stroke();
      const [stX, stY] = toScreen(path.points[0][0], path.points[0][1]);
      ctx.fillStyle = '#f6ad55';
      ctx.beginPath(); ctx.arc(stX, stY, 4, 0, Math.PI * 2); ctx.fill();
    });

    // Траектория обхода
    const visPads = Nexus.state.pads.filter(p => layer === 'ALL' || p.layer === layer);
    if (showRoute) {
      const sel = visPads.filter(p => p.selected);
      if (sel.length > 1) {
        ctx.strokeStyle = 'rgba(236, 201, 75, 0.35)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        sel.forEach((p, i) => {
          const [sx, sy] = toScreen(p.x, p.y);
          if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
        });
        ctx.stroke();
      }
    }

    // Контактные площадки и динамическая маркировка
    const drawnComps = new Set();
    visPads.forEach(p => {
      const [sx, sy] = toScreen(p.x, p.y);
      const pw = Math.max(3, p.w * c.scale);
      const ph = Math.max(3, p.h * c.scale);
      ctx.fillStyle = p.selected ? (p.nozzle === 2 ? '#ecc94b' : '#48bb78') : '#4a5568';
      ctx.fillRect(sx - pw / 2, sy - ph / 2, pw, ph);

      if (p.selected && c.scale > 4) {
        ctx.fillStyle = '#1a202c';
        Nexus.generatePadDots(p).forEach(d => {
          const [dx, dy] = toScreen(d[0], d[1]);
          ctx.beginPath(); ctx.arc(dx, dy, 1.8, 0, Math.PI * 2); ctx.fill();
        });
      }

      if (showLabels && c.scale > 3.5 && p.comp) {
        if (!drawnComps.has(p.comp)) {
          drawnComps.add(p.comp);
          const fSize = Math.max(8, Math.round(c.scale * 1.3));
          ctx.fillStyle = '#f7fafc';
          ctx.font = 'bold ' + fSize + 'px sans-serif';
          ctx.fillText(p.comp, sx + pw / 2 + 4, sy - 3);
        }
        if (c.scale > 12) {
          const pinSize = Math.max(7, Math.round(c.scale * 0.55));
          ctx.fillStyle = '#1a202c';
          ctx.font = 'bold ' + pinSize + 'px sans-serif';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(String(p.pin || ''), sx, sy);
          ctx.textAlign = 'left';
          ctx.textBaseline = 'alphabetic';
        }
      }
    });

    // Рамка выделения (Box Select)
    if (boxStart && boxEnd) {
      const rx = Math.min(boxStart.sx, boxEnd.sx);
      const ry = Math.min(boxStart.sy, boxEnd.sy);
      const rw = Math.abs(boxEnd.sx - boxStart.sx);
      const rh = Math.abs(boxEnd.sy - boxStart.sy);
      ctx.fillStyle = boxDeselect ? 'rgba(252, 129, 129, 0.18)' : 'rgba(99, 179, 237, 0.18)';
      ctx.strokeStyle = boxDeselect ? '#fc8181' : '#63b3ed';
      ctx.lineWidth = 1.5;
      ctx.setLineDash([4, 3]);
      ctx.fillRect(rx, ry, rw, rh);
      ctx.strokeRect(rx, ry, rw, rh);
      ctx.setLineDash([]);
    }

    // Всплывающая подсказка при наведении
    if (hoverPad && !boxStart) {
      const [hx, hy] = toScreen(hoverPad.x, hoverPad.y);
      const volStr = (hoverPad.vol || 0).toFixed(4);
      const txt = hoverPad.comp + ':' + hoverPad.pin + ' | ' + volStr + ' мм³ | Сопло ' + hoverPad.nozzle;
      ctx.font = 'bold 12px sans-serif';
      const tw = ctx.measureText(txt).width + 14;
      ctx.fillStyle = 'rgba(26, 32, 44, 0.92)';
      ctx.strokeStyle = '#63b3ed';
      ctx.lineWidth = 1;
      ctx.fillRect(hx + 10, hy - 26, tw, 22);
      ctx.strokeRect(hx + 10, hy - 26, tw, 22);
      ctx.fillStyle = '#ebf8ff';
      ctx.fillText(txt, hx + 17, hy - 11);
    }

    // Реперные знаки (FID)
    Nexus.state.fiducials.forEach(f => {
      const [sx, sy] = toScreen(f.x, f.y);
      ctx.strokeStyle = '#fc8181';
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(sx, sy, 7, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(sx - 10, sy); ctx.lineTo(sx + 10, sy);
      ctx.moveTo(sx, sy - 10); ctx.lineTo(sx, sy + 10); ctx.stroke();
    });
  };

  function resize() {
    canvas.width = wrap.clientWidth;
    canvas.height = wrap.clientHeight;
    Nexus.draw();
  }
  window.addEventListener('resize', resize);

  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    const [wx, wy] = toWorld(mx, my);
    const factor = e.deltaY < 0 ? 1.18 : 0.85;
    Nexus.state.cam.scale = Math.max(0.5, Math.min(100, Nexus.state.cam.scale * factor));
    Nexus.state.cam.x = mx - wx * Nexus.state.cam.scale;
    Nexus.state.cam.y = (canvas.height - my) - wy * Nexus.state.cam.scale;
    Nexus.draw();
  }, { passive: false });

  canvas.addEventListener('mousedown', e => {
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    if (e.button === 1 || e.button === 2 || e.shiftKey) {
      isPanning = true;
      panStart = { x: mx - Nexus.state.cam.x, y: my + Nexus.state.cam.y };
      return;
    }
    const [wx, wy] = toWorld(mx, my);
    if (Nexus.state.tool === 'fid') {
      Nexus.state.fiducials.push({ id: 'FID' + (Nexus.state.fiducials.length + 1), x: wx, y: wy });
      Nexus.setTool('select');
      Nexus.updateStats();
      Nexus.draw();
      return;
    }
    boxStart = { sx: mx, sy: my, wx: wx, wy: wy };
    boxEnd = { sx: mx, sy: my, wx: wx, wy: wy };
    boxDeselect = e.altKey;
  });

  canvas.addEventListener('mousemove', e => {
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left, my = e.clientY - rect.top;
    if (isPanning) {
      Nexus.state.cam.x = mx - panStart.x;
      Nexus.state.cam.y = panStart.y - my;
      Nexus.draw();
      return;
    }
    const [wx, wy] = toWorld(mx, my);
    document.getElementById('coordText').textContent = 'X: ' + wx.toFixed(2) + ' | Y: ' + wy.toFixed(2);

    if (boxStart) {
      boxEnd = { sx: mx, sy: my, wx: wx, wy: wy };
      Nexus.draw();
      return;
    }

    let found = null;
    const curLay = document.getElementById('layerFilter').value; for (const p of Nexus.state.pads) { if (curLay !== 'ALL' && p.layer !== curLay) continue;
      if (Math.abs(wx - p.x) <= Math.max(0.4, p.w / 2) && Math.abs(wy - p.y) <= Math.max(0.4, p.h / 2)) {
        found = p; break;
      }
    }
    if (found !== hoverPad) { hoverPad = found; Nexus.draw(); }
  });

  window.addEventListener('mouseup', () => {
    isPanning = false;
    if (!boxStart) return;
    const distPx = Math.hypot(boxEnd.sx - boxStart.sx, boxEnd.sy - boxStart.sy);
    if (distPx < 5) {
      // Одиночный клик по точке или контуру
      const wx = boxStart.wx, wy = boxStart.wy;
      let hit = false;
const curLay = document.getElementById('layerFilter').value; for (const p of Nexus.state.pads) { if (curLay !== 'ALL' && p.layer !== curLay) continue;
if (Math.abs(wx - p.x) <= Math.max(0.5, p.w / 2) && Math.abs(wy - p.y) <= Math.max(0.5, p.h / 2)) {
p.selected = !p.selected; hit = true; break;
}
}
if (!hit) {
for (const path of Nexus.state.paths) {
for (let i = 1; i < path.points.length; i++) {
const [x1, y1] = path.points[i - 1], [x2, y2] = path.points[i];
const d = Math.hypot(wx - (x1 + x2) / 2, wy - (y1 + y2) / 2);
if (d <= Math.max(1.0, Math.hypot(x2 - x1, y2 - y1) / 2)) {
path.selected = !path.selected; break;
}
}
}
}
} else {
// Выделение / снятие выделения рамкой
const minX = Math.min(boxStart.wx, boxEnd.wx), maxX = Math.max(boxStart.wx, boxEnd.wx);
const minY = Math.min(boxStart.wy, boxEnd.wy), maxY = Math.max(boxStart.wy, boxEnd.wy);
const targetState = !boxDeselect;
const curLayBox = document.getElementById('layerFilter').value; Nexus.state.pads.forEach(p => { if (curLayBox !== 'ALL' && p.layer !== curLayBox) return;
if (p.x >= minX && p.x <= maxX && p.y >= minY && p.y <= maxY) p.selected = targetState;
});
Nexus.state.paths.forEach(path => {
if (path.points.some(pt => pt[0] >= minX && pt[0] <= maxX && pt[1] >= minY && pt[1] <= maxY)) {
path.selected = targetState;
}
});
}
boxStart = null; boxEnd = null;
if (Nexus.renderCompList) Nexus.renderCompList();
Nexus.updateStats();
Nexus.draw();
});
canvas.addEventListener('contextmenu', e => e.preventDefault());
Nexus.renderCompList = function() {
const box = document.getElementById('compListBox');
if (!box) return;
const q = (document.getElementById('compSearch')?.value || '').trim().toUpperCase();
const groups = {};
const curLayBox = document.getElementById('layerFilter').value; Nexus.state.pads.forEach(p => { if (curLayBox !== 'ALL' && p.layer !== curLayBox) return;
const k = p.comp || 'NO_NAME';
if (!groups[k]) groups[k] = { comp: k, fp: p.footprint || '', total: 0, sel: 0 };
groups[k].total++;
if (p.selected) groups[k].sel++;
});
box.innerHTML = '';
Object.values(groups).forEach(g => {
if (q && !g.comp.toUpperCase().includes(q) && !g.fp.toUpperCase().includes(q)) return;
const row = document.createElement('label');
row.style.cssText = 'display:flex;align-items:center;gap:6px;padding:3px 5px;background:#1a1d24;border-radius:3px;cursor:pointer;';
const chk = document.createElement('input');
chk.type = 'checkbox';
chk.checked = g.sel > 0;
chk.onchange = () => {
const curLayBox = document.getElementById('layerFilter').value; Nexus.state.pads.forEach(p => { if (curLayBox !== 'ALL' && p.layer !== curLayBox) return; if (p.comp === g.comp) p.selected = chk.checked; });
Nexus.updateStats();
Nexus.draw();
};
const lbl = document.createElement('span');
lbl.style.cssText = 'flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;';
lbl.textContent = g.comp + ' (' + g.total + ' выв.) — ' + g.fp;
lbl.title = g.comp + ' | ' + g.fp;
row.append(chk, lbl);
box.appendChild(row);
});
};
Nexus.toggleAllComps = function(state) {
Nexus.state.pads.forEach(p => p.selected = state);
Nexus.renderCompList();
Nexus.updateStats();
Nexus.draw();
};
document.getElementById('fileInput').addEventListener('change', e => Nexus.handleFiles(e.target.files));
wrap.addEventListener('dragover', e => e.preventDefault());
wrap.addEventListener('drop', e => { e.preventDefault(); Nexus.handleFiles(e.dataTransfer.files); });
resize();
})();

