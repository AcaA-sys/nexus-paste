window.Nexus = window.Nexus || {};

Nexus.state.lib = Object.assign({
  "0402": { pads: [{ pin: 1, x: -0.5, y: 0, w: 0.6, h: 0.6 }, { pin: 2, x: 0.5, y: 0, w: 0.6, h: 0.6 }] },
  "0603": { pads: [{ pin: 1, x: -0.8, y: 0, w: 0.8, h: 0.8 }, { pin: 2, x: 0.8, y: 0, w: 0.8, h: 0.8 }] },
  "0805": { pads: [{ pin: 1, x: -1, y: 0, w: 1, h: 1.2 }, { pin: 2, x: 1, y: 0, w: 1, h: 1.2 }] },
  "1206": { pads: [{ pin: 1, x: -1.5, y: 0, w: 1.1, h: 1.6 }, { pin: 2, x: 1.5, y: 0, w: 1.1, h: 1.6 }] }
}, Nexus.state.lib);

Nexus.handleFiles = function(fileList) {
  const files = Array.from(fileList || []).sort((a, b) => {
    const aj = /\.(json|nbproj)$/i.test(a.name), bj = /\.(json|nbproj)$/i.test(b.name);
    return aj === bj ? 0 : (aj ? -1 : 1);
  });
  files.forEach(file => {
    const reader = new FileReader();
    reader.onload = event => {
      try {
        const text = event.target.result;
        const ext = file.name.split('.').pop().toLowerCase();
        if (ext === 'nbproj') Nexus.loadProject(file.name, text);
        else if (ext === 'json') Nexus.parseLibJSON(file.name, text);
        else if (ext === 'csv') Nexus.parseCSV(file.name, text);
        else if (['gbr', 'gtp', 'gbp'].includes(ext)) Nexus.parseGerber(file.name, text);
        else if (ext === 'dxf') Nexus.parseDXF(file.name, text);
        else if (ext === 'svg') Nexus.parseSVG(file.name, text);
        else throw new Error('Неподдерживаемый формат: .' + ext);
        if (Nexus.recalc) Nexus.recalc();
        if (Nexus.renderCompList) Nexus.renderCompList();
        if (Nexus.fitView) Nexus.fitView();
      } catch (error) {
        Nexus.log('Ошибка загрузки ' + file.name + ': ' + error.message);
        console.error(error);
      }
    };
    reader.onerror = () => Nexus.log('Не удалось прочитать файл ' + file.name);
    reader.readAsText(file);
  });
};

Nexus.parseLibJSON = function(name, text) {
  const data = JSON.parse(text);
  Object.assign(Nexus.state.lib, data.footprints || data);
  Nexus.log(`Библиотека ${name}: в базе ${Object.keys(Nexus.state.lib).length} корпусов`);
};

Nexus.resolveAngleByPin1 = function(libPads, mx, my, px, py, rot) {
  if (!libPads || !libPads.length || !Number.isFinite(px) || !Number.isFinite(py)) return rot || 0;
  if (Math.hypot(px - mx, py - my) < 0.05) return rot || 0;
  const pad = libPads[0];
  let best = rot || 0, minErr = Infinity;
  [0, 90, 180, 270].forEach(offset => {
    const angle = ((rot || 0) + offset) % 360, rad = angle * Math.PI / 180;
    const gx = mx + pad.x * Math.cos(rad) - pad.y * Math.sin(rad);
    const gy = my + pad.x * Math.sin(rad) + pad.y * Math.cos(rad);
    const err = Math.hypot(gx - px, gy - py);
    if (err < minErr) { minErr = err; best = angle; }
  });
  return minErr <= 0.45 ? best : (rot || 0);
};

