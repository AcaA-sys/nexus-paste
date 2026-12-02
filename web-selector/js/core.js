window.Nexus = window.Nexus || {};

Nexus.state = {
  pads: [],
  paths: [],
  fiducials: [],
  lib: {},
  tool: 'select',
  cam: { x: 40, y: 40, scale: 6.0 }
};

Nexus.log = function(msg) {
  const el = document.getElementById('logText');
  if (el) el.textContent = msg;
};

Nexus.setTool = function(t) {
  Nexus.state.tool = (Nexus.state.tool === t) ? 'select' : t;
  const btn = document.getElementById('btnModeFid');
  if (btn) btn.classList.toggle('active', Nexus.state.tool === 'fid');
  Nexus.log(Nexus.state.tool === 'fid' ? 'Кликните на плату для установки репера (FID)' : 'Режим выделения');
};

Nexus.updateStats = function() {
  const layer = document.getElementById('layerFilter').value;
  const activePads = Nexus.state.pads.filter(p => p.selected && (layer === 'ALL' || p.layer === layer));
  const activePaths = Nexus.state.paths.filter(p => p.selected);
  const totVol = activePads.reduce((s, p) => s + p.vol, 0) + activePaths.reduce((s, p) => s + p.vol, 0);
  document.getElementById('statsBox').innerHTML =
    `Корпусов в базе: <b>${Object.keys(Nexus.state.lib).length}</b><br>` +
    `Активных точек: <b>${activePads.length}</b> / ${Nexus.state.pads.length}<br>` +
    `Векторных контуров: <b>${activePaths.length}</b> / ${Nexus.state.paths.length}<br>` +
    `Реперных знаков: <b>${Nexus.state.fiducials.length}</b><br>` +
    `Расчётный объём: <b>${totVol.toFixed(3)} мм³</b>`;
};

Nexus.buildProbeGrid = function(tasks) {
  const step = Math.max(5, parseFloat(document.getElementById('probeStep').value) || 15);
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  tasks.forEach(t => {
    if (t.type === 'dot') {
      minX = Math.min(minX, t.x); maxX = Math.max(maxX, t.x);
      minY = Math.min(minY, t.y); maxY = Math.max(maxY, t.y);
    } else if (t.type === 'path') {
      t.points.forEach(pt => {
        minX = Math.min(minX, pt[0]); maxX = Math.max(maxX, pt[0]);
        minY = Math.min(minY, pt[1]); maxY = Math.max(maxY, pt[1]);
      });
    }
  });
  if (!isFinite(minX)) return [];
  const pts = [];
  for (let x = minX; x <= maxX + 0.1; x += step) {
    for (let y = minY; y <= maxY + 0.1; y += step) {
      pts.push({ x: +x.toFixed(3), y: +y.toFixed(3) });
    }
  }
  return pts;
};

