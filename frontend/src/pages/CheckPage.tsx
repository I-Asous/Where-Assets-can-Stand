import { useCallback, useEffect, useState } from 'react';
import AddressSearch from '../components/AddressSearch';
import MapView, { DEFAULT_LAYERS, type LayerState } from '../components/MapView';
import ResultCard from '../components/ResultCard';
import { api } from '../lib/api';
import type { Asset, CheckResult, Meta } from '../lib/types';

export default function CheckPage({ assets, meta }: { assets: Asset[]; meta: Meta | null }) {
  const [assetType, setAssetType] = useState('');
  const [point, setPoint] = useState<{ lon: number; lat: number } | null>(null);
  const [focus, setFocus] = useState<{ lon: number; lat: number } | null>(null);
  const [result, setResult] = useState<CheckResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [layers, setLayers] = useState<LayerState>(DEFAULT_LAYERS);

  useEffect(() => { if (!assetType && assets.length) setAssetType(assets[0].key); }, [assets, assetType]);

  const run = useCallback(async (lon: number, lat: number, type: string) => {
    if (!type) return;
    setBusy(true);
    try {
      setResult(await api.check(type, lat, lon));
    } catch (e) {
      setResult({ asset_type: type, lat, lon, result: 'ERROR', error: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => { if (point) run(point.lon, point.lat, assetType); }, [point, assetType, run]);

  const toggle = (k: 'zones' | 'dcLine' | 'bc' | 'buildings') => setLayers((l) => ({ ...l, [k]: !l[k] }));
  const toggleStop = (s: 'in' | 'edge' | 'near') =>
    setLayers((l) => ({ ...l, stops: l.stops.includes(s) ? l.stops.filter((x) => x !== s) : [...l.stops, s] }));

  return (
    <div className="split">
      <aside className="panel">
        <section>
          <label className="label" htmlFor="asset"><span className="num">1</span>Asset type</label>
          <select id="asset" className="select" value={assetType} onChange={(e) => setAssetType(e.target.value)}>
            {assets.map((a) => <option key={a.key} value={a.key}>{a.name}{a.placeholder ? ' (placeholder rating)' : ''}</option>)}
          </select>
        </section>

        <section>
          <span className="label"><span className="num">2</span>Location</span>
          <AddressSearch onPick={(h) => { setPoint({ lon: h.lon, lat: h.lat }); setFocus({ lon: h.lon, lat: h.lat }); }} />
          <p className="small muted" style={{ margin: '8px 0 0' }}>…or click anywhere on the map.</p>
        </section>

        <section>
          <span className="label"><span className="num">3</span>Result {busy && <span className="muted">· checking…</span>}</span>
          {result ? <ResultCard r={result} /> : <div className="empty">Pick a location to check</div>}
        </section>

        <section>
          <span className="label">Layers</span>
          <div className="checks">
            <label className="check"><input type="checkbox" checked={layers.zones} onChange={() => toggle('zones')} />Exposure D zones</label>
            <label className="check"><input type="checkbox" checked={layers.dcLine} onChange={() => toggle('dcLine')} />Inland D/C line</label>
            {meta?.bc_mapped && <label className="check"><input type="checkbox" checked={layers.bc} onChange={() => toggle('bc')} />Exposure C / B (derived)</label>}
            {meta?.buildings_available && <label className="check"><input type="checkbox" checked={layers.buildings} onChange={() => toggle('buildings')} />Buildings by exposure (zoom in)</label>}
            <label className="check"><input type="checkbox" checked={layers.stops.includes('in')} onChange={() => toggleStop('in')} /><span className="swatch round" style={{ background: 'var(--st-in)' }} />Bus stops in D</label>
            <label className="check"><input type="checkbox" checked={layers.stops.includes('edge')} onChange={() => toggleStop('edge')} /><span className="swatch round" style={{ background: 'var(--st-edge)' }} />Bus stops at D edge</label>
            <label className="check"><input type="checkbox" checked={layers.stops.includes('near')} onChange={() => toggleStop('near')} /><span className="swatch round" style={{ background: 'var(--st-near)' }} />Bus stops near D</label>
          </div>
        </section>
      </aside>
      <MapView
        layers={layers}
        marker={point ? [point.lon, point.lat] : null}
        focus={focus}
        onMapClick={(lon, lat) => setPoint({ lon, lat })}
        hint={point ? undefined : 'Click the map to check a location'}
      />
    </div>
  );
}
