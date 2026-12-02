# 1. Добавляем кнопки в index.html и .nbproj в accept
with open("index.html", "r", encoding="utf-8") as f:
    html = f.read()

html = html.replace('.dxf,.svg,.json"', '.dxf,.svg,.json,.nbproj"')
btns = (
    '<button onclick="Nexus.saveProject()">Сохранить .nbproj</button>\n'
    '    <button class="success" onclick="Nexus.exportJobV4()">'
)
if "Nexus.saveProject()" not in html:
    html = html.replace('<button class="success" onclick="Nexus.exportJobV4()">', btns)

with open("index.html", "w", encoding="utf-8") as f:
    f.write(html)

# 2. Добавляем функции saveProject и loadProject в js/core.js
core_add = r"""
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
"""

with open("js/core.js", "r", encoding="utf-8") as f:
    core_js = f.read()
if "Nexus.saveProject" not in core_js:
    with open("js/core.js", "w", encoding="utf-8") as f:
        f.write(core_js + "\n" + core_add)

# 3. Подключаем обработку .nbproj в js/parsers.js
with open("js/parsers.js", "r", encoding="utf-8") as f:
    p_js = f.read()

if "ext === 'nbproj'" not in p_js:
    p_js = p_js.replace(
        "if (ext === 'json')",
        "if (ext === 'nbproj') Nexus.loadProject(file.name, text);\n      else if (ext === 'json')"
    )
    with open("js/parsers.js", "w", encoding="utf-8") as f:
        f.write(p_js)

print("OK: Сохранение и загрузка .nbproj добавлены!")
