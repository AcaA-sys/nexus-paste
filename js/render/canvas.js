Nexus.drawCanvas = function() {
  const canvas = document.getElementById('boardCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  
  const wrap = document.getElementById('canvasWrap');
  if (canvas.width !== wrap.clientWidth) {
    canvas.width = wrap.clientWidth;
    canvas.height = wrap.clientHeight;
  }
  
  ctx.fillStyle = '#121417';
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  if (!Nexus.pads || Nexus.pads.length === 0) return;

  // 1. Рисуем пады и точки
  Nexus.pads.forEach(p => {
    const s = Nexus.worldToScreen(p.x, p.y);
    const sw = p.w * Nexus.cam.scale;
    const sh = p.h * Nexus.cam.scale;

    ctx.strokeStyle = p.selected ? '#48bb78' : '#5c6370';
    ctx.lineWidth = 1;
    ctx.strokeRect(s.x - sw/2, s.y - sh/2, sw, sh);

    if (p.subPoints) {
      const dotRadius = Math.max(1.5, (Nexus.CONFIG.needleDia * Nexus.cam.scale) / 2);
      ctx.fillStyle = p.selected ? '#48bb78' : '#5c6370';
      
      p.subPoints.forEach(sp => {
        const ss = Nexus.worldToScreen(sp.x, sp.y);
        ctx.beginPath();
        ctx.arc(ss.x, ss.y, dotRadius, 0, Math.PI*2);
        ctx.fill();
      });
    }
  });

  // 2. Рисуем маркировку
  const showLabels = document.getElementById('showLabels');
  if (showLabels && showLabels.checked) {
    const baseSizeInput = document.getElementById('labelFontSize');
    const baseSize = baseSizeInput ? parseFloat(baseSizeInput.value) || 10 : 10;
    const currentScale = (Nexus.cam && Nexus.cam.scale) ? Nexus.cam.scale : 5;
    
    let fontSize = baseSize * (currentScale / 5);
    fontSize = Math.max(6, Math.min(100, fontSize));

    ctx.fillStyle = '#abb2bf';
    ctx.font = `bold ${fontSize}px sans-serif`;
    ctx.textAlign = 'center';
    
    const compCenters = {};
    Nexus.pads.forEach(p => {
      if (!compCenters[p.comp]) {
        compCenters[p.comp] = { x: 0, y: 0, count: 0, maxY: -Infinity };
      }
      compCenters[p.comp].x += p.x;
      compCenters[p.comp].y += p.y;
      compCenters[p.comp].count++;
      if (p.y > compCenters[p.comp].maxY) {
        compCenters[p.comp].maxY = p.y;
      }
    });

    for (const compName in compCenters) {
      const c = compCenters[compName];
      const centerX = c.x / c.count;
      const centerY = c.y / c.count;
      const s = Nexus.worldToScreen(centerX, centerY);
      
      // Смещаем текст выше падов (на размер шрифта + 10 пикселей)
      const textY = s.y - (fontSize + 10);
      
      // Тень
      ctx.fillStyle = '#000';
      ctx.fillText(compName, s.x + 2, textY - 2);
      
      // Текст
      ctx.fillStyle = '#abb2bf';
      ctx.fillText(compName, s.x, textY);
    }
  }
};