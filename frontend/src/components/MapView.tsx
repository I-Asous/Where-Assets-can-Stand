import * as maplibregl from 'maplibre-gl';
import type { GeoJSONSource, LngLatLike, Map as MlMap } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
// MapLibre v6 loads its worker from a separate file next to the library. Once Vite bundles the
// library that relative path no longer exists, so ship the worker as an asset and point at it.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { CheckResult, FeatureCollection, Status } from '../lib/types';

export interface LayerState {
  zones: boolean;
  dcLine: boolean;
  bc: boolean;
  buildings: boolean;
  /** Every MTA bus stop citywide, drawn under the D-overlay stops. Fetched on first use. */
  allStops: boolean;
  stops: Exclude<Status, 'outside'>[];
}

export const DEFAULT_LAYERS: LayerState = { zones: true, dcLine: true, bc: true, buildings: false, allStops: false, stops: ['in', 'edge', 'near'] };

interface Props {
  layers?: LayerState;
  marker?: [number, number] | null;
  points?: CheckResult[];
  onMapClick?: (lon: number, lat: number) => void;
  fitPoints?: boolean;
  hint?: string;
  legend?: boolean;
  /** Fly here whenever this object changes (e.g. after an address search). */
  focus?: { lon: number; lat: number } | null;
}

maplibregl.setWorkerUrl(workerUrl);

const STYLE = 'https://tiles.openfreemap.org/styles/positron';
const NYC: LngLatLike = [-73.94, 40.70];
const BUILDINGS_MIN_ZOOM = 15;

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// Layer data is static per session: fetch once, share across pages.
let shared: Promise<{ zones: FeatureCollection; dcLine: FeatureCollection; stops: FeatureCollection }> | null = null;
const loadShared = () => (shared ??= Promise.all([api.zones(), api.dcLine(), api.stops()]).then(([zones, dcLine, stops]) => ({ zones, dcLine, stops })));
let bcShared: Promise<FeatureCollection | null> | null = null;
const loadBc = () => (bcShared ??= api.bcZones().catch(() => null));
// ~13.5k points, ~0.3 MB gzipped: only fetched when the layer is first switched on.
let allStopsShared: Promise<FeatureCollection> | null = null;
const loadAllStops = () => (allStopsShared ??= api.allStops().catch((e) => { allStopsShared = null; throw e; }));

const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] };

function pointsFc(points: CheckResult[]): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: points
      .filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon))
      .map((p) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
        properties: { id: p.id ?? '', result: p.result, asset: p.asset_name ?? p.asset_type, exposure: p.exposure ?? '' },
      })),
  };
}

