import glob
import os

LIBRARY_PATH = "./footprints"

print("Ищем корпуса в библиотеке KiCad...")

# Ищем все файлы .kicad_mod
for filepath in glob.glob(os.path.join(LIBRARY_PATH, "**", "*.kicad_mod"), recursive=True):
    filename = os.path.basename(filepath)
    
    # Если в имени файла есть интересующие нас слова
    if any(k in filename.upper() for k in ["SOT-23", "SOT-89", "SOT-223", "CAPAE", "SOIC-18", "SOIC-16", "SOIC-8", "TO-252", "HDR-1X", "SIP-4"]):
        print(f"Найден: {filename}")