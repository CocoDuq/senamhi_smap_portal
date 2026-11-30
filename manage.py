"""Entradas reproducibles: python manage.py --help."""
import argparse
import json
from pathlib import Path
from backend.core import catalog
from backend.core.config import DATA, TIMEZONE


def main():
    parser = argparse.ArgumentParser(description='Portal de humedad de suelo · Perú')
    subs = parser.add_subparsers(dest='command', required=True)
    subs.add_parser('serve', help='Iniciar servidor y frontend en el mismo puerto')
    subs.add_parser('demo', help='Crear datos SINTÉTICOS de prueba')
    subs.add_parser('catalog', help='Ver capas registradas')
    vector = subs.add_parser('import-vector', help='Convertir SHP/GeoJSON/GPKG y registrar')
    vector.add_argument('--input', required=True, type=Path)
    vector.add_argument('--id', required=True)
    vector.add_argument('--title', required=True)
    vector.add_argument('--attribution', default='')
    vector.add_argument('--layer', help='Nombre de capa dentro de un GeoPackage')
    raster = subs.add_parser('import-raster', help='Normalizar, recortar y publicar un GeoTIFF')
    raster.add_argument('--input', required=True, type=Path)
    raster.add_argument('--layer', required=True)
    raster.add_argument('--date', required=True)
    raster.add_argument('--title', required=True)
    raster.add_argument('--units', choices=['m3m3', 'percent'], default='m3m3')
    raster.add_argument('--band', type=int, default=1)
    raster.add_argument('--timezone', default='unspecified')
    raster.add_argument('--boundary', type=Path)
    raster.add_argument('--demo', action='store_true')
    for command in ('download-smap', 'process-smap', 'update-smap'):
        task = subs.add_parser(command, help={'download-smap': 'Descargar HDF5 globales de NASA',
                                              'process-smap': 'Procesar HDF5 ya descargados',
                                              'update-smap': 'Descargar, procesar y publicar un día'}[command])
        task.add_argument('--date', required=True)
        task.add_argument('--timezone', default=TIMEZONE)
        if command != 'process-smap':
            task.add_argument('--download-dir', type=Path)
        if command != 'download-smap':
            task.add_argument('--boundary', type=Path)
            task.add_argument('--variable', choices=['sm_surface', 'sm_rootzone'], default='sm_surface')
            task.add_argument('--min-coverage', type=float)
        if command == 'process-smap':
            task.add_argument('--input-dir', type=Path, default=DATA/'raw'/'smap_l4')
    ftp = subs.add_parser('fetch-ftp', help='Descargar límites usando .env')
    ftp.add_argument('--pattern')
    extract = subs.add_parser('extract-zip', help='Extraer ZIP con validación de rutas y tamaños')
    extract.add_argument('--input', type=Path, required=True)
    extract.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    catalog.init()

    def boundary():
        if getattr(args, 'boundary', None):
            return args.boundary
        try:
            return catalog.vector_path('peru')
        except FileNotFoundError:
            return DATA/'vectors'/'peru.geojson'

    if args.command == 'serve':
        from backend.server import main as serve
        serve()
    elif args.command == 'demo':
        from scripts.setup_demo import create_demo
        create_demo()
    elif args.command == 'catalog':
        print(json.dumps({'layers': catalog.layers(), 'vectors': catalog.vectors()}, ensure_ascii=False, indent=2))
    elif args.command == 'import-vector':
        from backend.processing.vectors import import_vector
        print(import_vector(args.input, args.id, args.title, args.attribution, args.layer))
    elif args.command == 'import-raster':
        from backend.processing.rasters import import_raster
        print(import_raster(args.input, args.layer, args.date, args.title, boundary(),
                            args.units, args.band, args.demo, args.timezone))
    elif args.command in ('download-smap', 'process-smap', 'update-smap'):
        from backend.ingest.smap import download_day, process_day
        catalog.validate_date(args.date)
        folder = args.input_dir if args.command == 'process-smap' else download_day(args.date, args.timezone, args.download_dir)
        if args.command != 'download-smap':
            print(process_day(args.date, folder, boundary(), args.variable, args.timezone, args.min_coverage))
        else:
            print(folder)
    elif args.command == 'fetch-ftp':
        from backend.ingest.ftp import download
        for path in download(args.pattern):
            print(path)
    elif args.command == 'extract-zip':
        from backend.processing.vectors import extract_zip
        print(extract_zip(args.input, args.output))


if __name__ == '__main__':
    main()
