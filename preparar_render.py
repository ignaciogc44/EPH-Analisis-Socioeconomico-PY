"""Descarga los trimestres oficiales requeridos para construir el servicio de Render."""
import json
from pathlib import Path
from sync_sources import fetch_eph

ROOT = Path(__file__).resolve().parent
reference = json.loads((ROOT / 'data/reference.json').read_text(encoding='utf-8'))
for period in sorted(reference['deflators']):
    year, quarter = period.split(' - ')
    year, quarter = int(year), int(quarter.removesuffix('T'))
    names = [('personas', f'usu_individual_T{quarter}{year % 100:02d}.txt'),
             ('hogares', f'usu_hogar_T{quarter}{year % 100:02d}.txt')]
    if not all((ROOT / 'data' / unit / name).is_file() for unit, name in names):
        fetch_eph(year, quarter)
print(f"Bases disponibles: {len(reference['deflators'])} trimestres.")
