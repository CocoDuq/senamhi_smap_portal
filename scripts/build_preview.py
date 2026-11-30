import subprocess
import sys
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

HISTORY_DAYS = 30


def manage(*args):
    return subprocess.run([sys.executable, "manage.py", *args], check=True)


manage(
    "import-vector",
    "--input", "data/vectors/peru.geojson",
    "--id", "peru",
    "--title", "Perú · límite nacional",
)

def publish_day(day):
    date = day.isoformat()
    print(f"Buscando un día completo de SMAP L4 para {date}", flush=True)
    try:
        with TemporaryDirectory(prefix="athena-smap-") as download_dir:
            manage("update-smap", "--date", date, "--download-dir", download_dir)
    except subprocess.CalledProcessError:
        print(f"No se pudo publicar SMAP L4 para {date}", flush=True)
        return False
    print(f"Capa SMAP publicada para {date}", flush=True)
    return True


today = datetime.now(ZoneInfo("America/Lima")).date()
for days_ago in range(3, 8):
    latest = today - timedelta(days=days_ago)
    if publish_day(latest):
        break
else:
    raise SystemExit("No se pudo procesar ninguna fecha reciente de SMAP L4.")

for days_ago in range(1, HISTORY_DAYS):
    publish_day(latest - timedelta(days=days_ago))
