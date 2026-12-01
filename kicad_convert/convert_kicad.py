import json
import re
import glob
import os

# Укажите путь к папке с библиотекой KiCad (там, где лежат папки *.pretty)
LIBRARY_PATH = "./footprints"

def parse_kicad_mod(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        return None, None

    # Ищем имя корпуса (в KiCad 10: (footprint "Имя" ...))
    name_match = re.search(r'\(footprint\s+"([^"]+)"', content)
    if not name_match:
        return None, None
    
    # Убираем префикс библиотеки (например, "Package_SO:SOIC-8..."), оставляем только имя
    part_name = name_match.group(1).split(':')[-1]
    
    pads = []
    # Регулярка для поиска падов. Ищем блоки (pad "1" smd ... (at x y ...) (size w h) ...)
    # Мы используем non-greedy поиск, чтобы захватить только координаты и размеры
    pad_blocks = re.findall(r'\(pad\s+"([^"]+)"\s+\w+\s+\w+\s+\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)\s+\(size\s+([-\d.]+)\s+([-\d.]+)\)', content)
    
    for pad in pad_blocks:
        pin = pad[0]
        x = float(pad[1])
        y = float(pad[2])
        w = float(pad[3])
        h = float(pad[4])
        
        # KiCad Y растет вверх, у нас на экране Y растет вниз, поэтому инвертируем Y
        pads.append({
            "pin": pin,
            "x": round(x, 3),
            "y": round(-y, 3), 
            "w": round(w, 3),
            "h": round(h, 3)
        })
    
    # Если у пада нет пина (например, механические отверстия), ставим ему номер 0
    if not pads:
        return None, None
        
    return part_name, {"pads": pads}

library = {}
count = 0

print(f"Сканирую папку: {LIBRARY_PATH}...")

# Ищем все файлы .kicad_mod во всех подпапках
for filepath in glob.glob(os.path.join(LIBRARY_PATH, "**", "*.kicad_mod"), recursive=True):
    name, data = parse_kicad_mod(filepath)
    if name and data:
        library[name] = data
        count += 1
        if count % 200 == 0:
            print(f"Обработано {count} корпусов...")

with open("kicad_library.json", "w", encoding='utf-8') as f:
    json.dump(library, f, indent=2)

print(f"Готово! Файл kicad_library.json создан. Добавлено {len(library)} корпусов.")