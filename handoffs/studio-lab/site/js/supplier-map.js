// Satellite map for the supplier directory: MapLibre GL JS (pinned, from the allowed CDN) over imagery that ships in
// the site. The artifact cannot fetch outside tiles, so everything the map draws is a file in map/:
//   sat-z5-9.json, sat-z10.json, sat-z11-12.json   USGS The National Map imagery (public domain), base64 JPEG tiles
//   vectors.json                                    US Census TIGER state, county and highway lines
//   places.json                                     US Census place names
// Built by handoffs/suppliers-mt/scripts/build_map.py. MapLibre starts its worker from a blob: URL (worker-src allows it)
// and its stylesheet is a local copy (css/maplibre-gl.css), because only Google Fonts stylesheets may come from a CDN.

export const MAP_CONFIG = {
  maplibre: 'https://cdn.jsdelivr.net/npm/maplibre-gl@5.24.1/dist/maplibre-gl.js',
  css: 'css/maplibre-gl.css',
  // opengeos' MapLibre add-on (MIT), pinned: layer visibility and opacity panel. Its stylesheet is a local copy for the CSP.
  layerControl: 'https://cdn.jsdelivr.net/npm/maplibre-gl-layer-control@0.18.3/dist/index.mjs',
  layerControlCss: 'css/maplibre-gl-layer-control.css',
  // 'bundled' = the tiles packed in the site (needed inside the artifact). When the app runs locally with open internet
  // (plan Phase 5) this is the one line to change: a live tile URL template, for example the same USGS service
  //   'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}'
  // or an OpenFreeMap / GeoLibre style. Nothing else needs to change.
  tiles: 'bundled',
  maxZoom: 12,
  bounds: [[-116.16, 45.34], [-111.9, 48.31]], // [west, south], [east, north]: the 100-mile area around Missoula
};
export const MAP_CREDIT = 'Imagery: USGS The National Map, public domain · Boundaries: US Census TIGER';

let libPromise = null;
export function loadMapLib() {
  libPromise ??= new Promise((resolve, reject) => {
    if (window.maplibregl) { resolve(window.maplibregl); return; }
    for (const href of [MAP_CONFIG.css, MAP_CONFIG.layerControlCss]) {
      const link = document.createElement('link');
      link.rel = 'stylesheet'; link.href = href;
      document.head.append(link);
    }
    const s = document.createElement('script');
    s.src = MAP_CONFIG.maplibre; s.crossOrigin = 'anonymous';
    s.onload = () => (window.maplibregl ? resolve(window.maplibregl) : reject(new Error('MapLibre did not define maplibregl')));
    s.onerror = () => reject(new Error('MapLibre failed to load'));
    document.head.append(s);
  });
  return libPromise;
}

const BLANK = Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='), (c) => c.charCodeAt(0)).buffer;
const packs = new Map();
const packName = (z) => (z <= 9 ? 'map/sat-z5-9.json' : z === 10 ? 'map/sat-z10.json' : 'map/sat-z11-12.json');
function loadPack(name) {
  if (!packs.has(name)) packs.set(name, fetch(name).then((r) => { if (!r.ok) throw new Error(`${name}: ${r.status}`); return r.json(); }));
  return packs.get(name);
}
function b64ToBuffer(b64) {
  const bin = atob(b64);
  const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u.buffer;
}

class LegendControl {
  onAdd() {
    this.el = document.createElement('div');
    this.el.className = 'maplibregl-ctrl dir-legend';
    this.el.innerHTML = '<span><i class="lg total"></i>Total</span><span><i class="lg semi"></i>Semi</span><span><i class="lg own"></i>Owner</span><span><i class="lg centre"></i>Centre</span>';
    return this.el;
  }
  onRemove() { this.el?.remove(); }
}

const rad = (d) => (d * Math.PI) / 180;
function circle(lat, lon, miles, n = 90) {
  const out = [];
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * 2 * Math.PI;
    out.push([lon + (miles * Math.sin(a)) / (69.17 * Math.cos(rad(lat))), lat + (miles * Math.cos(a)) / 69.0]);
  }
  return out;
}
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/**
 * host: element that gets the map. opts: { suppliers, logoUrl(s), describe(s) -> {line, cls}, onPick(id) }.
 * Returns { ready, update({centre, ringMiles, visible:Set(id), fit:'ring'|'visible'}), resize(), destroy() }.
 */
