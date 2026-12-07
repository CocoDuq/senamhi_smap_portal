import {getTheme} from './theme.js';
import {periodScope} from './api.js';

function labelText(text) {
  const span = document.createElement('span');
  span.textContent = text;
  return span.innerHTML;
}

/* Las teselas de color y la consulta puntual conservan el dato original. */
export function createMap(config) {
  const map = L.map('map', {zoomControl: false, minZoom: 3, maxZoom: 14, zoomSnap: 0.25, zoomDelta: 0.5, fadeAnimation: false});
  map.attributionControl.setPrefix(false);
  map.createPane('basePane').style.zIndex = 200;
  map.createPane('rasterPane').style.zIndex = 350;
  map.createPane('referencePane').style.zIndex = 410;
  L.control.zoom({position: 'topright', zoomInTitle: 'Acercar', zoomOutTitle: 'Alejar'}).addTo(map);

  const baseChoices = {};
  let automaticGroup, automaticDefinition;
  function baseTile(definition, theme = getTheme()) {
    const url = definition.url || (theme === 'dark' ? definition.dark_url : definition.light_url);
    if (!url) return L.layerGroup();
    const layer = L.tileLayer(url, {pane: 'basePane', maxZoom: definition.max_zoom || 19,
      maxNativeZoom: definition.max_native_zoom || definition.max_zoom || 19,
      attribution: labelText(definition.attribution || ''), subdomains: 'abcd'});
    layer.on('tileerror', () => document.dispatchEvent(new CustomEvent('basemap-error')));
    return layer;
  }
  for (const definition of config.basemaps || []) {
    let layer;
    if (definition.light_url && definition.dark_url) {
      automaticDefinition = definition;
      automaticGroup = L.layerGroup([baseTile(definition)]);
      layer = automaticGroup;
    } else layer = baseTile(definition);
    baseChoices[labelText(definition.name)] = layer;
    if (definition.id === config.default_basemap) layer.addTo(map);
  }

  const rasterGroup = L.layerGroup().addTo(map);
  const layerControl = L.control.layers(baseChoices, {'Humedad del suelo': rasterGroup}, {
    position: 'topright', collapsed: false, sortLayers: false,
  }).addTo(map);
  // Apertura explícita mediante botón, sin cambios de estado al pasar el ratón.
  layerControl.options.collapsed = true;
  layerControl.collapse();
  const toggle = layerControl.getContainer().querySelector('.leaflet-control-layers-toggle');
  toggle.setAttribute('title', 'Capas y mapas base');
  toggle.setAttribute('aria-label', 'Capas y mapas base');
  toggle.setAttribute('aria-expanded', 'false');
  L.DomEvent.off(toggle, 'click keydown');
  function setLayerControlOpen(open) {
    open ? layerControl.expand() : layerControl.collapse();
    toggle.setAttribute('aria-expanded', String(open));
    toggle.textContent = open ? '×' : '';
  }
  L.DomEvent.on(toggle, 'click', event => {
    L.DomEvent.stop(event);
    setLayerControlOpen(toggle.getAttribute('aria-expanded') !== 'true');
  });
  L.DomEvent.on(toggle, 'keydown', event => {
    if (event.key === 'Enter' || event.key === ' ') {
      L.DomEvent.stop(event);
      setLayerControlOpen(toggle.getAttribute('aria-expanded') !== 'true');
    }
  });
  document.addEventListener('click', event => {
    if (!layerControl.getContainer().contains(event.target)) setLayerControlOpen(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
      setLayerControlOpen(false); toggle.focus();
    }
  });
  function sectionHeadings() {
    for (const [selector, title] of [['.leaflet-control-layers-base', 'Mapas base'], ['.leaflet-control-layers-overlays', 'Información y referencias']]) {
      const container = layerControl.getContainer().querySelector(selector);
      if (container && !container.querySelector('.layer-section-title')) {
        const heading = document.createElement('p');
        heading.className = 'layer-section-title'; heading.textContent = title;
        container.prepend(heading);
      }
    }
  }
  sectionHeadings();
  map.on('overlayadd overlayremove baselayerchange', sectionHeadings);
  const vectors = new Map();
  const boundaries = new Map();
  let highlightedBoundary;
  let raster, marker, selected = null;
  const fallbackBounds = [[-18.6, -81.5], [0.05, -68.5]];
  const fit = () => map.fitBounds(vectors.get('peru')?.layer.getBounds() || fallbackBounds, {padding: [25, 25]});
  fit();

  function vectorStyle(id) {
    const dark = getTheme() === 'dark';
    return {color: id === 'peru' ? (dark ? '#d3dae6' : '#33445e') : (dark ? '#9eb4cb' : '#64778b'),
      weight: id === 'peru' ? 1.1 : 0.85, fillOpacity: 0, opacity: 0.9};
  }
  function boundaryStyle(highlighted = false) {
    const dark = getTheme() === 'dark';
    return {color: highlighted ? (dark ? '#ffcc20' : '#0049b9') : (dark ? '#d3dae6' : '#33445e'),
      weight: highlighted ? 2.5 : 1, opacity: highlighted ? 1 : 0.85, fill: true, fillOpacity: 0};
  }
  function clearBoundary() {
    highlightedBoundary?.layer.setStyle(boundaryStyle());
    highlightedBoundary = undefined;
  }
  map.on('overlayadd', ({layer}) => {
    if (![...boundaries.values()].some(entry => entry.overlay === layer)) return;
    // Defer removal until Leaflet finishes updating the clicked checkbox.
    queueMicrotask(() => {
      if (!map.hasLayer(layer)) return;
      for (const {overlay} of boundaries.values()) if (overlay !== layer) map.removeLayer(overlay);
    });
  });
  map.on('overlayremove', ({layer}) => {
    if (highlightedBoundary?.overlay === layer) clearBoundary();
  });
  document.addEventListener('athena:themechange', () => {
    if (automaticGroup && automaticDefinition) automaticGroup.clearLayers().addLayer(baseTile(automaticDefinition));
    for (const [id, entry] of vectors) entry.layer.setStyle(vectorStyle(id));
    for (const {overlay} of boundaries.values()) overlay.setStyle(boundaryStyle());
    highlightedBoundary?.layer.setStyle(boundaryStyle(true));
    if (marker) marker.setStyle({color: getTheme() === 'dark' ? '#ffcc20' : '#0049b9'});
  });
  new ResizeObserver(() => map.invalidateSize({pan: false})).observe(document.getElementById('map'));
  new ResizeObserver(([entry]) => {
    document.querySelector('.map-panel').style.setProperty('--attribution-height', `${entry.target.getBoundingClientRect().height}px`);
  }).observe(map.attributionControl.getContainer());

  return {
    map, fit,
    waitForVisibleTiles() {
      const pending = [];
      map.eachLayer(layer => {
        if (layer instanceof L.GridLayer && layer.isLoading()) {
          pending.push(new Promise(resolve => layer.once('load remove', resolve)));
        }
      });
      return Promise.all(pending);
    },
    clearBoundary,
    setBoundaries(id, title, geojson) {
      const items = [];
      const features = [];
      const indices = new Map(geojson.features.map((feature, index) => [feature, index]));
      const overlay = L.geoJSON(geojson, {
        renderer: L.canvas({pane: 'referencePane'}), bubblingMouseEvents: false,
        style: () => boundaryStyle(),
        onEachFeature(feature, layer) {
          const name = feature.properties?.Nombre?.trim();
          if (name && layer.getBounds().isValid()) {
            const index = indices.get(feature);
            items.push({name, index});
            features[index] = layer;
            layer.on('click', ({latlng}) => map.fire('boundaryselect', {id, index, latlng}));
          }
        },
      });
      boundaries.set(id, {overlay, features});
      layerControl.addOverlay(overlay, title);
      sectionHeadings();
      return items;
    },
    selectBoundary(id, index, zoom) {
      clearBoundary();
      const {overlay, features} = boundaries.get(id);
      const layer = features[index];
      overlay.addTo(map);
      highlightedBoundary = {overlay, layer};
      layer.setStyle(boundaryStyle(true)).bringToFront();
      const bounds = layer.getBounds();
      if (zoom) map.fitBounds(bounds, {padding: [25, 25]});
      return bounds.getCenter();
    },
    clearPoint() {
      map.closePopup();
      if (marker) map.removeLayer(marker);
      marker = null; selected = null;
    },
    closePopup() { map.closePopup(); },
    clearRaster() { rasterGroup.clearLayers(); raster = null; },
    setRaster(layer, date, style, revision, {anomaly = false, published = false} = {}) {
      rasterGroup.clearLayers();
      const query = new URLSearchParams({palette: style.palette, min: style.min, max: style.max, revision, scope: periodScope});
      if (anomaly) query.set('mode', 'anomaly');
      if (published) query.set('published', '1');
      raster = L.tileLayer(`/tiles/${encodeURIComponent(layer)}/${date}/{z}/{x}/{y}.png?${query}`, {
        pane: 'rasterPane', opacity: style.opacity, maxNativeZoom: 12, maxZoom: 14, noWrap: true,
      });
      raster.on('tileerror', () => document.dispatchEvent(new CustomEvent('raster-error')));
      rasterGroup.addLayer(raster);
    },
    setOpacity(value) { raster?.setOpacity(value); },
    setVector(meta, geojson) {
      const existing = vectors.get(meta.id);
      const visible = existing ? map.hasLayer(existing.layer) : meta.id === 'peru';
      if (existing) { map.removeLayer(existing.layer); layerControl.removeLayer(existing.layer); }
      const layer = L.geoJSON(geojson, {pane: 'referencePane', interactive: false,
        attribution: labelText(meta.attribution || ''), style: vectorStyle(meta.id),
        pointToLayer: (feature, latlng) => L.circleMarker(latlng, {...vectorStyle(meta.id), radius: 4, pane: 'referencePane', interactive: false}),
      });
      vectors.set(meta.id, {layer});
      if (visible) layer.addTo(map);
      layerControl.addOverlay(layer, labelText(meta.title)); sectionHeadings();
      if (meta.id === 'peru' && !existing && !selected) fit();
    },
    removeMissingVectors(ids) {
      for (const [id, entry] of vectors) if (!ids.has(id)) {
        map.removeLayer(entry.layer); layerControl.removeLayer(entry.layer); vectors.delete(id);
      }
      sectionHeadings();
    },
    locate(lat, lon) {
      if (marker) map.removeLayer(marker);
      marker = L.circleMarker([lat, lon], {radius: 5, color: getTheme() === 'dark' ? '#ffcc20' : '#0049b9',
        fillColor: '#fff', fillOpacity: 1, weight: 2}).addTo(map);
      map.setView([lat, lon], 10);
    },
    showValue(lat, lon, {value, anomaly, percentile_range: percentileRange}, showZone) {
      selected = {lat, lon};
      const node = document.createElement('div');
      const valueLabel = document.createElement('strong');
      const sign = anomaly && value > 0 ? '+' : '';
      valueLabel.textContent = value === null ? 'Sin datos' : `${sign}${Number(value).toFixed(3)} m³/m³`;
      if (percentileRange) {
        const interval = document.createElement('strong');
        interval.textContent = `P${percentileRange[0]}–P${percentileRange[1]}`;
        node.append(interval);
        valueLabel.className = 'percentile-point-value';
      }
      node.append(valueLabel);
      if (showZone) {
        const link = document.createElement('a');
        link.href = '#';
        link.textContent = 'Mostrar gráfico del área';
        link.addEventListener('click', event => { event.preventDefault(); showZone(); });
        node.append(link);
      }
      L.popup({className: 'value-popup', closeButton: false, autoPan: true})
        .setLatLng([lat, lon]).setContent(node).openOn(map);
    },
    openHistoryPopup(latlng, name, details = [], rememberPoint = false) {
      if (rememberPoint) selected = {lat: latlng.lat, lon: latlng.lng};
      const node = document.createElement('div');
      const title = document.createElement('strong');
      title.className = 'history-name';
      title.textContent = name;
      const metadata = document.createElement('div');
      metadata.className = 'history-details';
      for (const detail of details) {
        const item = document.createElement('p');
        item.textContent = detail;
        metadata.append(item);
      }
      const chart = document.createElement('div');
      chart.className = 'history-chart popup-history';
      chart.setAttribute('aria-live', 'polite');
      const maxWidth = Math.max(115, Math.min(410, map.getSize().x - 54));
      node.style.width = `${maxWidth}px`;
      node.append(title, metadata, chart);
      const popup = L.popup({maxWidth, autoPan: true})
        .setLatLng(latlng).setContent(node).openOn(map);
      return {popup, chart};
    },
    getSelected() { return selected; },
  };
}
