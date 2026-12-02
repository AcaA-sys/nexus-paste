import os

os.makedirs("js", exist_ok=True)

index_html = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <title>Nexus-Paste Selector V4</title>
  <link rel="stylesheet" href="css/style.css">
</head>
<body>
  <header>
    <h1>NEXUS-PASTE V4</h1>
    <input type="file" id="fileInput" multiple
      accept=".csv,.gbr,.gtp,.gbp,.dxf,.svg,.json"
      style="display:none">
    <button class="primary"
      onclick="document.getElementById('fileInput').click()">
      + Загрузить файлы</button>
    <button id="btnModeFid" onclick="Nexus.setTool('fid')">
      + Репер (FID)</button>
    <button onclick="Nexus.optimizeRoute()">
      Оптимизировать маршрут</button>
    <button class="success" onclick="Nexus.exportJobV4()">
      Экспорт dispense_job.json</button>
  </header>
  <div class="workspace">
    <aside class="sidebar">
      <div class="panel">
        <h3>Параметры нанесения</h3>
        <div class="row"><span>Толщина пасты (мм):</span>
          <input type="number" id="pasteThick" value="0.12"
            step="0.01" onchange="Nexus.recalc()"></div>
        <div class="row"><span>Коррекция объёма (%):</span>
          <input type="number" id="volTrim" value="100"
            step="5" onchange="Nexus.recalc()"></div>
        <div class="row"><span>Порог Сопла 2 (мм):</span>
          <input type="number" id="nozSplit" value="0.75"
            step="0.05" onchange="Nexus.recalc()"></div>
        <div class="row"><span>Ширина валика DXF:</span>
          <input type="number" id="beadWidth" value="0.80"
            step="0.1" onchange="Nexus.recalc()"></div>
        <div class="row"><span>Скорость валика:</span>
          <input type="number" id="pathFeed" value="1200"
            step="100"></div>
        <div class="row"><span>Шаг Z-Probe (мм):</span>
          <input type="number" id="probeStep" value="15"
            step="1"></div>
      </div>
      <div class="panel">
        <h3>Слои и отображение</h3>
        <div class="row"><span>Слой платы:</span>
          <select id="layerFilter" onchange="Nexus.draw()">
            <option value="ALL">Все слои</option>
            <option value="T">Top (Верх)</option>
            <option value="B">Bottom (Низ)</option>
          </select></div>
        <div class="row"><span>Подписи деталей:</span>
          <input type="checkbox" id="showLabels" checked
            onchange="Nexus.draw()"></div>
        <div class="row"><span>Показать траекторию:</span>
          <input type="checkbox" id="showRoute" checked
            onchange="Nexus.draw()"></div>
      </div>
      <div class="panel">
        <h3>Статистика проекта</h3>
        <div id="statsBox"
          style="font-size:12px;line-height:1.5;color:#cbd5e0;">
          Файлы не загружены</div>
      </div>
      <div class="panel"
        style="flex:1;display:flex;flex-direction:column;min-height:160px;">
        <h3>Список деталей</h3>
        <div style="display:flex;gap:4px;margin-bottom:6px;">
          <input type="text" id="compSearch"
            placeholder="Поиск (U3, R1...)"
            oninput="Nexus.renderCompList()"
            style="width:100%;text-align:left;">
          <button onclick="Nexus.toggleAllComps(true)">+</button>
          <button onclick="Nexus.toggleAllComps(false)">-</button>
        </div>
        <div id="compListBox"
          style="overflow-y:auto;flex:1;font-size:11px;
          display:flex;flex-direction:column;gap:3px;"></div>
      </div>
    </aside>
    <main class="canvas-wrap" id="canvasWrap">
      <canvas id="boardCanvas"></canvas>
    </main>
  </div>
  <footer class="statusbar">
    <span id="logText">Готов к работе. Загрузите файлы.</span>
    <span id="coordText">X: 0.00 | Y: 0.00</span>
  </footer>
  <script src="js/core.js"></script>
  <script src="js/planner.js"></script>
  <script src="js/parsers.js"></script>
  <script src="js/render.js"></script>
</body>
</html>"""

planner_js = """window.Nexus = window.Nexus || {};

