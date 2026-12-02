window.Nexus = window.Nexus || {};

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
};