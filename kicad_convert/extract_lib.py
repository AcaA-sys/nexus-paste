import json
import re
import glob
import os
import csv

# --- НАСТРОЙКИ ---
LIBRARY_PATH = "./footprints"
CSV_FILE = "21Z.csv"  # Имя вашего файла платы

# 1. Вытаскиваем список корпусов из CSV
print(f"Читаем {CSV_FILE}...")
needed_footprints = set()
try:
    with open(CSV_FILE, 'r', encoding='utf-8') as f:
        reader = csv.reader(f, delimiter=',')
        headers = next(reader)
        # Ищем индекс колонки Footprint
        idx = -1
        for i, h in enumerate(headers):
            if 'footprint' in h.lower():
                idx = i
                break
        
        if idx != -1:
            for row in reader:
                if len(row) > idx and row[idx].strip():
                    needed_footprints.add(row[idx].strip().upper())
except Exception as e:
    print(f"Ошибка чтения CSV: {e}")

print(f"В CSV найдено {len(needed_footprints)} уникальных корпусов.")

# 2. Сканируем библиотеку KiCad и ищем совпадения
def parse_kicad_mod(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except: return None, None

    name_match = re.search(r'\((?:module|footprint)\s+"?([^"\s\)]+)"?', content)
    if not name_match: return None, None
    part_name = name_match.group(1).split(':')[-1]
    
    pads = []
    pad_blocks = re.findall(r'\(pad\s+"?([^"\s]+)"?\s+\w+\s+\w+\s+\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)\s+\(size\s+([-\d.]+)\s+([-\d.]+)\)', content)
    for pad in pad_blocks:
        pads.append({
            "pin": pad[0],
            "x": round(float(pad[1]), 3),
            "y": round(-float(pad[2]), 3),
            "w": round(float(pad[3]), 3),
            "h": round(float(pad[4]), 3)
        })
    return part_name, {"pads": pads}

library = {}
print("Ищем совпадения в KiCad...")

for filepath in glob.glob(os.path.join(LIBRARY_PATH, "**", "*.kicad_mod"), recursive=True):
    name, data = parse_kicad_mod(filepath)
    if not name or not data: continue
    
    name_upper = name.upper()
    
    # Проверяем, нужен ли нам этот корпус
    for wanted in needed_footprints:
        # Упрощенное сравнение (например, CAP_0402 и C_0402)
        # Убираем префиксы и подчеркивания для сравнения
        clean_wanted = re.sub(r'[^A-Z0-9]', '', wanted)
        clean_name = re.sub(r'[^A-Z0-9]', '', name_upper)
        
        # Если нужный корпус является частью имени из KiCad или наоборот
        if clean_wanted in clean_name or clean_name in clean_wanted:
            library[wanted] = data # Сохраняем под именем из CSV!
            print(f"Найден: {wanted} -> {name}")
            break

# 3. Сохраняем результат
with open("my_board_lib.json", "w", encoding='utf-8') as f:
    json.dump(library, f, indent=2)

print(f"Готово! Создан файл my_board_lib.json. Найдено {len(library)} корпусов.")