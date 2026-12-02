window.Nexus = window.Nexus || {};

Nexus.state.lib = Object.assign({
  "0402": { pads: [
    { pin: 1, x: -0.5, y: 0, w: 0.6, h: 0.6 },
    { pin: 2, x: 0.5, y: 0, w: 0.6, h: 0.6 }
  ]},
  "0603": { pads: [
    { pin: 1, x: -0.8, y: 0, w: 0.8, h: 0.8 },
    { pin: 2, x: 0.8, y: 0, w: 0.8, h: 0.8 }
  ]},
  "0805": { pads: [
    { pin: 1, x: -1.0, y: 0, w: 1.0, h: 1.2 },
    { pin: 2, x: 1.0, y: 0, w: 1.0, h: 1.2 }
  ]},
  "1206": { pads: [
    { pin: 1, x: -1.5, y: 0, w: 1.1, h: 1.6 },
    { pin: 2, x: 1.5, y: 0, w: 1.1, h: 1.6 }
  ]},
  "SIP4": { pads: [
    { pin: 1, x: -3.81, y: 0, w: 1.4, h: 1.4 },
    { pin: 2, x: -1.27, y: 0, w: 1.4, h: 1.4 },
    { pin: 3, x: 1.27, y: 0, w: 1.4, h: 1.4 },
    { pin: 4, x: 3.81, y: 0, w: 1.4, h: 1.4 }
  ]},
  "SOT235": { pads: [
    { pin: 1, x: -0.95, y: -1.1, w: 0.6, h: 0.9 },
    { pin: 2, x: 0, y: -1.1, w: 0.6, h: 0.9 },
    { pin: 3, x: 0.95, y: -1.1, w: 0.6, h: 0.9 },
    { pin: 4, x: 0.95, y: 1.1, w: 0.6, h: 0.9 },
    { pin: 5, x: -0.95, y: 1.1, w: 0.6, h: 0.9 }
  ]},
  "SOT89": { pads: [
    { pin: 1, x: -1.5, y: -1.8, w: 0.8, h: 1.2 },
    { pin: 2, x: 0, y: -1.8, w: 0.8, h: 1.2 },
    { pin: 3, x: 1.5, y: -1.8, w: 0.8, h: 1.2 },
    { pin: 4, x: 0, y: 1.3, w: 1.8, h: 2.0, strategy: "grid" }
  ]},
  "SOT2234": { pads: [
    { pin: 1, x: -2.3, y: -3.1, w: 1.0, h: 1.5 },
    { pin: 2, x: 0, y: -3.1, w: 1.0, h: 1.5 },
    { pin: 3, x: 2.3, y: -3.1, w: 1.0, h: 1.5 },
    { pin: 4, x: 0, y: 3.1, w: 3.2, h: 1.6, strategy: "grid" }
  ]},
  "SOIC16": { pads: Array.from({ length: 16 }, (_, i) => ({
    pin: i + 1,
    x: i < 8 ? -4.445 + i * 1.27 : 4.445 - (i - 8) * 1.27,
    y: i < 8 ? -3.15 : 3.15,
    w: 0.65, h: 1.55
  }))},
  "SOIC18": { pads: Array.from({ length: 18 }, (_, i) => ({
    pin: i + 1,
    x: i < 9 ? -5.08 + i * 1.27 : 5.08 - (i - 9) * 1.27,
    y: i < 9 ? -4.6 : 4.6,
    w: 0.65, h: 1.65
  }))}
}, Nexus.state.lib);

Nexus.handleFiles = function(fileList) {
  const files = Array.from(fileList).sort((a, b) =>
    a.name.toLowerCase().endsWith('.json') ? -1 : 1
  );
  files.forEach(file => {
    const reader = new FileReader();
    reader.onload = e => {
      const text = e.target.result;
      const ext = file.name.split('.').pop().toLowerCase();
      if (ext === 'nbproj') Nexus.loadProject(file.name, text);
      else if (ext === 'json') Nexus.parseLibJSON(file.name, text);
      else if (ext === 'csv') Nexus.parseCSV(file.name, text);
      else if (['gbr', 'gtp', 'gbp'].includes(ext))
        Nexus.parseGerber(file.name, text);
      else if (ext === 'dxf') Nexus.parseDXF(file.name, text);
      else if (ext === 'svg') Nexus.parseSVG(file.name, text);
      Nexus.recalc();
      if (Nexus.renderCompList) Nexus.renderCompList();
      if (Nexus.fitView) Nexus.fitView();
    };
    reader.readAsText(file);
  });
};

