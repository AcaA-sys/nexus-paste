Nexus.FootprintLib = {};

document.addEventListener('DOMContentLoaded', () => {
  const libInput = document.getElementById('libInput');
  if (libInput) {
    libInput.addEventListener('change', e => {
      const file = e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = ev => {
        try {
          let text = ev.target.result;
          if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
          Nexus.FootprintLib = JSON.parse(text);
          const count = Object.keys(Nexus.FootprintLib).length;
          Nexus.log(`Библиотека загружена. Корпусов: ${count}`);
          alert(`Успешно загружено ${count} корпусов!`);
        } catch(err) {
          alert('Ошибка JSON: ' + err.message);
        }
      };
      reader.readAsText(file);
    });
  }
});

// ЖЕСТКАЯ ТАБЛИЦА: "Имя в CSV" -> "Точное имя в KiCad"
const MAP = {
  "CAP_0402": "C_0402_1005Metric",
  "RES_0402": "R_0402_1005Metric",
  "CAP_0805": "C_0805_2012Metric",
  "RES_1206": "R_1206_3216Metric",
  "SOD-123/X0.85": "D_SOD-123",
  "SOT23-3P95_230X110L30X43N": "SOT-23-3",
  "SOT23-5P95_275X110L40X37N_AD3": "SOT-23-5",
  "SOT23-5P95_280X145L35X42N": "SOT-23-5",
  "SOT89": "SOT-89-3",
  "SOT223-4P230_700X180L65X72N": "SOT-223",
  "SOIC-8/150mil": "SOIC-8_3.9x4.9mm_P1.27mm",
  "SOIC16P127_1030X700X230L61X40N": "SOIC-16_3.9x9.9mm_P1.27mm",
  "SOIC18P127_1155X1030X265L83X41N_AD3": "SOIC-18W_7.5x11.6mm_P1.27mm",
  "TO252-3(4)/10x6.6x2.28": "TO-252-3_TabPin2",
  "SIP-4/11.5x6x2.54": "SIP-4",
  "CAPAE-6.6x6.6h7.9": "CP_Elec_6.3x7.7", 
  "HDR-1x6": "PinHeader_1x06_P2.54mm_Vertical",
  "HDR-1x8": "PinHeader_1x08_P2.54mm_Vertical"
};

Nexus.getFootprintFromLib = function(csvFootprint) {
  if (!csvFootprint || !Nexus.FootprintLib) return null;
  
  // 1. Ищем точное совпадение по нашей таблице
  for (const csvKey in MAP) {
    if (csvFootprint.toUpperCase().includes(csvKey.toUpperCase())) {
      const libKey = MAP[csvKey];
      // Ищем это имя в загруженной библиотеке (или его часть)
      for (const realKey in Nexus.FootprintLib) {
        if (realKey.includes(libKey)) {
          return Nexus.FootprintLib[realKey];
        }
      }
    }
  }

  // 2. Если не нашли, ищем хотя бы часть названия (например, "SOIC18")
  const base = csvFootprint.match(/^[A-Z]+[-_]?\d+/);
  if (base) {
    const baseStr = base[0].replace(/[-_]/g, '');
    for (const realKey in Nexus.FootprintLib) {
      if (realKey.replace(/[-_]/g, '').includes(baseStr)) {
        return Nexus.FootprintLib[realKey];
      }
    }
  }

  return null;
};