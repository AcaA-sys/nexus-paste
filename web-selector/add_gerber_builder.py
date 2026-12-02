with open("js/parsers.js", "r", encoding="utf-8") as f:
    p_js = f.read()

builder_code = r"""
Nexus.state.rawGerber = [];

Nexus.buildFromGerber = function() {
  const gbrPads = Nexus.state.rawGerber;
  if (!gbrPads || !gbrPads.length || !Nexus.state.pads.length) return;

  // Собираем центры уже распознанных падов, чтобы не дублировать их
  const known = Nexus.state.pads.filter(p => !p.isFallback);
  const unknowns = Nexus.state.pads.filter(p => p.isFallback);
  if (!unknowns.length) return;

  let rebuilt = 0;
  const newPads = [];

  unknowns.forEach(u => {
    const rad = (u.rot || 0) * Math.PI / 180;
    const cos = Math.cos(-rad), sin = Math.sin(-rad);
    // Ищем площадки Gerber в радиусе 12 мм от центра детали, не занятые другими деталями
    const hits = gbrPads.filter(g => {
      if (g.layer !== u.layer) return false;
      if (Math.hypot(g.x - u.x, g.y - u.y) > 12.0) return false;
      return !known.some(k => Math.hypot(k.x - g.x, k.y - g.y) < 0.35);
    });

    if (hits.length >= 2) {
      rebuilt++;
      const libKey = (u.footprint || u.comment || u.comp).trim();
      const libPads = [];
      hits.forEach((h, idx) => {
        const dx = h.x - u.x, dy = h.y - u.y;
        libPads.push({
          pin: idx + 1,
          x: +(dx * cos - dy * sin).toFixed(3),
          y: +(dx * sin + dy * cos).toFixed(3),
          w: +h.w.toFixed(3),
          h: +h.h.toFixed(3)
        });
        newPads.push({
          comp: u.comp, footprint: libKey, pin: idx + 1,
          layer: u.layer, x: h.x, y: h.y, w: h.w, h: h.h,
          selected: true
        });
      });
      if (libKey) Nexus.state.lib[libKey] = { pads: libPads };
    } else {
      newPads.push(u);
    }
  });

  if (rebuilt > 0) {
    Nexus.state.pads = known.concat(newPads);
    Nexus.log('Автосборка из Gerber: восстановлено корпусов — ' + rebuilt);
  }
};
"""

if "Nexus.buildFromGerber" not in p_js:
    # 1. Помечаем нераспознанные детали из CSV флагом isFallback: true и сохраняем rot/comment
    p_js = p_js.replace(
        "w: 1.0, h: 1.0, selected: true",
        "w: 1.0, h: 1.0, selected: true, isFallback: true, rot: rot, comment: (c[hdr.findIndex(x=>x.includes('comment'))]||'')"
    ).replace(
        "w:1,h:1,selected:true",
        "w:1,h:1,selected:true,isFallback:true,rot:rot,comment:''"
    )
    # 2. Сохраняем площадки Gerber в rawGerber, если уже загружен CSV
    old_gbr_end = "Nexus.log('Gerber ' + n + ': ' + cnt);"
    new_gbr_end = (
        "Nexus.state.rawGerber = Nexus.state.pads.filter(p => p.comp === 'GBR');\n"
        "  if (Nexus.state.pads.some(p => p.comp !== 'GBR')) {\n"
        "    Nexus.state.pads = Nexus.state.pads.filter(p => p.comp !== 'GBR');\n"
        "    Nexus.buildFromGerber();\n"
        "  }\n"
        "  " + old_gbr_end
    )
    p_js = p_js.replace(old_gbr_end, new_gbr_end)
    # 3. Вызываем buildFromGerber также после парсинга CSV (если Gerber загрузили первым)
    p_js = p_js.replace(
        "Nexus.log('CSV ' + n + ': ' + mch + '/' + tot);",
        "Nexus.buildFromGerber();\n  Nexus.log('CSV ' + n + ': ' + mch + '/' + tot);"
    )
    p_js += "\n" + builder_code
    with open("js/parsers.js", "w", encoding="utf-8") as f:
        f.write(p_js)

print("OK: Автосборка корпусов из Gerber добавлена!")
