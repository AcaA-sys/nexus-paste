Nexus.openEditor = function() {
  let modal = document.getElementById('editorModal');
  if (!modal) {
    modal = document.createElement('div');
    modal.id = 'editorModal';
    modal.className = 'modal';
    modal.innerHTML = `
      <div class="modal-content" style="width: 900px; max-width: 95vw; height: 600px; display:flex; flex-direction:column;">
        <h2>Редактор корпуса</h2>
        <div style="display:flex; gap:10px; flex:1; overflow:hidden;">
          
          <!-- Канвас -->
          <div style="flex:1; position:relative; border:1px solid #333; background:#111; overflow:hidden;">
            <canvas id="editorCanvas" style="width:100%; height:100%; cursor:crosshair;"></canvas>
            <div style="position:absolute; top:10px; left:10px; color:#abb2bf; pointer-events:none; font-size:12px; background:rgba(0,0,0,0.5); padding:5px;">
              Клик - добавить/выбрать пад
            </div>
          </div>
          
          <!-- Панель управления -->
          <div style="width: 300px; display:flex; flex-direction:column; gap:10px; background:#21252b; padding:10px; border-radius:4px;">
            <div class="form-row">
              <span>Имя корпуса:</span>
              <input type="text" id="edFootprintName" placeholder="SOT89" style="width:150px;">
            </div>
            
            <!-- Настройка сетки -->
            <div class="form-row" style="background:#2c313a; padding:5px; border-radius:4px;">
              <span>Шаг сетки:</span>
              <select id="edGridSize" style="width:100px;">
                <option value="0.1">0.1 мм</option>
                <option value="0.25">0.25 мм</option>
                <option value="0.5" selected>0.5 мм</option>
                <option value="1.0">1.0 мм</option>
                <option value="2.54">2.54 мм (DIP)</option>
              </select>
            </div>
            
            <!-- Свойства выбранного пада -->
            <div id="edPadProps" style="border:1px solid #333; padding:10px; border-radius:4px; display:none;">
              <h3 style="margin:0 0 5px 0; font-size:12px; color:#61afef;">Свойства пада</h3>
              <div class="form-row"><span>Номер (Pin):</span> <input type="text" id="edPin" style="width:60px;"></div>
              <div class="form-row"><span>X (мм):</span> <input type="number" id="edX" step="0.1" style="width:60px;"></div>
              <div class="form-row"><span>Y (мм):</span> <input type="number" id="edY" step="0.1" style="width:60px;"></div>
              <div class="form-row"><span>Ширина (W):</span> <input type="number" id="edW" step="0.1" style="width:60px;"></div>
              <div class="form-row"><span>Высота (H):</span> <input type="number" id="edH" step="0.1" style="width:60px;"></div>
              <button onclick="Nexus.deleteSelectedPad()" style="background:#e06c75; color:#fff; width:100%; margin-top:5px;">Удалить пад</button>
            </div>

            <div id="edPadList" style="flex:1; overflow-y:auto; border:1px solid #333; padding:5px; font-size:11px;"></div>
            
            <!-- Кнопки управления -->
            <div style="display:flex; gap:5px; margin-bottom:5px;">
              <button onclick="Nexus.rotateEditorPads()" style="background:#e5c07b; color:#111; flex:1; font-weight:bold;">Повернуть 90°</button>
            </div>
            <div style="display:flex; gap:5px;">
              <button onclick="Nexus.saveEditor()" class="primary" style="flex:1;">Сохранить</button>
              <button onclick="document.getElementById('editorModal').style.display='none'" style="flex:1;">Закрыть</button>
            </div>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
  }
  
  modal.style.display = 'flex';
  
  const canvas = document.getElementById('editorCanvas');
  const ctx = canvas.getContext('2d');
  
  let scale = 40;
  let offsetX = 0, offsetY = 0;
  let tempPads = [];
  let selectedPadIndex = -1;

  Nexus.edDraw = function() {
    const gridSize = parseFloat(document.getElementById('edGridSize').value) || 0.5;
    const gridStep = gridSize * scale;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const centerX = canvas.width / 2 + offsetX;
    const centerY = canvas.height / 2 + offsetY;
    
    // Сетка
    ctx.strokeStyle = '#222';
    ctx.lineWidth = 1;
    for (let x = centerX % gridStep; x < canvas.width; x += gridStep) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height); ctx.stroke();
    }
    for (let y = centerY % gridStep; y < canvas.height; y += gridStep) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(canvas.width, y); ctx.stroke();
    }

    // Оси
    ctx.strokeStyle = '#444';
    ctx.beginPath(); ctx.moveTo(centerX, 0); ctx.lineTo(centerX, canvas.height); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, centerY); ctx.lineTo(canvas.width, centerY); ctx.stroke();

    // Пады
    tempPads.forEach((pad, i) => {
      const px = centerX + pad.x * scale;
      const py = centerY - pad.y * scale;
      
      ctx.fillStyle = (i === selectedPadIndex) ? '#e06c75' : '#48bb78';
      ctx.fillRect(px - (pad.w * scale)/2, py - (pad.h * scale)/2, pad.w * scale, pad.h * scale);
      
      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 1;
      ctx.strokeRect(px - (pad.w * scale)/2, py - (pad.h * scale)/2, pad.w * scale, pad.h * scale);
      
      ctx.fillStyle = '#111';
      ctx.font = 'bold 12px monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(pad.pin, px, py);
    });
  };

  const snapToGrid = (val, gridSize) => {
    return Math.round(val / gridSize) * gridSize;
  };

  canvas.onclick = (e) => {
    const rect = canvas.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;
    const centerX = canvas.width / 2 + offsetX;
    const centerY = canvas.height / 2 + offsetY;
    const gridSize = parseFloat(document.getElementById('edGridSize').value) || 0.5;

    let hitIndex = -1;
    for (let i = tempPads.length - 1; i >= 0; i--) {
      const p = tempPads[i];
      const px = centerX + p.x * scale;
      const py = centerY - p.y * scale;
      const w = p.w * scale;
      const h = p.h * scale;
      
      if (mouseX >= px - w/2 && mouseX <= px + w/2 && mouseY >= py - h/2 && mouseY <= py + h/2) {
        hitIndex = i;
        break;
      }
    }

    if (hitIndex !== -1) {
      selectedPadIndex = hitIndex;
      Nexus.showPadProps(tempPads[hitIndex]);
    } else {
      let mmX = (mouseX - centerX) / scale;
      let mmY = -(mouseY - centerY) / scale;
      
      mmX = snapToGrid(mmX, gridSize);
      mmY = snapToGrid(mmY, gridSize);
      
      const newPin = tempPads.length + 1;
      const newPad = {
        pin: String(newPin),
        x: parseFloat(mmX.toFixed(3)),
        y: parseFloat(mmY.toFixed(3)),
        w: 1.0,
        h: 1.0
      };
      
      tempPads.push(newPad);
      selectedPadIndex = tempPads.length - 1;
      Nexus.showPadProps(newPad);
    }
    
    Nexus.edUpdateList();
    Nexus.edDraw();
  };

  Nexus.showPadProps = function(pad) {
    document.getElementById('edPadProps').style.display = 'block';
    document.getElementById('edPin').value = pad.pin;
    document.getElementById('edX').value = pad.x;
    document.getElementById('edY').value = pad.y;
    document.getElementById('edW').value = pad.w;
    document.getElementById('edH').value = pad.h;
    
    const updatePad = () => {
      pad.pin = document.getElementById('edPin').value;
      pad.x = parseFloat(document.getElementById('edX').value) || 0;
      pad.y = parseFloat(document.getElementById('edY').value) || 0;
      pad.w = parseFloat(document.getElementById('edW').value) || 0.1;
      pad.h = parseFloat(document.getElementById('edH').value) || 0.1;
      Nexus.edUpdateList();
      Nexus.edDraw();
    };
    
    document.getElementById('edPin').oninput = updatePad;
    document.getElementById('edX').oninput = updatePad;
    document.getElementById('edY').oninput = updatePad;
    document.getElementById('edW').oninput = updatePad;
    document.getElementById('edH').oninput = updatePad;
  };

  Nexus.deleteSelectedPad = function() {
    if (selectedPadIndex !== -1) {
      tempPads.splice(selectedPadIndex, 1);
      selectedPadIndex = -1;
      document.getElementById('edPadProps').style.display = 'none';
      Nexus.edUpdateList();
      Nexus.edDraw();
    }
  };

  Nexus.rotateEditorPads = function() {
    if (!tempPads || tempPads.length === 0) return;
    
    tempPads.forEach(pad => {
      const oldX = pad.x;
      const oldY = pad.y;
      // Поворот на 90 градусов по часовой стрелке
      pad.x = oldY;
      pad.y = -oldX;
    });
    
    Nexus.edUpdateList();
    Nexus.edDraw();
  };

  Nexus.edUpdateList = function() {
    const list = document.getElementById('edPadList');
    list.innerHTML = '';
    tempPads.forEach((p, i) => {
      const isSel = (i === selectedPadIndex) ? 'background:#22543d; color:#fff;' : '';
      list.innerHTML += `
        <div style="${isSel} border-bottom:1px solid #333; padding:4px; cursor:pointer;" onclick="Nexus.selectPadFromList(${i})">
          <b>#${p.pin}</b>: X=${p.x}, Y=${p.y} <span style="color:#718096;">[${p.w}x${p.h}]</span>
        </div>
      `;
    });
  };

  Nexus.selectPadFromList = function(i) {
    selectedPadIndex = i;
    Nexus.showPadProps(tempPads[i]);
    Nexus.edUpdateList();
    Nexus.edDraw();
  };

  Nexus.saveEditor = function() {
    const name = document.getElementById('edFootprintName').value.trim().toUpperCase();
    if (!name) return alert('Введите имя корпуса!');
    if (tempPads.length === 0) return alert('Добавьте хотя бы один пад!');
    
    Nexus.FootprintLib[name] = { pads: tempPads };
    
    const customLib = JSON.parse(localStorage.getItem('nexus_custom_lib') || '{}');
    customLib[name] = { pads: tempPads };
    localStorage.setItem('nexus_custom_lib', JSON.stringify(customLib));
    
    alert(`Корпус ${name} сохранен!`);
    document.getElementById('editorModal').style.display = 'none';
    
    if (Nexus.recalcAll) Nexus.recalcAll();
  };

  const customLib = JSON.parse(localStorage.getItem('nexus_custom_lib') || '{}');
  Object.assign(Nexus.FootprintLib, customLib);

  setTimeout(() => {
    canvas.width = canvas.clientWidth;
    canvas.height = canvas.clientHeight;
    Nexus.edUpdateList();
    Nexus.edDraw();
  }, 50);
};