Nexus.parseLibJSON = function(name, text) {
  try {
    const data = JSON.parse(text);
    Object.assign(Nexus.state.lib, data.footprints || data);
    const cnt = Object.keys(Nexus.state.lib).length;
    Nexus.log(`Библиотека ${name}: в базе ${cnt} корпусов`);
  } catch (err) {
    alert('Ошибка JSON: ' + err.message);
  }
};

Nexus.resolveAngleByPin1 = function(libPads, mx, my, px, py, rot) {
  if (!libPads || !libPads.length || isNaN(px) || isNaN(py))
    return rot || 0;
  if (Math.hypot(px - mx, py - my) < 0.05) return rot || 0;
  const p1 = libPads[0];
  let best = rot || 0, minErr = Infinity;
  [0, 90, 180, 270].forEach(off => {
    const ang = ((rot || 0) + off) % 360;
    const rad = ang * Math.PI / 180;
    const gx = mx + (p1.x * Math.cos(rad) - p1.y * Math.sin(rad));
    const gy = my + (p1.x * Math.sin(rad) + p1.y * Math.cos(rad));
    const err = Math.hypot(gx - px, gy - py);
    if (err < minErr) { minErr = err; best = ang; }
  });
  return minErr <= 0.45 ? best : (rot || 0);
};

Nexus.parseCSV = function(name, text) {
  const lines = text.split(/\r?\n/).filter(l => l.trim());
  if (lines.length < 2) return;
  const sep = lines[0].includes(';') ? ';' : ',';
  const split = l => l.split(sep).map(
    s => s.replace(/^"|"$/g, '').trim()
  );
  const hdr = split(lines[0]).map(h => h.toLowerCase());

  const iDes = hdr.findIndex(h => h.includes('designator'));
  const iFp = hdr.findIndex(
    h => h.includes('footprint') || h.includes('pattern')
  );
  const iMx = hdr.findIndex(h => h === 'mid x' || h === 'x');
  const iMy = hdr.findIndex(h => h === 'mid y' || h === 'y');
  const iPx = hdr.findIndex(h => h === 'pad x');
  const iPy = hdr.findIndex(h => h === 'pad y');
  const iLay = hdr.findIndex(
    h => h.includes('layer') || h.includes('side')
  );
  const iRot = hdr.findIndex(h => h.includes('rot'));

  Nexus.state.pads = [];
  Nexus.state.fiducials = [];
  let total = 0, matched = 0;

  for (let i = 1; i < lines.length; i++) {
    const c = split(lines[i]);
    if (c.length <= Math.max(iMx, iMy)) continue;
    const des = c[iDes] || `P${i}`, fp = c[iFp] || '';
    const mx = parseFloat(c[iMx]), my = parseFloat(c[iMy]);
    if (isNaN(mx) || isNaN(my)) continue;

    if (des.toUpperCase().startsWith('FID') ||
        fp.toUpperCase().includes('FIDUCIAL')) {
      Nexus.state.fiducials.push({ id: des, x: mx, y: my });
      continue;
    }

    total++;
    const px = iPx >= 0 ? parseFloat(c[iPx]) : NaN;
    const py = iPy >= 0 ? parseFloat(c[iPy]) : NaN;
    const rot = iRot >= 0 ? (parseFloat(c[iRot]) || 0) : 0;
    const lRaw = (iLay >= 0 ? c[iLay] : 'T').toUpperCase();
    const layer = lRaw.startsWith('B') ? 'B' : 'T';

    const cleanFp = fp.toUpperCase().replace(/[^A-Z0-9]/g, '');
    let part = null;
    for (const k in Nexus.state.lib) {
      const ck = k.toUpperCase().replace(/[^A-Z0-9]/g, '');
      if (cleanFp === ck ||
          (ck.length >= 4 && cleanFp.includes(ck))) {
        part = Nexus.state.lib[k];
        break;
      }
    }

    if (part && part.pads && part.pads.length) {
      matched++;
      const ang = Nexus.resolveAngleByPin1(
        part.pads, mx, my, px, py, rot
      );
      const rad = ang * Math.PI / 180;
      const cos = Math.cos(rad), sin = Math.sin(rad);
      const swap = (Math.abs(ang) % 180) > 45 &&
                   (Math.abs(ang) % 180) < 135;
      part.pads.forEach((p, idx) => {
        Nexus.state.pads.push({
          comp: des, footprint: fp, pin: p.pin || (idx + 1),
          layer: layer,
          x: mx + (p.x * cos - p.y * sin),
          y: my + (p.x * sin + p.y * cos),
          w: swap ? (p.h || 0.6) : (p.w || 0.6),
          h: swap ? (p.w || 0.6) : (p.h || 0.6),
          strategy: p.strategy || null, selected: true
        });
      });
    } else {
      Nexus.state.pads.push({
        comp: des, footprint: fp, pin: '1', layer: layer,
        x: mx, y: my, w: 1.0, h: 1.0, selected: true, isFallback: true, rot: rot, comment: (c[hdr.findIndex(x=>x.includes('comment'))]||'')
      });
    }
  }
  Nexus.log(`CSV ${name}: распознано ${matched} из ${total}.`);
};