Nexus.parseCSV = function(name, text) {
  const lines = text.split(/\r?\n/).filter(line => line.trim());
  if (lines.length < 2) throw new Error('CSV пуст или содержит только заголовок');
  const sep = lines[0].includes(';') ? ';' : ',';
  const split = line => {
    const out = []; let value = '', quoted = false;
    for (let i = 0; i < line.length; i++) {
      if (line[i] === '"' && line[i + 1] === '"' && quoted) { value += '"'; i++; }
      else if (line[i] === '"') quoted = !quoted;
      else if (line[i] === sep && !quoted) { out.push(value.trim()); value = ''; }
      else value += line[i];
    }
    out.push(value.trim()); return out;
  };
  const headers = split(lines[0]).map(value => value.toLowerCase());
  const find = predicate => headers.findIndex(predicate);
  const iDes = find(h => h.includes('designator') || h === 'ref' || h === 'reference');
  const iFp = find(h => h.includes('footprint') || h.includes('pattern'));
  const iMx = find(h => h === 'mid x' || h === 'x' || h.includes('center x'));
  const iMy = find(h => h === 'mid y' || h === 'y' || h.includes('center y'));
  const iPx = find(h => h === 'pad x'), iPy = find(h => h === 'pad y');
  const iLay = find(h => h.includes('layer') || h.includes('side'));
  const iRot = find(h => h.includes('rot'));
  if (iMx < 0 || iMy < 0) throw new Error('В CSV не найдены колонки координат X/Y');

  Nexus.state.pads = [];
  Nexus.state.fiducials = [];
  let total = 0, matched = 0;
  for (let i = 1; i < lines.length; i++) {
    const cols = split(lines[i]);
    const get = index => index >= 0 ? cols[index] : '';
    const des = get(iDes) || `P${i}`, fp = get(iFp);
    const mx = parseFloat(get(iMx)), my = parseFloat(get(iMy));
    if (!Number.isFinite(mx) || !Number.isFinite(my)) continue;
    if (/^FID/i.test(des) || /FIDUCIAL/i.test(fp)) {
      Nexus.state.fiducials.push({ id: des, x: mx, y: my }); continue;
    }
    total++;
    const px = parseFloat(get(iPx)), py = parseFloat(get(iPy));
    const rot = parseFloat(get(iRot)) || 0;
    const layer = /^B/i.test(get(iLay) || 'T') ? 'B' : 'T';
    const cleanFp = fp.toUpperCase().replace(/[^A-Z0-9]/g, '');
    let part = null;
    for (const key in Nexus.state.lib) {
      const cleanKey = key.toUpperCase().replace(/[^A-Z0-9]/g, '');
      if (cleanFp === cleanKey || (cleanKey.length >= 4 && cleanFp.includes(cleanKey))) { part = Nexus.state.lib[key]; break; }
    }
    if (part && part.pads && part.pads.length) {
      matched++;
      const angle = Nexus.resolveAngleByPin1(part.pads, mx, my, px, py, rot), rad = angle * Math.PI / 180;
      const cos = Math.cos(rad), sin = Math.sin(rad);
      const swap = Math.abs(Math.sin(rad)) > 0.7;
      part.pads.forEach((pad, index) => Nexus.state.pads.push({
        comp: des, footprint: fp, pin: pad.pin || index + 1, layer,
        x: mx + pad.x * cos - pad.y * sin, y: my + pad.x * sin + pad.y * cos,
        w: swap ? (pad.h || 0.6) : (pad.w || 0.6), h: swap ? (pad.w || 0.6) : (pad.h || 0.6),
        strategy: pad.strategy || null, selected: true
      }));
    } else {
      Nexus.state.pads.push({ comp: des, footprint: fp, pin: '1', layer, x: mx, y: my, w: 1, h: 1, selected: true, isFallback: true, rot });
    }
  }
  Nexus.log(`CSV ${name}: распознано ${matched} из ${total}.`);
};

