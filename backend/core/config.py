"""Configuración del servidor; nunca se entrega .env al navegador."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_env(path=ROOT / '.env'):
    if not path.exists():
        return
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, sep, value = line.partition('=')
        if sep and key.strip().replace('_', '').isalnum():
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            os.environ.setdefault(key.strip(), value)


load_env()
DATA = Path(os.getenv('DATA_DIR', 'data')).expanduser()
if not DATA.is_absolute():
    DATA = ROOT / DATA
DATA = DATA.resolve()
FRONTEND = ROOT / 'frontend'
HOST = os.getenv('HOST', '127.0.0.1')
PORT = int(os.getenv('PORT', '8000'))
TIMEZONE = os.getenv('TIMEZONE', 'America/Lima')


def data_path(relative):
    """Solo archivos dentro de DATA; evita traversal y enlaces externos."""
    path = (DATA / relative).resolve()
    if not path.is_relative_to(DATA):
        raise ValueError('Ruta fuera del directorio de datos')
    return path