Nexus.parseGerber = function(name, text) {
  const scale = text.includes('%MOIN*%') ? 25.4 : 1.0;
  const fs = text.match(/%FSLAX\d(\d)Y\d(\d)\*%/);
  const div = Math.pow(10, fs ? parseInt(fs[1], 10) : 4);
  const layer = name.toLowerCase().includes('gbp') ? 'B' : 'T';
  const ap = {};
  const apRe = /%ADD(\d+)([CR]),([0-9.]+)(?:X([0-9.]+))?\*%/g;
  let m;
  while ((m = apRe.exec(text)) !== null) {
    const w = parseFloat(m[3]) * scale;
    const h = m[4] ? parseFloat(m[4]) * scale : w;
    ap[m[1]] = { w: w, h: h };
  }
  let curD = null, cx = 0, cy = 0, cnt = 0;
  text.split('*').forEach(blk => {
    const b = blk.trim(), dm = b.match(/^D(\d+)$/);
    if (dm && parseInt(dm[1], 10) >= 10) {
      curD = dm[1]; return;
    }
    if (b.includes('D03')) {
      const xm = b.match(/X(-?\d+)/), ym = b.match(/Y(-?\d+)/);
      if (xm) cx = (parseInt(xm[1], 10) / div) * scale;
      if (ym) cy = (parseInt(ym[1], 10) / div) * scale;
      const a = ap[curD] || { w: 0.6, h: 0.6 };
      Nexus.state.pads.push({
        comp: 'GBR', footprint: 'PAD', pin: ++cnt, layer: layer,
        x: cx, y: cy, w: a.w, h: a.h, selected: true
      });
    }
  });
  Nexus.log(`Gerber ${name}: загружено ${cnt} площадок.`);
};

Nexus.parseDXF = function(name, text) {
  const lines = text.split(/\r?\n/).map(s => s.trim());
  let i = 0, pCnt = 0, dCnt = 0;
  while (i < lines.length - 1) {
    const code = lines[i], val = lines[i + 1];
    if (code === '0' && (val === 'POINT' || val === 'CIRCLE')) {
      let x = 0, y = 0, r = 0.4; i += 2;
      while (i < lines.length - 1 && lines[i] !== '0') {
        if (lines[i] === '10') x = parseFloat(lines[i + 1]);
        if (lines[i] === '20') y = parseFloat(lines[i + 1]);
        if (lines[i] === '40') r = parseFloat(lines[i + 1]);
        i += 2;
      }
      Nexus.state.pads.push({
        comp: 'DXF', footprint: val, pin: ++dCnt, layer: 'T',
        x: x, y: y, w: r * 2, h: r * 2, selected: true
      });
      continue;
    }
    if (code === '0' && val === 'LWPOLYLINE') {
      const pts = []; let closed = false, curX = null; i += 2;
      while (i < lines.length - 1 && lines[i] !== '0') {
        if (lines[i] === '70' &&
            (parseInt(lines[i + 1], 10) & 1)) closed = true;
        if (lines[i] === '10') curX = parseFloat(lines[i + 1]);
        if (lines[i] === '20' && curX !== null) {
          pts.push([curX, parseFloat(lines[i + 1])]);
          curX = null;
        }
        i += 2;
      }
      if (closed && pts.length > 2) pts.push([...pts[0]]);
      if (pts.length >= 2) {
        Nexus.state.paths.push({
          name: `DXF_${++pCnt}`, points: pts,
          closed: closed, selected: true
        });
      }
      continue;
    }
    i += 2;
  }
  Nexus.log(`DXF ${name}: точек ${dCnt}, контуров ${pCnt}`);
};