Nexus.state.rawGerber = [];
Nexus.parseGerber = function(name, text) {
  const scale = text.includes('%MOIN*%') ? 25.4 : 1;
  const format = text.match(/%FSLAX\d(\d)Y\d(\d)\*%/);
  const divisor = Math.pow(10, format ? parseInt(format[1], 10) : 4);
  const layer = /gbp/i.test(name) ? 'B' : 'T', apertures = {};
  const apertureRegex = /%ADD(\d+)([CR]),([0-9.]+)(?:X([0-9.]+))?\*%/g;
  let match;
  while ((match = apertureRegex.exec(text))) apertures[match[1]] = { w: parseFloat(match[3]) * scale, h: parseFloat(match[4] || match[3]) * scale };
  let currentD = null, x = 0, y = 0, count = 0;
  text.split('*').forEach(block => {
    const value = block.trim(), d = value.match(/^D(\d+)$/);
    if (d && parseInt(d[1], 10) >= 10) { currentD = d[1]; return; }
    if (!value.includes('D03')) return;
    const xm = value.match(/X(-?\d+)/), ym = value.match(/Y(-?\d+)/);
    if (xm) x = parseInt(xm[1], 10) / divisor * scale;
    if (ym) y = parseInt(ym[1], 10) / divisor * scale;
    const aperture = apertures[currentD] || { w: 0.6, h: 0.6 };
    const pad = { comp: 'GBR', footprint: 'PAD', pin: ++count, layer, x, y, w: aperture.w, h: aperture.h, selected: true };
    Nexus.state.pads.push(pad);
    Nexus.state.rawGerber.push(pad);
  });
  Nexus.log(`Gerber ${name}: загружено ${count} площадок.`);
};

Nexus.parseDXF = function(name, text) {
  const lines = text.split(/\r?\n/).map(line => line.trim());
  let i = 0, pathCount = 0, dotCount = 0;
  while (i < lines.length - 1) {
    const code = lines[i], type = lines[i + 1];
    if (code === '0' && (type === 'POINT' || type === 'CIRCLE')) {
      let x = 0, y = 0, r = 0.4; i += 2;
      while (i < lines.length - 1 && lines[i] !== '0') {
        if (lines[i] === '10') x = parseFloat(lines[i + 1]);
        if (lines[i] === '20') y = parseFloat(lines[i + 1]);
        if (lines[i] === '40') r = parseFloat(lines[i + 1]);
        i += 2;
      }
      Nexus.state.pads.push({ comp: 'DXF', footprint: type, pin: ++dotCount, layer: 'T', x, y, w: r * 2, h: r * 2, selected: true });
      continue;
    }
    if (code === '0' && type === 'LWPOLYLINE') {
      const points = []; let closed = false, currentX = null; i += 2;
      while (i < lines.length - 1 && lines[i] !== '0') {
        if (lines[i] === '70' && (parseInt(lines[i + 1], 10) & 1)) closed = true;
        if (lines[i] === '10') currentX = parseFloat(lines[i + 1]);
        if (lines[i] === '20' && currentX !== null) { points.push([currentX, parseFloat(lines[i + 1])]); currentX = null; }
        i += 2;
      }
      if (closed && points.length > 2) points.push([...points[0]]);
      if (points.length >= 2) Nexus.state.paths.push({ name: `DXF_${++pathCount}`, points, closed, selected: true });
      continue;
    }
    i += 2;
  }
  Nexus.log(`DXF ${name}: точек ${dotCount}, контуров ${pathCount}`);
};

Nexus.parseSVG = function(name, text) {
  const doc = new DOMParser().parseFromString(text, 'image/svg+xml');
  const parseError = doc.querySelector('parsererror');
  if (parseError) throw new Error('Некорректный SVG');
  let pathCount = 0;
  doc.querySelectorAll('polyline, polygon').forEach(element => {
    const raw = (element.getAttribute('points') || '').trim().split(/[\s,]+/).map(Number);
    const points = [];
    for (let i = 0; i + 1 < raw.length; i += 2) if (Number.isFinite(raw[i]) && Number.isFinite(raw[i + 1])) points.push([raw[i], raw[i + 1]]);
    const closed = element.tagName.toLowerCase() === 'polygon';
    if (closed && points.length > 2) points.push([...points[0]]);
    if (points.length >= 2) Nexus.state.paths.push({ name: `SVG_${++pathCount}`, points, closed, selected: true });
  });
  doc.querySelectorAll('rect').forEach(element => {
    const x = parseFloat(element.getAttribute('x')) || 0, y = parseFloat(element.getAttribute('y')) || 0;
    const w = parseFloat(element.getAttribute('width')) || 0, h = parseFloat(element.getAttribute('height')) || 0;
    if (w > 0 && h > 0) Nexus.state.paths.push({ name: `SVG_RECT_${++pathCount}`, points: [[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]], closed: true, selected: true });
  });
  Nexus.log(`SVG ${name}: контуров — ${pathCount}`);
};
