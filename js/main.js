window.addEventListener('DOMContentLoaded', () => {
  
  document.getElementById('fileInput').addEventListener('change', e => {
    const file = e.target.files[0];
    if (!file) return;
    
    Nexus.log(`Загрузка: ${file.name}`);
    const reader = new FileReader();
    
    reader.onload = ev => {
      try {
		  
        Nexus.pads = [];
        Nexus.components = [];
        Nexus.parseCSV(file.name, ev.target.result);
        
        if (Nexus.initCanvasEvents) Nexus.initCanvasEvents();
        Nexus.recalcAll();
        Nexus.updateCompList();
        
        // Небольшая задержка, чтобы канвас успел получить размеры окна
        setTimeout(() => {
          if (Nexus.fitView) Nexus.fitView();
        }, 100);
        
      } catch (err) {
        console.error(err);
        Nexus.log(`ОШИБКА: ${err.message}`);
      }
    };
    reader.readAsText(file);
  });

  Nexus.updateCompList = function() {
    const list = document.getElementById('compList');
    if (!list) return;
    list.innerHTML = '';
    
    if (!Nexus.pads || Nexus.pads.length === 0) return;

    const grouped = {};
    Nexus.pads.forEach(p => {
      if (!grouped[p.comp]) grouped[p.comp] = { comp: p.comp, count: 0, selected: false, points: 0 };
      grouped[p.comp].count++;
      if (p.selected) grouped[p.comp].selected = true;
      if (p.subPoints) grouped[p.comp].points += p.subPoints.length;
    });

    Object.values(grouped).forEach(g => {
      const div = document.createElement('div');
      div.className = 'comp-item' + (g.selected ? ' selected' : '');
      div.innerHTML = `
        <label style="display:flex; align-items:center; gap:5px; cursor:pointer; width:100%;">
          <input type="checkbox" ${g.selected ? 'checked' : ''} onchange="Nexus.toggleComp('${g.comp}', this.checked)">
          <span><b>${g.comp}</b></span>
          <span style="margin-left:auto; font-size:10px; color:#718096;">${g.points} т.</span>
        </label>
      `;
      list.appendChild(div);
    });
  };

  Nexus.toggleComp = function(compName, isChecked) {
    Nexus.pads.forEach(p => {
      if (p.comp === compName) p.selected = isChecked;
    });
    Nexus.recalcAll();
    Nexus.updateCompList();
  };

  Nexus.selectAll = function(state) {
    Nexus.pads.forEach(p => p.selected = state);
    Nexus.recalcAll();
    Nexus.updateCompList();
  };

  Nexus.filterComponents = function() {
    const q = document.getElementById('searchComp').value.toLowerCase();
    const items = document.querySelectorAll('.comp-item');
    items.forEach(item => {
      item.style.display = item.innerText.toLowerCase().includes(q) ? 'flex' : 'none';
    });
  };
});