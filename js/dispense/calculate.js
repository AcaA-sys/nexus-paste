Nexus.recalcAll = function() {
  if (!Nexus.pads) return;
  
  const cfg = Nexus.CONFIG;
  cfg.needleDia = parseFloat(document.getElementById('noz1Dia').value) || 0.25;
  cfg.timePerMm2 = parseFloat(document.getElementById('timePerMm2').value) || 150;
  cfg.pasteThickness = parseFloat(document.getElementById('pasteThick').value) || 0.12;

  // 1. Группируем пады по компонентам, чтобы понять, с каким корпусом имеем дело
  const compGroups = {};
  Nexus.pads.forEach(p => {
    if (!compGroups[p.comp]) compGroups[p.comp] = [];
    compGroups[p.comp].push(p);
  });

  // 2. Обрабатываем каждый компонент
  for (const comp in compGroups) {
    const padsOfComp = compGroups[comp];
    const footprint = (padsOfComp[0].footprint || "").toUpperCase();
    
    // Определяем правило по названию корпуса
    let strategy = "single"; // По умолчанию - одна точка на пад
    let gridRows = 2, gridCols = 2;

    if (footprint.includes("TO252") || footprint.includes("DPAK")) {
      strategy = "to252_special";
    } else if (footprint.includes("SON") || footprint.includes("QFN")) {
      strategy = "son_special";
    } else if (footprint.includes("SOIC") || footprint.includes("SOP")) {
      strategy = "soic_special"; 
    } else if (footprint.includes("SOT")) {
      strategy = "single"; // У SOT маленькие ножки, сетка не нужна
    }

    // 3. Применяем правило к каждому паду
    padsOfComp.forEach(p => {
      const padArea = p.w * p.h;
      const padVol = padArea * cfg.pasteThickness;
      p.vol = padVol;
      p.subPoints = [];

      // Если это маленькая ножка или мы не знаем корпус — ставим 1 точку
      if (padArea < 1.5) {
        const pulseMs = Math.round(padArea * cfg.timePerMm2);
        p.subPoints.push({ x: p.x, y: p.y, vol: padVol, pulseMs: Math.max(1, pulseMs) });
        return;
      }

      // Если это большой пад (Таб) в TO252 или центральный пад в SON
      if (strategy === "to252_special" && p.w > 3 && p.h > 3) {
        // Для таба TO252 делаем сетку 2x2 (4 точки)
        createGrid(p, 2, 2, cfg, padVol);
      } else if (strategy === "son_special" && p.w > 2 && p.h > 2) {
        // Для центра SON делаем сетку 2x2
        createGrid(p, 2, 2, cfg, padVol);
      } else {
        // Для всех остальных (ножки) — одна точка
        const pulseMs = Math.round(padArea * cfg.timePerMm2);
        p.subPoints.push({ x: p.x, y: p.y, vol: padVol, pulseMs: Math.max(1, pulseMs) });
      }
    });
  }
  
  // Вспомогательная функция для создания сетки
  function createGrid(pad, rows, cols, cfg, totalVol) {
    const stepX = pad.w / cols;
    const stepY = pad.h / rows;
    const startX = pad.x - pad.w / 2 + stepX / 2;
    const startY = pad.y - pad.h / 2 + stepY / 2;
    const areaPerDot = (pad.w * pad.h) / (rows * cols);
    const pulsePerDot = Math.round(areaPerDot * cfg.timePerMm2);

    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        pad.subPoints.push({ 
          x: startX + c * stepX, 
          y: startY + r * stepY, 
          vol: areaPerDot * cfg.pasteThickness, 
          pulseMs: Math.max(1, pulsePerDot) 
        });
      }
    }
  }
  
  if (Nexus.drawCanvas) Nexus.drawCanvas();
  if (Nexus.updateCompList) Nexus.updateCompList();
};