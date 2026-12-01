window.Nexus = window.Nexus || {};

Nexus.CONFIG = {
  distUnit: 'mm', // 'mm' или 'mil'
  timeUnit: 'ms',
  needleDia: 0.25,
  spreadFactor: 0.9,
  pasteThickness: 0.12,
  fillStrategy: 'grid',
  bigPadArea: 2.0,
  rate: 450 // мс/мм3
};

Nexus.log = function(msg) {
  const box = document.getElementById('logBox');
  if (box) box.innerHTML += `<div>> ${msg}</div>`;
  console.log(msg);
};