Nexus.parseCSV = function(name, text) {
  Nexus.log(`Парсинг CSV: ${name}`);
  const lines = text.split(/\r?\n/).filter(l => l.trim().length > 0);
  if (lines.length < 2) return;

  const sep = lines[0].includes(';') ? ';' : ',';
  const splitLine = (line) => {
    const res = []; let cur = '', inQ = false;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (c === '"') { inQ = !inQ; }
      else if (c === sep && !inQ) { res.push(cur.trim()); cur = ''; }
      else { cur += c; }
    }
    res.push(cur.trim()); return res.map(s => s.replace(/^"|"$/g, ''));
  };

  const headers = splitLine(lines[0]).map(h => h.toLowerCase());
  const idxDes = headers.findIndex(h => h.includes('designator') || h === 'ref');
  const idxFp  = headers.findIndex(h => h.includes('footprint'));
  const idxMx  = headers.findIndex(h => h === 'mid x' || h === 'x');
  const idxMy  = headers.findIndex(h => h === 'mid y' || h === 'y');
  const idxRot = headers.findIndex(h => h.includes('rot'));

  let added = 0, libHits = 0;

  for (let i = 1; i < lines.length; i++) {
    const cols = splitLine(lines[i]);
    if (cols.length < 5) continue;

    const des = cols[idxDes];
    const fp = idxFp >= 0 ? cols[idxFp] : '';
    const mx = parseFloat(cols[idxMx].replace(',', '.'));
    const my = parseFloat(cols[idxMy].replace(',', '.'));
    
    if (isNaN(mx) || isNaN(my)) continue;
    if (des.toUpperCase().startsWith('FID')) continue;

    // Ищем в библиотеке (сравнивая начало строки)
    let libPart = null;
    const cleanFp = fp.toUpperCase().replace(/[-_]/g, '');
    
    for (const key in Nexus.FootprintLib) {
      const cleanKey = key.toUpperCase().replace(/[-_]/g, '');
      if (cleanFp.startsWith(cleanKey) || cleanKey.startsWith(cleanFp)) {
        libPart = Nexus.FootprintLib[key];
        break;
      }
    }

    if (libPart && libPart.pads) {
      libHits++;
      const rot = idxRot >= 0 ? parseFloat(cols[idxRot].replace(',', '.')) : 0;
      const rad = (rot || 0) * Math.PI / 180;
      const cos = Math.cos(rad), sin = Math.sin(rad);

      libPart.pads.forEach(pad => {
        // Поворот координат
        const newX = mx + (pad.x * cos - pad.y * sin);
        const newY = my + (pad.x * sin + pad.y * cos);
        
        // Если поворот 90 или 270, меняем местами ширину и высоту пада
        let finalW = pad.w;
        let finalH = pad.h;
        const absRot = Math.abs(rot) % 180;
        if (absRot > 45 && absRot < 135) {
            finalW = pad.h;
            finalH = pad.w;
        }

        Nexus.pads.push({
          comp: des, footprint: fp, pin: pad.pin,
          x: newX, y: newY, w: finalW, h: finalH, selected: true
        });
      });
    } else {
      // Если нет в библиотеке — ставим заглушку
      Nexus.pads.push({ comp: des, footprint: fp, pin: "1", x: mx, y: my, w: 1.0, h: 1.0, selected: true });
    }
    added++;
  }
  
  Nexus.log(`Загружено ${added} компонентов. Из них из библиотеки: ${libHits}.`);
};