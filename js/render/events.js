Nexus.cam = { x: 0, y: 0, scale: 5 }; // Начальный масштаб
let isDragging = false;
let lastMouse = { x: 0, y: 0 };

Nexus.initCanvasEvents = function() {
  const canvas = document.getElementById('boardCanvas');
  if (!canvas || canvas.dataset.eventsBound) return; // Защита от двойной привязки
  canvas.dataset.eventsBound = "true";

  // Зум
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    
    const wBefore = Nexus.screenToWorld(mx, my);
    Nexus.cam.scale *= factor;
    Nexus.cam.scale = Math.max(0.1, Math.min(200, Nexus.cam.scale));
    const wAfter = Nexus.screenToWorld(mx, my);
    
    Nexus.cam.x += (wAfter.x - wBefore.x) * Nexus.cam.scale;
    Nexus.cam.y += (wAfter.y - wBefore.y) * Nexus.cam.scale;
    
    Nexus.drawCanvas();
  });

  // Панорама (таскание)
  let isDragging = false;
  let lastMouse = { x: 0, y: 0 };
  
  canvas.addEventListener('mousedown', e => {
    isDragging = true;
    lastMouse = { x: e.clientX, y: e.clientY };
    canvas.style.cursor = 'grabbing';
  });

  window.addEventListener('mousemove', e => {
    if (!isDragging) return;
    const dx = e.clientX - lastMouse.x;
    const dy = e.clientY - lastMouse.y;
    Nexus.cam.x += dx;
    Nexus.cam.y += dy;
    lastMouse = { x: e.clientX, y: e.clientY };
    Nexus.drawCanvas();
  });

  window.addEventListener('mouseup', () => {
    isDragging = false;
    canvas.style.cursor = 'crosshair';
  });
};

// Перевод координат
Nexus.worldToScreen = function(wx, wy) {
  const canvas = document.getElementById('boardCanvas');
  const cx = canvas.width / 2;
  const cy = canvas.height / 2;
  return {
    x: cx + (wx * Nexus.cam.scale) + Nexus.cam.x,
    y: cy - (wy * Nexus.cam.scale) + Nexus.cam.y
  };
};

Nexus.screenToWorld = function(sx, sy) {
  const canvas = document.getElementById('boardCanvas');
  const cx = canvas.width / 2;
  const cy = canvas.height / 2;
  return {
    x: (sx - cx - Nexus.cam.x) / Nexus.cam.scale,
    y: -(sy - cy - Nexus.cam.y) / Nexus.cam.scale
  };
};

Nexus.fitView = function() {
  if (!Nexus.pads || Nexus.pads.length === 0) {
    Nexus.log("Нет падов для вписывания");
    return;
  }
  
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  Nexus.pads.forEach(p => {
    minX = Math.min(minX, p.x);
    maxX = Math.max(maxX, p.x);
    minY = Math.min(minY, p.y);
    maxY = Math.max(maxY, p.y);
  });
  
  const w = maxX - minX || 1;
  const h = maxY - minY || 1;
  
  const canvas = document.getElementById('boardCanvas');
  const scaleX = (canvas.width * 0.8) / w;
  const scaleY = (canvas.height * 0.8) / h;
  
  Nexus.cam.scale = Math.min(scaleX, scaleY);
  Nexus.cam.x = 0;
  Nexus.cam.y = 0;
  
  Nexus.drawCanvas();
  Nexus.log(`Масштаб: ${Nexus.cam.scale.toFixed(2)}, X: ${minX.toFixed(1)}..${maxX.toFixed(1)}`);
};