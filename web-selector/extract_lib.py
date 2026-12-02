import json, csv, re, sys

def norm(s):
    return re.sub(r'[^A-Z0-9]', '', s.upper())

def extract(kicad_path, csv_path, out_path="project_lib.json"):
    with open(kicad_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    fps = raw.get("footprints", raw)
    index = {norm(k): (k, v) for k, v in fps.items()}

    with open(csv_path, "r", encoding="utf-8-sig") as f:
        sample = f.read(2048)
        f.seek(0)
        sep = ";" if ";" in sample.splitlines()[0] else ","
        rows = list(csv.DictReader(f, delimiter=sep))

    needed = {r.get("Footprint", "").strip() for r in rows if r.get("Footprint")}
    result = {}

    for fp in sorted(needed):
        if not fp:
            continue
        key = norm(fp)
        if key in index:
            result[fp] = index[key][1]
            continue
        # Поиск по частичному совпадению (например, SOIC16, SOT89, TO252)
        for nk, (orig_k, val) in index.items():
            if len(key) >= 4 and (nk.startswith(key[:7]) or key.startswith(nk[:7])):
                result[fp] = val
                break

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"Готово: из {len(needed)} уникальных корпусов CSV извлечено {len(result)} в {out_path}")
    missing = needed - set(result.keys())
    if missing:
        print("Не найдены в KiCad-базе (добавить вручную):", ", ".join(sorted(missing)))

if __name__ == "__main__":
    kicad_file = sys.argv[1] if len(sys.argv) > 1 else "kicad_library.json"
    csv_file = sys.argv[2] if len(sys.argv) > 2 else "212.csv"
    extract(kicad_file, csv_file)
