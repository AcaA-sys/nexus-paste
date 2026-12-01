Nexus.DEFAULT_RULES = {
  "SON":   "grid",
  "QFN":   "grid",
  "TQFP":  "grid",
  "SOIC":  "snake",
  "SOP":   "snake",
  "TSSOP": "snake",
  "SOT23": "single",
  "0402":  "single",
  "0603":  "single",
  "0805":  "single",
  "1206":  "single"
};

Nexus.rules = JSON.parse(localStorage.getItem('nexus_rules')) || { ...Nexus.DEFAULT_RULES };

Nexus.getRuleFor = function(footprintName) {
  const f = (footprintName || "").toUpperCase();
  const keys = Object.keys(Nexus.rules).sort((a,b) => b.length - a.length);
  for (const key of keys) {
    if (f.includes(key.toUpperCase())) return Nexus.rules[key];
  }
  return "single"; 
};

// --- Новый UI редактора правил ---
Nexus.openRuleEditor = function() {
  document.getElementById('rulesModal').classList.remove('hidden');
  Nexus.renderRulesList();
};

Nexus.renderRulesList = function() {
  const list = document.getElementById('rulesEditorList');
  list.innerHTML = '';
  
  Object.keys(Nexus.rules).forEach(key => {
    const val = Nexus.rules[key];
    const div = document.createElement('div');
    div.style = "display:flex; justify-content:space-between; align-items:center; padding: 5px; border-bottom: 1px solid #333; font-size: 12px;";
    
    const names = { single: "Одна точка", grid: "Сетка", snake: "Змейка" };
    
    div.innerHTML = `
      <span><b>${key}</b></span>
      <div style="display:flex; gap:5px;">
        <span style="color:#718096; width: 80px; text-align:right;">${names[val] || val}</span>
        <button style="padding:0 5px; color:#e06c75; background:none; border:none; cursor:pointer;" onclick="Nexus.deleteRule('${key}')">✕</button>
      </div>
    `;
    list.appendChild(div);
  });
};

Nexus.addRule = function() {
  const key = document.getElementById('newRuleKey').value.trim().toUpperCase();
  const val = document.getElementById('newRuleVal').value;
  if (key) {
    Nexus.rules[key] = val;
    document.getElementById('newRuleKey').value = '';
    Nexus.renderRulesList();
  }
};

Nexus.deleteRule = function(key) {
  delete Nexus.rules[key];
  Nexus.renderRulesList();
};

Nexus.saveRules = function() {
  localStorage.setItem('nexus_rules', JSON.stringify(Nexus.rules));
  document.getElementById('rulesModal').classList.add('hidden');
  Nexus.recalcAll();
  Nexus.log("Правила корпусов сохранены.");
};