Nexus.recalc = function() {
  const thick = parseFloat(
    document.getElementById('pasteThick').value) || 0.12;
  const trim = (parseFloat(
    document.getElementById('volTrim').value) || 100) / 100.0;
  const splitW = parseFloat(
    document.getElementById('nozSplit').value) || 0.75;
  const beadW = parseFloat(
    document.getElementById('beadWidth').value) || 0.80;

  Nexus.state.pads.forEach(p => {
    const area = (p.w || 0.5) * (p.h || 0.5);
    p.vol = area * thick * trim;
    const minSide = Math.min(p.w || 0.5, p.h || 0.5);
    p.nozzle = minSide >= splitW ? 2 : 1;
    if (!p.strategy) {
      p.strategy = (p.w >= 1.5 && p.h >= 1.5) ? 'grid' : 'single';
    }
  });

  Nexus.state.paths.forEach(path => {
    let len = 0;
    for (let i = 1; i < path.points.length; i++) {
      const dx = path.points[i][0] - path.points[i - 1][0];
      const dy = path.points[i][1] - path.points[i - 1][1];
      len += Math.hypot(dx, dy);
    }
    path.length = len;
    path.volPerMm = (Math.PI * Math.pow(beadW / 2, 2)) * 0.65 * trim;
    path.vol = len * path.volPerMm;
    path.nozzle = beadW >= splitW ? 2 : 1;
  });

  Nexus.updateStats();
  if (Nexus.draw) Nexus.draw();
};

Nexus.generatePadDots = function(p) {
  if (p.strategy === 'grid' && p.w >= 1.4 && p.h >= 1.4) {
    const dx = p.w * 0.24, dy = p.h * 0.24;
    return [
      [p.x - dx, p.y - dy], [p.x + dx, p.y - dy],
      [p.x + dx, p.y + dy], [p.x - dx, p.y + dy]
    ];
  }
  return [[p.x, p.y]];
};

Nexus.optimizeRoute = function() {
  const pads = Nexus.state.pads;
  if (pads.length < 2) return;
  const unvisited = [...pads];
  const sorted = [unvisited.shift()];
  let cur = sorted[0];

  while (unvisited.length > 0) {
    let bestIdx = 0, bestScore = Infinity;
    for (let i = 0; i < unvisited.length; i++) {
      const c = unvisited[i];
      const dist = Math.hypot(c.x - cur.x, c.y - cur.y);
      const pen = (c.nozzle !== cur.nozzle) ? 500 : 0;
      if (dist + pen < bestScore) {
        bestScore = dist + pen;
        bestIdx = i;
      }
    }
    cur = unvisited.splice(bestIdx, 1)[0];
    sorted.push(cur);
  }
  Nexus.state.pads = sorted;
  Nexus.log('Маршрут оптимизирован.');
  if (Nexus.draw) Nexus.draw();
};"""

parsers_js = """window.Nexus = window.Nexus || {};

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
      if (ext === 'json') Nexus.parseLibJSON(file.name, text);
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
const des = c[iDes] || P${i}, fp = c[iFp] || '';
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
x: mx, y: my, w: 1.0, h: 1.0, selected: true
});
}
}
Nexus.log(CSV ${name}: распознано ${matched} из ${total}.);
};
Nexus.parseGerber = function(name, text) {
const scale = text.includes('%MOIN*%') ? 25.4 : 1.0;
const fs = text.match(/%FSLAX\d(\d)Y\d(\d)\%/);
const div = Math.pow(10, fs ? parseInt(fs[1], 10) : 4);
const layer = name.toLowerCase().includes('gbp') ? 'B' : 'T';
const ap = {};
const apRe = /%ADD(\d+)([CR]),([0-9.]+)(?:X([0-9.]+))?\%/g;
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
Nexus.log(Gerber ${name}: загружено ${cnt} площадок.);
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
name: DXF_${++pCnt}, points: pts,
closed: closed, selected: true
});
}
continue;
}
i += 2;
}
Nexus.log(DXF ${name}: точек ${dCnt}, контуров ${pCnt});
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
};"""
with open("index.html", "w", encoding="utf-8") as f:
    f.write(index_html)
with open("js/planner.js", "w", encoding="utf-8") as f:
    f.write(planner_js)
with open("js/parsers.js", "w", encoding="utf-8") as f:
    f.write(parsers_js)

print("OK: index.html, planner.js и parsers.js успешно пересобраны!")

