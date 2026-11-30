"""Una sola definición para las teselas y la leyenda del navegador."""
import numpy as np

PALETTES = {
    'percentiles': {'title': 'Percentiles',
                    'breaks': [0, 2, 5, 10, 20, 30, 70, 80, 90, 95, 98, 100],
                    'colors': ['#631009', '#db2818', '#df7e2e', '#f2b272', '#ffff65', '#c5c5c5',
                               '#ddffff', '#98d2f4', '#4a9fec', '#247de2', '#1563c7']},
    'humedad_continua': {'title': 'Humedad del suelo', 'colors': [
        '#631009', '#db2818', '#df7e2e', '#f2b272', '#ffff65', '#c5c5c5',
        '#ddffff', '#98d2f4', '#398de4', '#1563c7',
    ]},
    'suelo': {'title': 'Tierra y agua', 'colors': ['#b96532', '#e9b45a', '#f4e9b8', '#88c9b7', '#278f9e', '#154d75']},
    'viridis': {'title': 'Viridis', 'colors': ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#fde725']},
    'azules': {'title': 'Azules', 'colors': ['#f7fbff', '#c6dbef', '#6baed6', '#2171b5', '#08306b']},
    'cividis': {'title': 'Cividis', 'colors': ['#00224e', '#35456c', '#666970', '#958f78', '#c7b866', '#fee838']},
    'magma': {'title': 'Magma', 'colors': ['#000004', '#3b0f70', '#8c2981', '#de4968', '#fe9f6d', '#fcfdbf']},
    'mako': {'title': 'Mako', 'colors': ['#0b0405', '#382a54', '#345986', '#338da4', '#5fc1ab', '#def5e5']},
    'turbo': {'title': 'Turbo', 'colors': ['#30123b', '#466be3', '#28bbec', '#32f298', '#a4fc3b', '#f9ba38', '#e4460a', '#7a0403']},
    'verdes_azules': {'title': 'Verdes y azules', 'colors': ['#f7fcf0', '#ccebc5', '#7bccc4', '#43a2ca', '#0868ac', '#084081']},
}


def percentile_class(values, thresholds):
    left = np.searchsorted(thresholds, values, side='left')
    right = np.searchsorted(thresholds, values, side='right')
    # Un valor repetido en varios cortes conserva una sola clase intermedia.
    return np.where(right - left > 1, (left + right) // 2, right)


def colorize(values, palette, vmin, vmax, thresholds=None):
    if palette not in PALETTES or not np.isfinite([vmin, vmax]).all() or vmin >= vmax:
        raise ValueError('Paleta o límites de escala inválidos')
    definition = PALETTES[palette]
    colors = np.array([[int(c[i:i+2], 16) for i in (1, 3, 5)]
                       for c in definition['colors']], dtype='uint8')
    valid = np.isfinite(values)
    if thresholds is not None:
        classes = percentile_class(values, thresholds)
        return np.concatenate([colors[classes], (valid * 255).astype('uint8')[..., None]], axis=-1)
    scaled = np.clip(np.nan_to_num((values-vmin)/(vmax-vmin)), 0, 1)
    rgb = np.stack([np.interp(scaled, np.linspace(0, 1, len(colors)), colors[:, i])
                    for i in range(3)], axis=-1).astype('uint8')
    return np.concatenate([rgb, (valid * 255).astype('uint8')[..., None]], axis=-1)
