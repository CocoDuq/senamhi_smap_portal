"""Agregación temporal explícita de medias de intervalos de tres horas."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import numpy as np


def day_window(day, tz='America/Lima'):
    local = datetime.combine(datetime.fromisoformat(day).date(), time(), ZoneInfo(tz))
    return local.astimezone(timezone.utc), (local + timedelta(days=1)).astimezone(timezone.utc)


def overlap_hours(center, start, end):
    left, right = center-timedelta(minutes=90), center+timedelta(minutes=90)
    return max(0, (min(right, end)-max(left, start)).total_seconds()/3600)


def weighted_daily(samples, start, end, min_coverage=1.0):
    """samples: iterable (centro UTC consciente de zona, array 2D).

    Pondera cada media de 3 h por su solapamiento con el día. Esto supone
    valor constante en el tramo de 3 h, no recupera resolución subhoraria.
    Exige la cobertura seleccionada POR PÍXEL; no rellena valores faltantes.
    """
    if not 0 < min_coverage <= 1:
        raise ValueError('La cobertura mínima debe estar en (0,1]')
    numerator = denominator = None
    seen = set()
    intervals = []
    for center, values in samples:
        if center.tzinfo is None:
            raise ValueError('Timestamp sin zona horaria')
        weight = overlap_hours(center, start, end)
        if not weight:
            continue
        if center in seen:
            raise ValueError('Intervalo duplicado: seleccionar una sola revisión')
        if center.minute != 30 or center.second != 0 or center.hour % 3 != 1:
            raise ValueError('Centro temporal no corresponde a la malla SPL4SMGP de 3 h')
        seen.add(center)
        values = np.asarray(values, dtype='float32')
        if numerator is None:
            numerator = np.zeros(values.shape, dtype='float64')
            denominator = np.zeros(values.shape, dtype='float64')
        if values.shape != numerator.shape:
            raise ValueError('Las mallas no coinciden')
        valid = np.isfinite(values)
        numerator += np.where(valid, values, 0)*weight
        denominator += valid*weight
        intervals.append({'center_utc': center.isoformat(), 'overlap_hours': weight})
    if numerator is None:
        raise ValueError('No existen intervalos para ese día')
    total = (end-start).total_seconds()/3600
    result = np.full(numerator.shape, np.nan, dtype='float32')
    valid = (denominator >= total*min_coverage-1e-8) & (denominator > 0)
    np.divide(numerator, denominator, out=result, where=valid)
    return result, denominator, intervals