export default function MapView({ layers = DEFAULT_LAYERS, marker, points, onMapClick, fitPoints, hint, legend = true, focus }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const markerRef = useRef<maplibregl.Marker | null>(null);
  const clickRef = useRef(onMapClick);
  const [ready, setReady] = useState(false);
  const [bcAvailable, setBcAvailable] = useState(false);
  const [allStopsStatus, setAllStopsStatus] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle');
  clickRef.current = onMapClick;

  // ---- create map once
  useEffect(() => {
    if (!el.current) return;
    const map = new maplibregl.Map({ container: el.current, style: STYLE, center: NYC, zoom: 10, attributionControl: { compact: true } });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-right');

    map.on('load', async () => {
      const { zones, dcLine, stops } = await loadShared();
      const red = css('--cat-d'), orange = css('--cat-c'), grey = css('--cat-b'), ink = '#000';

      map.addSource('bc', { type: 'geojson', data: EMPTY });
      map.addLayer({ id: 'bc-fill', type: 'fill', source: 'bc', layout: { visibility: 'none' },
        paint: {
          'fill-color': ['match', ['get', 'band'], 'C1500', orange, 'C2600', orange, grey],
          'fill-opacity': ['match', ['get', 'band'], 'C1500', 0.3, 'C2600', 0.13, 0.1],
        } });

      map.addSource('zones', { type: 'geojson', data: zones });
      map.addLayer({ id: 'zones-fill', type: 'fill', source: 'zones', paint: { 'fill-color': red, 'fill-opacity': 0.28 } });
      map.addLayer({ id: 'zones-line', type: 'line', source: 'zones', paint: { 'line-color': red, 'line-width': 1.2 } });

      map.addSource('dcline', { type: 'geojson', data: dcLine });
      map.addLayer({ id: 'dcline', type: 'line', source: 'dcline', paint: { 'line-color': ink, 'line-width': 2, 'line-dasharray': [3, 2] } });

      map.addSource('buildings', { type: 'geojson', data: EMPTY });
      map.addLayer({ id: 'buildings', type: 'fill', source: 'buildings', minzoom: BUILDINGS_MIN_ZOOM, layout: { visibility: 'none' },
        paint: { 'fill-color': ['match', ['get', 'category'], 'D', red, 'C', orange, grey], 'fill-opacity': 0.75, 'fill-outline-color': ink } });

      map.addSource('stops-all', { type: 'geojson', data: EMPTY });
      map.addLayer({ id: 'stops-all', type: 'circle', source: 'stops-all', layout: { visibility: 'none' }, paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 1.5, 13, 2.5, 16, 5],
        'circle-color': css('--accent'),
        'circle-stroke-color': '#fff', 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, 0, 14, 1] } });

      map.addSource('stops', { type: 'geojson', data: stops });
      map.addLayer({ id: 'stops', type: 'circle', source: 'stops', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 10, 3, 16, 8],
        'circle-color': ['match', ['get', 'status'], 'in', css('--st-in'), 'edge', css('--st-edge'), css('--st-near')],
        'circle-stroke-color': ink, 'circle-stroke-width': 1.5 } });

      map.addSource('points', { type: 'geojson', data: EMPTY });
      map.addLayer({ id: 'points', type: 'circle', source: 'points', paint: {
        'circle-radius': 8,
        'circle-color': ['match', ['get', 'result'], 'OK', css('--ok'), 'EXCEEDS', css('--exceeds'), 'VERIFY', css('--verify'), '#000'],
        'circle-stroke-color': ink, 'circle-stroke-width': 3 } });

      const popup = (lngLat: maplibregl.LngLatLike, html: string) =>
        new maplibregl.Popup({ closeButton: true, maxWidth: '300px' }).setLngLat(lngLat).setHTML(html).addTo(map);

      map.on('click', (e) => {
        const f = map.queryRenderedFeatures(e.point, { layers: ['stops', 'stops-all', 'points', 'buildings'].filter((l) => map.getLayoutProperty(l, 'visibility') !== 'none') })[0];
        if (f?.layer.id === 'stops') {
          const p = f.properties as Record<string, string | number | null>;
          const dist = p.dist_to_d_edge_ft == null || p.dist_to_d_edge_ft === 'null' ? 'whole-island D' : `${Math.round(Number(p.dist_to_d_edge_ft))} ft`;
          popup(e.lngLat, `<h4>${p.stop_name}</h4>Stop ${p.stop_id} · ${p.boroname}<br>Routes: ${p.routes}<br>Status: <b>${String(p.status).toUpperCase()}</b> · D body ${p.d_id}<br>D/C line: ${dist}`);
        } else if (f?.layer.id === 'stops-all') {
          const p = f.properties as Record<string, string | number>;
          popup(e.lngLat, `<h4>${p.stop_name}</h4>Stop ${p.stop_id}<br>Routes: ${p.routes || '—'}<br>Not in or near Exposure D`);
        } else if (f?.layer.id === 'points') {
          const p = f.properties as Record<string, string>;
          popup(e.lngLat, `<h4>${p.id || 'Asset'}</h4>${p.asset}<br>Exposure ${p.exposure} · <b>${p.result}</b>`);
        } else if (f?.layer.id === 'buildings') {
          const p = f.properties as Record<string, string | number>;
          popup(e.lngLat, `<h4>Building ${p.bin ?? ''}</h4>Exposure <b>${p.category}</b><br>Roof height: ${p.height_roof ?? '—'} ft<br>${p.basis ?? ''}`);
        }
        clickRef.current?.(e.lngLat.lng, e.lngLat.lat);
      });
      for (const id of ['stops', 'stops-all', 'points', 'buildings']) {
        map.on('mouseenter', id, () => (map.getCanvas().style.cursor = 'pointer'));
        map.on('mouseleave', id, () => (map.getCanvas().style.cursor = ''));
      }

      const bc = await loadBc();
      if (bc) {
        (map.getSource('bc') as GeoJSONSource).setData(bc);
        setBcAvailable(true);
      }
      setReady(true);
    });
    return () => map.remove();
  }, []);

  // ---- layer visibility + stop filter
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const vis = (on: boolean) => (on ? 'visible' : 'none');
    map.setLayoutProperty('zones-fill', 'visibility', vis(layers.zones));
    map.setLayoutProperty('zones-line', 'visibility', vis(layers.zones));
    map.setLayoutProperty('dcline', 'visibility', vis(layers.dcLine));
    map.setLayoutProperty('bc-fill', 'visibility', vis(layers.bc && bcAvailable));
    map.setLayoutProperty('buildings', 'visibility', vis(layers.buildings));
    map.setLayoutProperty('stops-all', 'visibility', vis(layers.allStops));
    map.setFilter('stops', ['in', ['get', 'status'], ['literal', layers.stops]]);
  }, [layers, ready, bcAvailable]);

  // ---- all bus stops: fetch once, the first time the layer is switched on
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !layers.allStops || allStopsStatus === 'ready' || allStopsStatus === 'loading') return;
    setAllStopsStatus('loading');
    loadAllStops()
      .then((fc) => { (map.getSource('stops-all') as GeoJSONSource | undefined)?.setData(fc); setAllStopsStatus('ready'); })
      .catch(() => setAllStopsStatus('error'));
  }, [layers.allStops, ready, allStopsStatus]);

  // ---- buildings: fetch by bbox when zoomed in
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !layers.buildings) return;
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    const refresh = () => {
      clearTimeout(timer);
      timer = setTimeout(async () => {
        if (map.getZoom() < BUILDINGS_MIN_ZOOM) return;
        const b = map.getBounds();
        try {
          const fc = await api.buildings([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]);
          if (!cancelled) (map.getSource('buildings') as GeoJSONSource).setData(fc);
        } catch { /* layer not built or bbox too big: leave as is */ }
      }, 250);
    };
    refresh();
    map.on('moveend', refresh);
    return () => { cancelled = true; clearTimeout(timer); map.off('moveend', refresh); };
  }, [layers.buildings, ready]);

  // ---- marker
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (!marker) { markerRef.current?.remove(); markerRef.current = null; return; }
    if (!markerRef.current) {
      const dot = document.createElement('div');
      dot.style.cssText = 'width:22px;height:22px;background:#006747;border:4px solid #000;box-shadow:3px 3px 0 #000;transform:rotate(45deg)';
      markerRef.current = new maplibregl.Marker({ element: dot });
    }
    markerRef.current.setLngLat(marker).addTo(map);
  }, [marker]);

  // ---- focus
  useEffect(() => {
    if (focus) mapRef.current?.flyTo({ center: [focus.lon, focus.lat], zoom: Math.max(mapRef.current.getZoom(), 15), duration: 900 });
  }, [focus]);

  // ---- batch points
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const fc = pointsFc(points ?? []);
    (map.getSource('points') as GeoJSONSource).setData(fc);
    if (fitPoints && fc.features.length) {
      const b = new maplibregl.LngLatBounds();
      fc.features.forEach((f) => b.extend((f.geometry as GeoJSON.Point).coordinates as [number, number]));
      map.fitBounds(b, { padding: 60, maxZoom: 15, duration: 600 });
    }
  }, [points, ready, fitPoints]);

  return (
    <div className="map">
      <div ref={el} style={{ position: 'absolute', inset: 0 }} />
      {hint && <div className="map-hint">{hint}</div>}
      {legend && (
        <details className="map-legend" open={!window.matchMedia('(max-width: 600px)').matches}>
          <summary>Legend</summary>
          <div><span className="swatch" style={{ background: 'color-mix(in srgb, var(--cat-d) 40%, white)', borderColor: 'var(--cat-d)' }} />Exposure D zone</div>
          <div><span className="swatch" style={{ border: 0, borderTop: '3px dashed #000', height: 0 }} />Inland D/C line</div>
          {bcAvailable && layers.bc && <>
            <div><span className="swatch" style={{ background: 'color-mix(in srgb, var(--cat-c) 40%, white)' }} />C · ≤1,500 ft from shore</div>
            <div><span className="swatch" style={{ background: 'color-mix(in srgb, var(--cat-c) 15%, white)' }} />C if &gt;30 ft tall · ≤2,600 ft</div>
            <div><span className="swatch" style={{ background: 'color-mix(in srgb, var(--cat-b) 15%, white)' }} />B (derived)</div>
          </>}
          {layers.buildings && <div><span className="swatch" style={{ background: 'var(--cat-d)' }} /><span className="swatch" style={{ background: 'var(--cat-c)' }} /><span className="swatch" style={{ background: 'var(--cat-b)' }} />Buildings D / C / B (zoom ≥ 15)</div>}
          <div><span className="swatch round" style={{ background: 'var(--st-in)' }} />Stop in D</div>
          <div><span className="swatch round" style={{ background: 'var(--st-edge)' }} />Stop at edge</div>
          <div><span className="swatch round" style={{ background: 'var(--st-near)' }} />Stop near D</div>
          {layers.allStops && <div><span className="swatch round" style={{ background: 'var(--accent)' }} />Other bus stop{allStopsStatus === 'loading' ? ' · loading…' : allStopsStatus === 'error' ? ' · failed to load' : ''}</div>}
        </details>
      )}
    </div>
  );
}
