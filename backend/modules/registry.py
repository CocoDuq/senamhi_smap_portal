"""Añadir módulos no obliga a cambiar el servidor HTTP ni el visor base."""
from importlib import import_module
import json
from ..core.config import ROOT


def load_modules():
    modules = []
    for name in json.loads((ROOT / 'config/modules.json').read_text(encoding='utf-8')):
        module = import_module(name)
        if not hasattr(module, 'ROUTES') or not hasattr(module, 'INFO'):
            raise ValueError('Cada módulo requiere INFO y ROUTES')
        modules.append(module)
    return modules
