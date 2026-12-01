Nexus.exportGCode = function() {
  if (!Nexus.pads) return alert('Нет данных');
  
  let gcode = `; Nexus Paste G-code\n; Needle: ${Nexus.CONFIG.needleDia} mm\n`;
  gcode += `G21 ; мм\nG90 ; абсолютные координаты\nG0 Z15 ; высота безопасности\n\n`;

  let seq = 1;
  let totalPoints = 0;
  
  Nexus.pads.forEach(p => {
    if (!p.selected) return; // Экспортируем только выбранные
    if (!p.subPoints) return;
    
    p.subPoints.forEach(sp => {
      totalPoints++;
      gcode += `; Точка ${seq++}: ${p.comp} pin ${p.pin}\n`;
      gcode += `G0 X${sp.x.toFixed(3)} Y${sp.y.toFixed(3)} Z15\n`;
      gcode += `G1 Z0.5 F500\n`; 
      gcode += `M3 S${sp.pulseMs}\nG4 P${sp.pulseMs / 1000}\nM5\n`;
      gcode += `G0 Z15\n\n`;
    });
  });
  
  if (totalPoints === 0) return alert('Не выбрано ни одного компонента для экспорта!');
  
  gcode += `G0 X10 Y10 Z5 ; парковка\nM2\n`;

  const blob = new Blob([gcode], { type: 'text/plain' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = "dispense.gcode";
  a.click();
  Nexus.log(`Экспортировано ${totalPoints} точек для выбранных компонентов.`);
};

Nexus.exportJob = function() {
  if (!Nexus.pads) return alert('Нет данных');
  
  const points = [];
  let seq = 1;
  Nexus.pads.forEach(p => {
    if (!p.selected) return;
    if (!p.subPoints) return;
    
    p.subPoints.forEach(sp => {
      points.push({
        seq: seq++,
        comp: p.comp,
        pin: p.pin,
        x: sp.x.toFixed(3),
        y: sp.y.toFixed(3),
        pulse_ms: sp.pulseMs
      });
    });
  });

  if (points.length === 0) return alert('Не выбрано ни одного компонента для экспорта!');

  const blob = new Blob([JSON.stringify(points, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = "dispense_job.json";
  a.click();
  Nexus.log(`JSON: ${points.length} точек.`);
};