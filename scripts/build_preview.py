import subprocess
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def manage(*args):
    return subprocess.run([sys.executable, "manage.py", *args], check=True)


manage(
    "import-vector",
    "--input", "data/vectors/peru.geojson",
    "--id", "peru",
    "--title", "Perú · límite de referencia",
    "--attribution", "geoBoundaries gbOpen PER ADM0",
)

today = datetime.now(ZoneInfo("America/Lima")).date()

for days_ago in range(3, 8):
    date = (today - timedelta(days=days_ago)).isoformat()
    print(f"Buscando un día completo de SMAP L4 para {date}", flush=True)
    try:
        manage("update-smap", "--date", date)
    except subprocess.CalledProcessError:
        continue

    print(f"Capa SMAP publicada para {date}", flush=True)
    break
else:
    raise SystemExit("No se pudo procesar ninguna fecha reciente de SMAP L4.")