export function createSatMap(host, opts) {
  let map = null, ml = null;
  const pins = new Map();
  const towns = [];
  let centreMarker = null, popup = null, built = false;
  const state = { zoom: 8 };

  const ready = (async () => {
    ml = await loadMapLib();
    const probe = document.createElement('canvas');
    if (!(probe.getContext('webgl2') || probe.getContext('webgl'))) throw new Error('WebGL is not available');
    // the satellite tiles come from the packed files through one custom protocol
    ml.addProtocol('usgs', async (params) => {
      const [z, x, y] = params.url.replace('usgs://', '').split('/').map(Number);
      try {
        const pack = await loadPack(packName(z));
        const b = pack.tiles[`${z}/${x}/${y}`];
        return { data: b ? b64ToBuffer(b) : BLANK };
      } catch (_) { return { data: BLANK }; }
    });
    const live = MAP_CONFIG.tiles !== 'bundled';
    const tiles = [live ? MAP_CONFIG.tiles : 'usgs://{z}/{x}/{y}'];
    map = new ml.Map({
      container: host, center: [-113.99, 46.87], zoom: 8.6, minZoom: 5.5, maxZoom: MAP_CONFIG.maxZoom + 1.5,
      attributionControl: false, cooperativeGestures: true, dragRotate: false, pitchWithRotate: false, fadeDuration: 0,
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#1c2a24' } }] },
    });
    map.touchZoomRotate.disableRotation();
    map.addControl(new ml.NavigationControl({ showCompass: false }), 'top-right');
    map.addControl(new ml.ScaleControl({ unit: 'imperial' }), 'bottom-left');
    map.addControl(new ml.AttributionControl({ compact: false, customAttribution: MAP_CREDIT }), 'bottom-right');
    await new Promise((res, rej) => { map.once('load', res); map.once('error', (e) => rej(e.error || new Error('map error'))); });
    map.addSource('sat', { type: 'raster', tiles, tileSize: 256, minzoom: 5, maxzoom: live ? 16 : 10, bounds: [].concat(...MAP_CONFIG.bounds) });
    map.addLayer({ id: 'sat', type: 'raster', source: 'sat', paint: { 'raster-saturation': -0.05, 'raster-contrast': 0.08 } });
    if (!live) {
      map.addSource('sat-hi', { type: 'raster', tiles, tileSize: 256, minzoom: 11, maxzoom: 12, bounds: [].concat(...MAP_CONFIG.bounds) });
      map.addLayer({ id: 'sat-hi', type: 'raster', source: 'sat-hi', minzoom: 11 });
    }
    const vec = await (await fetch('map/vectors.json')).json();
    map.addSource('counties', { type: 'geojson', data: vec.counties });
    map.addSource('states', { type: 'geojson', data: vec.states });
    map.addSource('roads', { type: 'geojson', data: vec.roads });
    map.addLayer({ id: 'counties', type: 'line', source: 'counties', paint: { 'line-color': '#ffffff', 'line-opacity': 0.4, 'line-width': 0.8, 'line-dasharray': [3, 2] } });
    map.addLayer({ id: 'roads', type: 'line', source: 'roads', minzoom: 7.5, paint: { 'line-color': '#ffe9a8', 'line-opacity': 0.75, 'line-width': ['interpolate', ['linear'], ['zoom'], 7.5, 0.8, 11, 2.2] } });
    map.addLayer({ id: 'states', type: 'line', source: 'states', paint: { 'line-color': '#ffd166', 'line-width': 2.2, 'line-opacity': 0.95 } });
    map.addSource('ring', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
    map.addLayer({ id: 'ring-fill', type: 'fill', source: 'ring', paint: { 'fill-color': '#4c9cff', 'fill-opacity': 0.07 } });
    map.addLayer({ id: 'ring-line', type: 'line', source: 'ring', paint: { 'line-color': '#4c9cff', 'line-width': 2.4 } });
    map.addControl(new LegendControl(), 'bottom-left');
    try { // the add-on is optional: the map works without it
      const { LayerControl } = await import(MAP_CONFIG.layerControl);
      map.addControl(new LayerControl({
        collapsed: true, layers: ['sat', 'counties', 'roads', 'states', 'ring-line'], panelWidth: 300, showStyleEditor: false,
        layerStates: { sat: { name: 'USGS satellite' }, counties: { name: 'County lines' }, roads: { name: 'Interstates and US highways' }, states: { name: 'State border' }, 'ring-line': { name: 'Radius ring' } },
      }), 'top-left');
      map.on('styledata', () => { // the high-zoom tiles follow the satellite switch
        if (!map.getLayer('sat-hi')) return;
        const v = map.getLayoutProperty('sat', 'visibility') || 'visible';
        if ((map.getLayoutProperty('sat-hi', 'visibility') || 'visible') !== v) map.setLayoutProperty('sat-hi', 'visibility', v);
      });
    } catch (e) { console.warn('layer control add-on not loaded:', e.message); }
    const places = await (await fetch('map/places.json')).json();
    for (const p of places) {
      const e = document.createElement('div');
      e.className = `dir-town r${p.r}${p.k === 'cdp' ? ' cdp' : ''}`;
      e.textContent = p.n;
      towns.push(new ml.Marker({ element: e, anchor: 'center' }).setLngLat([p.lon, p.lat]).addTo(map));
    }
    for (const [name, lon, lat] of [['MONTANA', -113.15, 47.62], ['IDAHO', -115.55, 46.5]]) {
      const e = document.createElement('div'); e.className = 'dir-state'; e.textContent = name;
      new ml.Marker({ element: e, anchor: 'center' }).setLngLat([lon, lat]).addTo(map);
    }
    for (const s of opts.suppliers) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = `dir-pin ${s.cls}${s.own ? ' own' : ''}${s.dark ? ' dk' : ''}`;
      b.setAttribute('aria-label', `${s.name}, ${s.city}, ${s.cls === 'total' ? 'total' : 'semi'} supplier`);
      const logo = opts.logoUrl(s);
      if (logo) { const i = document.createElement('img'); i.alt = ''; i.src = logo; b.append(i); }
      else b.append(document.createTextNode(s.name[0]));
      b.addEventListener('click', (ev) => { ev.stopPropagation(); showPopup(s); });
      pins.set(s.id, { s, marker: new ml.Marker({ element: b, anchor: 'center' }).setLngLat([s.lon, s.lat]).addTo(map), el: b });
    }
    const zoomTier = () => {
      const z = map.getZoom(); state.zoom = z;
      host.dataset.zoom = z < 8.3 ? 'far' : z < 9.6 ? 'mid' : 'near';
      host.dataset.towns = z < 8.2 ? '1' : z < 9.6 ? '2' : '3';
    };
    map.on('zoom', zoomTier); zoomTier();
    map.on('click', () => popup?.remove());
    built = true;
  })();

  function showPopup(s) {
    popup?.remove();
    const d = opts.describe(s);
    const wrap = document.createElement('div');
    wrap.className = 'dir-pop';
    wrap.innerHTML = `<b>${esc(s.name)}</b><span class="dir-popc ${s.cls}">${s.cls === 'total' ? 'Total' : 'Semi'}${s.own ? ' · owner' : ''}</span><p>${esc(d.line)}</p>`;
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'btn'; btn.textContent = 'Open supplier card';
    btn.addEventListener('click', () => { popup?.remove(); opts.onPick(s.id); });
    wrap.append(btn);
    popup = new ml.Popup({ closeButton: true, offset: 16, maxWidth: '260px' }).setLngLat([s.lon, s.lat]).setDOMContent(wrap).addTo(map);
  }

  function update({ centre, ringMiles, visible, fit }) {
    if (!built) return;
    for (const { s, el } of pins.values()) el.style.display = visible.has(s.id) ? '' : 'none';
    map.getSource('ring').setData(ringMiles ? { type: 'Feature', geometry: { type: 'Polygon', coordinates: [circle(centre.lat, centre.lon, ringMiles)] }, properties: {} } : { type: 'FeatureCollection', features: [] });
    centreMarker?.remove();
    const e = document.createElement('div');
    e.className = `dir-centre ${centre.kind}`;
    e.innerHTML = `<span></span><b>${esc(centre.kind === 'office' ? 'Office' : centre.kind === 'city-centre' || centre.id === 'missoula' ? 'City centre' : 'Job')}</b>`;
    centreMarker = new ml.Marker({ element: e, anchor: 'center' }).setLngLat([centre.lon, centre.lat]).addTo(map);
    if (!fit) return;
    let bounds;
    if (fit === 'ring' && ringMiles) bounds = circle(centre.lat, centre.lon, ringMiles * 1.04);
    else {
      const pts = [...pins.values()].filter(({ s }) => visible.has(s.id)).map(({ s }) => [s.lon, s.lat]).concat([[centre.lon, centre.lat]]);
      bounds = pts.length > 1 ? pts : circle(centre.lat, centre.lon, 20);
    }
    const bb = bounds.reduce((b, p) => [[Math.min(b[0][0], p[0]), Math.min(b[0][1], p[1])], [Math.max(b[1][0], p[0]), Math.max(b[1][1], p[1])]], [[180, 90], [-180, -90]]);
    map.resize();
    map.fitBounds(bb, { padding: 28, duration: 0, maxZoom: 11.5 });
  }

  return {
    ready, update,
    resize: () => map?.resize(),
    openPopup: (id) => { const p = pins.get(id); if (p) showPopup(p.s); },
    stats: () => ({ built, pins: pins.size, towns: towns.length, zoom: map ? map.getZoom() : state.zoom, layers: map ? map.getStyle().layers.map((l) => l.id) : [] }),
    destroy: () => { map?.remove(); map = null; },
  };
}
