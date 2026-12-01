Nexus.inferPads = function(des, fp, mx, my, rotDeg, px, py) {
  Nexus.pads = Nexus.pads || [];
  const f = (fp || "").toUpperCase();
  
  const rad = -(rotDeg || 0) * Math.PI / 180;
  const cos = Math.cos(rad), sin = Math.sin(rad);
  
  const rotPt = (dx, dy) => ({
    x: mx + dx * cos - dy * sin,
    y: my + dx * sin + dy * cos
  });

  // --- ИСПРАВЛЕНИЕ C8 ---
  if (!fp || f === "") {
    Nexus.pads.push({ comp: des, footprint: "CUSTOM", pin: 1, x: mx, y: my, w: 4.0, h: 4.0, selected: true });
    return;
  }

  // --- SOIC / SOP / TSSOP (Многоногие) ---
  if (f.includes('SOIC') || f.includes('SOP') || f.includes('TSSOP')) {
    const match = f.match(/(?:SOIC|SOP|TSSOP)[-_]?(\d+)/);
    let n = match ? parseInt(match[1]) : 8;
    if (n % 2 !== 0) n = 8; 
    
    const sideN = n / 2;
    const pitch = f.includes('TSSOP') || f.includes('0.65') ? 0.65 : 1.27;
    const span = sideN > 4 ? 7.5 : 5.4; 
    
    // ИГНОРИРУЕМ Rotation. Строим чип строго по координатам Pad X/Y.
    // Если Pad X (первая ножка) меньше Mid X, значит ножки 1-9 слева. Иначе справа.
    const isPin1Left = (px < mx);

    for (let i = 0; i < sideN; i++) {
      // Смещение по Y (всегда вертикально)
      const yOff = ((sideN - 1) / 2 - i) * pitch;
      
      // Левая и правая стороны
      let p1, p2;
      
      if (isPin1Left) {
        // Пин 1 слева
        p1 = { x: mx - span/2, y: my + yOff };
        p2 = { x: mx + span/2, y: my - yOff };
      } else {
        // Пин 1 справа (зеркально)
        p1 = { x: mx + span/2, y: my - yOff };
        p2 = { x: mx - span/2, y: my + yOff };
      }
      
      Nexus.pads.push({ comp: des, footprint: fp, pin: i+1, x: p1.x, y: p1.y, w: 1.5, h: pitch*0.6, selected: true });
      Nexus.pads.push({ comp: des, footprint: fp, pin: n-i, x: p2.x, y: p2.y, w: 1.5, h: pitch*0.6, selected: true });
    }
    return;
  }

  // --- SOT-23 ---
  if (f.includes('SOT23') || f.includes('SOT-23')) {
    const pitch = 0.95;
    let pts = [];
    if (f.includes('5') || f.includes('P95')) {
      pts = [
        { x: -pitch, y: -1.0, pin: 1 }, { x: 0, y: -1.0, pin: 2 }, { x: pitch, y: -1.0, pin: 3 },
        { x: pitch, y: 1.0, pin: 4 }, { x: 0, y: 1.0, pin: 5 }
      ];
    } else {
      pts = [
        { x: -pitch, y: -1.0, pin: 1 }, { x: pitch, y: -1.0, pin: 2 },
        { x: 0, y: 1.0, pin: 3 }
      ];
    }
    pts.forEach(p => {
      const pos = rotPt(p.x, p.y);
      Nexus.pads.push({ comp: des, footprint: fp, pin: p.pin, x: pos.x, y: pos.y, w: 0.6, h: 0.8, selected: true });
    });
    return;
  }

  // --- ДИОДЫ ---
  if (f.includes('SOD') || f.includes('DO-214') || f.includes('SMA') || f.includes('SMB')) {
    const pts = [ { x: -1.5, y: 0, pin: 1 }, { x: 1.5, y: 0, pin: 2 } ];
    pts.forEach(p => {
      const pos = rotPt(p.x, p.y);
      Nexus.pads.push({ comp: des, footprint: fp, pin: p.pin, x: pos.x, y: pos.y, w: 1.0, h: 1.2, selected: true });
    });
    return;
  }

  // --- TO252 ---
  if (f.includes('TO252')) {
    const pts = [
      { x: -2.3, y: -3.0, pin: 1, w: 0.9, h: 2.0 },
      { x: 2.3, y: -3.0, pin: 2, w: 0.9, h: 2.0 },
      { x: 0, y: 1.5, pin: 3, w: 5.0, h: 5.0 }
    ];
    pts.forEach(p => {
      const pos = rotPt(p.x, p.y);
      Nexus.pads.push({ comp: des, footprint: fp, pin: p.pin, x: pos.x, y: pos.y, w: p.w, h: p.h, selected: true });
    });
    return;
  }

  // --- FALLBACK ---
  let dx = (px - mx) || 0;
  let dy = (py - my) || 0;
  let dist = Math.hypot(dx, dy);

  if (dist > 0.1) {
    const p1 = rotPt(dx, dy);
    const p2 = rotPt(-dx, -dy);
    Nexus.pads.push({ comp: des, footprint: fp, pin: 1, x: p1.x, y: p1.y, w: 1.0, h: 1.0, selected: true });
    Nexus.pads.push({ comp: des, footprint: fp, pin: 2, x: p2.x, y: p2.y, w: 1.0, h: 1.0, selected: true });
  } else {
    Nexus.pads.push({ comp: des, footprint: fp || "UNKNOWN", pin: 1, x: mx, y: my, w: 1.0, h: 1.0, selected: true });
  }
};