Nexus.exportJobV4 = function() {
  const layer = document.getElementById('layerFilter').value;
  const activePads = Nexus.state.pads.filter(p => p.selected && (layer === 'ALL' || p.layer === layer));
  const activePaths = Nexus.state.paths.filter(p => p.selected);

  if (!activePads.length && !activePaths.length) {
    alert('Нет выбранных точек или контуров для экспорта!');
    return;
  }

  const tasks = [];
  let seq = 1;

  activePads.forEach(p => {
    const subPts = Nexus.generatePadDots(p);
    const subVol = +(p.vol / subPts.length).toFixed(5);
    subPts.forEach(pt => {
      tasks.push({
        type: 'dot',
        seq: seq++,
        ref: `${p.comp}:${p.pin}`,
        nozzle: p.nozzle,
        x: +pt[0].toFixed(3),
        y: +pt[1].toFixed(3),
        volume_mm3: subVol,
        z_gap_factor: 0.6
      });
    });
  });

  const feed = parseFloat(document.getElementById('pathFeed').value) || 1200;
  const beadW = parseFloat(document.getElementById('beadWidth').value) || 0.8;

  activePaths.forEach(path => {
    tasks.push({
      type: 'path',
      seq: seq++,
      ref: path.name || 'VECTOR_PATH',
      nozzle: path.nozzle,
      bead_width_mm: beadW,
      volume_per_mm: +(path.volPerMm || 0.25).toFixed(4),
      feed_mm_min: feed,
      closed: !!path.closed,
      points: path.points.map(pt => [+pt[0].toFixed(3), +pt[1].toFixed(3)])
    });
  });

  const job = {
    format: 'NEXUS_DISPENSE_JOB_V4',
    units: 'mm',
    fiducials: Nexus.state.fiducials.map((f, i) => ({
      id: f.id || `FID${i + 1}`,
      x: +f.x.toFixed(3),
      y: +f.y.toFixed(3)
    })),
    probe_points: Nexus.buildProbeGrid(tasks),
    tasks: tasks
  };

  Nexus.state.cleanMarks.forEach(cm => tasks.push({ type: 'clean', seq: seq++, ref: 'BRUSH_CLEAN' }));
  const blob = new Blob([JSON.stringify(job, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'dispense_job.json';
  a.click();
  Nexus.log(`Экспортировано задание V4: ${tasks.length} операций, ${job.probe_points.length} точек Z-Map`);
};


Nexus.saveProject = function() {
  const usedFps = new Set();
  Nexus.state.pads.forEach(p => { if (p.footprint) usedFps.add(p.footprint); });
  const compactLib = {};
  for (const k in Nexus.state.lib) {
    const ck = k.toUpperCase().replace(/[^A-Z0-9]/g, '');
    usedFps.forEach(fp => {
      const cfp = fp.toUpperCase().replace(/[^A-Z0-9]/g, '');
      if (cfp === ck || (ck.length >= 4 && cfp.includes(ck))) {
        compactLib[k] = Nexus.state.lib[k];
      }
    });
  }
  const proj = {
    format: 'NEXUS_PROJECT_V4',
    settings: {
      pasteThick: document.getElementById('pasteThick').value,
      volTrim: document.getElementById('volTrim').value,
      nozSplit: document.getElementById('nozSplit').value,
      beadWidth: document.getElementById('beadWidth').value,
      pathFeed: document.getElementById('pathFeed').value,
      probeStep: document.getElementById('probeStep').value
    },
    used_lib: compactLib,
    fiducials: Nexus.state.fiducials,
    pads: Nexus.state.pads,
    paths: Nexus.state.paths
  };
  Nexus.state.cleanMarks.forEach(cm => tasks.push({ type: 'clean', seq: seq++, ref: 'BRUSH_CLEAN' }));
  const blob = new Blob([JSON.stringify(proj, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'board_project.nbproj';
  a.click();
  Nexus.log('Проект сохранён в board_project.nbproj (корпусов: ' + Object.keys(compactLib).length + ')');
};

Nexus.loadProject = function(name, text) {
  try {
    const proj = JSON.parse(text);
    if (proj.format !== 'NEXUS_PROJECT_V4') {
      alert('Неизвестный формат файла проекта .nbproj');
      return;
    }
    if (proj.settings) {
      for (const id in proj.settings) {
        const el = document.getElementById(id);
        if (el) el.value = proj.settings[id];
      }
    }
    if (proj.used_lib) Object.assign(Nexus.state.lib, proj.used_lib);
    Nexus.state.fiducials = proj.fiducials || [];
    Nexus.state.pads = proj.pads || [];
    Nexus.state.paths = proj.paths || [];
    Nexus.recalc();
    if (Nexus.renderCompList) Nexus.renderCompList();
    if (Nexus.fitView) Nexus.fitView();
    Nexus.log('Проект ' + name + ' загружен.');
  } catch (err) {
    alert('Ошибка загрузки .nbproj: ' + err.message);
  }
};

Nexus.state.cleanMarks = [];
Nexus.addCleanTask = function() {
  const activeCount = Nexus.state.pads.filter(p => p.selected).length;
  Nexus.state.cleanMarks.push({ after_dot: activeCount });
  Nexus.log('Добавлена принудительная очистка сопла (после точки №' + activeCount + ')');
};
