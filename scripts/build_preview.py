import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo


def manage(*args):
    return subprocess.run([sys.executable, "manage.py", *args], check=True)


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


def main():
    manage(
        "import-vector",
        "--input", "data/vectors/peru.geojson",
        "--id", "peru",
        "--title", "Perú · límite nacional",
    )
    catalog = json.loads(subprocess.check_output(
        [sys.executable, "manage.py", "catalog"], encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    ))
    published = set(next(
        (layer["dates"] for layer in catalog["layers"] if layer["id"] == "smap_l4_surface"), []
    ))
    now = datetime.now(ZoneInfo("America/Lima"))
    latest = (now - timedelta(hours=60)).date()
    today = now.date().isoformat()
    ready = sum(latest.isoformat() < day <= today for day in published)
    # Se buscan fechas adicionales cuando el proveedor tiene huecos.
    for offset in range(21):
        if ready >= 7:
            break
        day = latest - timedelta(days=offset)
        if day.isoformat() in published or publish_day(day):
            ready += 1
    if not ready and not any(day <= today for day in published):
        raise SystemExit("No se pudo procesar ninguna fecha reciente de SMAP L4.")
    print(f"SMAP L4 superficial: {min(ready, 7)} de 7 fechas listas en la ventana de búsqueda.", flush=True)


if __name__ == "__main__":
    main()
