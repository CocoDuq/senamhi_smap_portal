"""Registro SQLite: publicar una capa no requiere editar JavaScript."""
import json
import re
import sqlite3
from datetime import date
from .config import DATA, data_path


def validate_id(value):
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', value):
        raise ValueError('ID inválido: usar minúsculas, números y guion bajo')
    return value


def validate_date(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError('Fecha inválida: usar YYYY-MM-DD')
    return value


def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / 'catalog.sqlite', timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    return db


def init():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS rasters (
          layer TEXT NOT NULL, day TEXT NOT NULL, path TEXT NOT NULL,
          metadata TEXT NOT NULL, PRIMARY KEY(layer, day));
        CREATE TABLE IF NOT EXISTS vectors (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, path TEXT NOT NULL,
          attribution TEXT NOT NULL);
        ''')


def publish(layer, day, path, metadata):
    validate_id(layer)
    validate_date(day)
    relative = str(path.resolve().relative_to(DATA))
    with connect() as db:
        db.execute('INSERT OR REPLACE INTO rasters VALUES (?,?,?,?)',
                   (layer, day, relative, json.dumps(metadata, ensure_ascii=False)))


def raster(layer, day):
    validate_id(layer)
    validate_date(day)
    with connect() as db:
        row = db.execute('SELECT * FROM rasters WHERE layer=? AND day=?', (layer, day)).fetchone()
    if row is None:
        raise FileNotFoundError('No hay ráster para esa capa y fecha')
    return data_path(row['path']), json.loads(row['metadata'])


def layers():
    with connect() as db:
        rows = db.execute('SELECT layer,day,metadata FROM rasters ORDER BY layer,day').fetchall()
    result = {}
    for row in rows:
        layer = row['layer']
        meta = json.loads(row['metadata'])
        if layer not in result:
            result[layer] = {'id': layer, 'dates': [], 'metadata_by_date': {}}
        result[layer]['dates'].append(row['day'])
        result[layer]['metadata_by_date'][row['day']] = meta
        # La ficha general corresponde a la fecha más reciente.
        result[layer].update({k: v for k, v in meta.items() if k not in ('sources',)})
    return list(result.values())


def publish_vector(identifier, title, path, attribution=''):
    validate_id(identifier)
    relative = str(path.resolve().relative_to(DATA))
    with connect() as db:
        db.execute('INSERT OR REPLACE INTO vectors VALUES (?,?,?,?)',
                   (identifier, title, relative, attribution))


def vectors():
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT id,title,attribution FROM vectors ORDER BY id')]


def vector_path(identifier):
    validate_id(identifier)
    with connect() as db:
        row = db.execute('SELECT path FROM vectors WHERE id=?', (identifier,)).fetchone()
    if not row:
        raise FileNotFoundError('Capa vectorial no registrada')
    return data_path(row['path'])