Nexus.parseSVG = function(name, text) {
  const parser = new DOMParser();
  const doc = parser.parseFromString(text, 'image/svg+xml');
  let pCnt = 0;
  doc.querySelectorAll('polyline, polygon').forEach(el => {
    const rawStr = el.getAttribute('points') || '';
    const raw = rawStr.trim().split(/[\s,]+/).map(Number);
    const pts = [];
for (let i = 0; i + 1 < raw.length; i += 2) {
pts.push([raw[i], raw[i + 1]]);
}
const closed = el.tagName.toLowerCase() === 'polygon';
if (closed && pts.length > 2) pts.push([...pts[0]]);
if (pts.length >= 2) {
Nexus.state.paths.push({
name: SVG_${++pCnt}, points: pts,
closed: closed, selected: true
});
}
});
doc.querySelectorAll('rect').forEach(el => {
const x = parseFloat(el.getAttribute('x')) || 0;
const y = parseFloat(el.getAttribute('y')) || 0;
const w = parseFloat(el.getAttribute('width')) || 0;
const h = parseFloat(el.getAttribute('height')) || 0;
if (w > 0 && h > 0) {
Nexus.state.paths.push({
name: SVG_RECT_${++pCnt},
points: [[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]],
closed: true, selected: true
});
}
});
Nexus.log(SVG ${name}: контуров — ${pCnt});
};

Nexus.state.rawGerber = [];

Nexus.buildFromGerber = function() {
  const gbrPads = Nexus.state.rawGerber;
  if (!gbrPads || !gbrPads.length || !Nexus.state.pads.length) return;

  // Собираем центры уже распознанных падов, чтобы не дублировать их
  const known = Nexus.state.pads.filter(p => !p.isFallback);
  const unknowns = Nexus.state.pads.filter(p => p.isFallback);
  if (!unknowns.length) return;

  let rebuilt = 0;
  const newPads = [];

  unknowns.forEach(u => {
    const rad = (u.rot || 0) * Math.PI / 180;
    const cos = Math.cos(-rad), sin = Math.sin(-rad);
    // Ищем площадки Gerber в радиусе 12 мм от центра детали, не занятые другими деталями
    const hits = gbrPads.filter(g => {
      if (g.layer !== u.layer) return false;
      if (Math.hypot(g.x - u.x, g.y - u.y) > 12.0) return false;
      return !known.some(k => Math.hypot(k.x - g.x, k.y - g.y) < 0.35);
    });

    if (hits.length >= 2) {
      rebuilt++;
      const libKey = (u.footprint || u.comment || u.comp).trim();
      const libPads = [];
      hits.forEach((h, idx) => {
        const dx = h.x - u.x, dy = h.y - u.y;
        libPads.push({
          pin: idx + 1,
          x: +(dx * cos - dy * sin).toFixed(3),
          y: +(dx * sin + dy * cos).toFixed(3),
          w: +h.w.toFixed(3),
          h: +h.h.toFixed(3)
        });
        newPads.push({
          comp: u.comp, footprint: libKey, pin: idx + 1,
          layer: u.layer, x: h.x, y: h.y, w: h.w, h: h.h,
          selected: true
        });
      });
      if (libKey) Nexus.state.lib[libKey] = { pads: libPads };
    } else {
      newPads.push(u);
    }
  });

  if (rebuilt > 0) {
    Nexus.state.pads = known.concat(newPads);
    Nexus.log('Автосборка из Gerber: восстановлено корпусов — ' + rebuilt);
  }
};
