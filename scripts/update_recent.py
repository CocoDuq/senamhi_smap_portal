"""Entrada para cron/Programador de tareas. Ejecutar desde la raíz del proyecto."""
import argparse
import logging
import math
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from backend.core import catalog
from backend.core.config import DATA, TIMEZONE
from backend.ingest.smap import download_day, process_day


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--days', type=int, default=7, help='Ventana de reintento')
    parser.add_argument('--lag', type=float, default=2.5, help='Días de margen por latencia NASA')
    parser.add_argument('--force', action='store_true', help='Reprocesar fechas publicadas')
    args = parser.parse_args()
    if not 1 <= args.days <= 366 or not math.isfinite(args.lag) or args.lag < 1:
        parser.error('days=1..366; lag>=1')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    catalog.init()
    lock = DATA/'update.lock'
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise SystemExit('Existe update.lock: hay otra actualización activa o quedó un bloqueo tras un cierre abrupto.')
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(str(os.getpid()))
        layers = {item['id']: item for item in catalog.layers()}
        existing = set(layers.get('smap_l4_surface', {}).get('dates', []))
        boundary = catalog.vector_path('peru')
        end = (datetime.now(ZoneInfo(TIMEZONE)) - timedelta(days=args.lag)).date()
        failures = 0
        for offset in reversed(range(args.days)):
            day = (end-timedelta(days=offset)).isoformat()
            if day in existing and not args.force:
                continue
            try:
                folder = download_day(day)
                path = process_day(day, folder, boundary)
                logging.info('Publicado %s: %s', day, path.name)
            except Exception as exc:
                failures += 1
                # El texto evita revelar objetos de autenticación o URLs firmadas.
                logging.error('Falló %s (%s). Reintentar o ejecutar manualmente para diagnosticar.', day, type(exc).__name__)
        if failures:
            raise SystemExit(1)
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
