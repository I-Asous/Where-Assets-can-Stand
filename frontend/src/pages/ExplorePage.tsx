import { useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api';
import { download, toCsv } from '../lib/csv';
import type { BodyStats, BoroughStats, FeatureCollection } from '../lib/types';

type StopStatus = 'in' | 'edge' | 'near';
type SortKey = keyof BodyStats;

const STOP_COLS = ['stop_id', 'stop_name', 'stop_lat', 'stop_lon', 'routes', 'status', 'd_id', 'boroname', 'dist_to_d_edge_ft'];

export default function ExplorePage() {
  const [boro, setBoro] = useState<BoroughStats[]>([]);
  const [bodies, setBodies] = useState<BodyStats[]>([]);
  const [stops, setStops] = useState<FeatureCollection | null>(null);
  const [onlyWithStops, setOnlyWithStops] = useState(true);
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'stops_in_d', desc: true });
  const [status, setStatus] = useState<StopStatus | 'all'>('all');
  const [borough, setBorough] = useState('all');
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.statsBorough(), api.statsBody(), api.stops()])
      .then(([a, b, c]) => { setBoro(a); setBodies(b); setStops(c); })
      .catch((e) => setErr((e as Error).message));
  }, []);

  const totals = useMemo(() => boro.reduce((t, b) => ({
    d_bodies: t.d_bodies + b.d_bodies, bodies_with_stops: t.bodies_with_stops + b.bodies_with_stops, stops_in_d: t.stops_in_d + b.stops_in_d,
    edge: t.edge + b.of_which_within_300ft_of_DC_line, near: t.near + b.stops_outside_within_300ft,
  }), { d_bodies: 0, bodies_with_stops: 0, stops_in_d: 0, edge: 0, near: 0 }), [boro]);

  const bodyRows = useMemo(() => {
    const r = bodies.filter((b) => !onlyWithStops || b.stops_in_d + b.stops_outside_within_300ft > 0);
    const dir = sort.desc ? -1 : 1;
    return [...r].sort((a, b) => (a[sort.key] > b[sort.key] ? dir : a[sort.key] < b[sort.key] ? -dir : 0));
  }, [bodies, onlyWithStops, sort]);

  const stopRows = useMemo(() => (stops?.features ?? [])
    .map((f) => f.properties as Record<string, string | number | null>)
    .filter((p) => (status === 'all' || p.status === status) && (borough === 'all' || p.boroname === borough)), [stops, status, borough]);

  const th = (key: SortKey, label: string, num = false) => (
    <th className={`sortable ${num ? 'num' : ''}`} onClick={() => setSort((s) => ({ key, desc: s.key === key ? !s.desc : true }))}
      aria-sort={sort.key === key ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
      {label}{sort.key === key ? (sort.desc ? ' ▼' : ' ▲') : ''}
    </th>
  );

  const exportStops = (kind: 'csv' | 'geojson') => {
    const suffix = `${status}_${borough}`.replace(/\s+/g, '_').toLowerCase();
    if (kind === 'csv') download(`stops_${suffix}.csv`, toCsv(stopRows, STOP_COLS));
    else download(`stops_${suffix}.geojson`, JSON.stringify({
      type: 'FeatureCollection',
      features: (stops?.features ?? []).filter((f) => stopRows.includes(f.properties as Record<string, string | number | null>)),
    }), 'application/geo+json');
  };

  return (
    <div className="page">
      <div className="page-inner">
        {err && <div className="error-box">{err}</div>}
        <div className="tiles">
          <div className="tile"><div className="n">{totals.d_bodies}</div><div className="k">D bodies</div></div>
          <div className="tile hot"><div className="n">{totals.stops_in_d}</div><div className="k">Bus stops in D</div></div>
          <div className="tile"><div className="n">{totals.edge}</div><div className="k">In D · ≤300 ft from line</div></div>
          <div className="tile"><div className="n">{totals.near}</div><div className="k">Outside · ≤300 ft from line</div></div>
        </div>

        <section>
          <h2 className="block">By borough</h2>
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Borough</th><th className="num">D bodies</th><th className="num">Bodies with stops</th><th className="num">Stops in D</th><th className="num">≤300 ft from line</th><th className="num">Outside, ≤300 ft</th></tr></thead>
              <tbody>{boro.map((b) => (
                <tr key={b.boroname}><td>{b.boroname}</td><td className="num">{b.d_bodies}</td><td className="num">{b.bodies_with_stops}</td><td className="num">{b.stops_in_d}</td><td className="num">{b.of_which_within_300ft_of_DC_line}</td><td className="num">{b.stops_outside_within_300ft}</td></tr>
              ))}</tbody>
              <tfoot><tr><td>Total</td><td className="num">{totals.d_bodies}</td><td className="num">{totals.bodies_with_stops}</td><td className="num">{totals.stops_in_d}</td><td className="num">{totals.edge}</td><td className="num">{totals.near}</td></tr></tfoot>
            </table>
          </div>
        </section>

        <section style={{ display: 'grid', gap: 12 }}>
          <h2 className="block">D bodies</h2>
          <label className="check"><input type="checkbox" checked={onlyWithStops} onChange={(e) => setOnlyWithStops(e.target.checked)} />Only bodies with stops in or near them</label>
          <div className="table-wrap" style={{ maxHeight: 420 }}>
            <table className="data">
              <thead><tr>{th('d_id', 'Body', true)}{th('boroname', 'Borough')}{th('acres', 'Acres', true)}{th('stops_in_d', 'Stops in D', true)}{th('of_which_within_300ft_of_DC_line', '≤300 ft', true)}{th('stops_outside_within_300ft', 'Near', true)}<th>Routes in D</th></tr></thead>
              <tbody>{bodyRows.map((b) => (
                <tr key={b.d_id}><td className="num">{b.d_id}</td><td>{b.boroname}</td><td className="num">{b.acres.toLocaleString()}</td><td className="num">{b.stops_in_d}</td><td className="num">{b.of_which_within_300ft_of_DC_line}</td><td className="num">{b.stops_outside_within_300ft}</td><td className="wrap mono small">{b.routes_in_d}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </section>

        <section style={{ display: 'grid', gap: 12 }}>
          <h2 className="block">Bus stops · {stopRows.length}</h2>
          <div className="toolbar">
            <div className="seg">
              {(['all', 'in', 'edge', 'near'] as const).map((s) => <button key={s} aria-pressed={status === s} onClick={() => setStatus(s)}>{s}</button>)}
            </div>
            <select className="select" style={{ width: 200 }} value={borough} onChange={(e) => setBorough(e.target.value)} aria-label="Borough">
              <option value="all">All boroughs</option>
              {boro.map((b) => <option key={b.boroname}>{b.boroname}</option>)}
            </select>
            <span style={{ marginLeft: 'auto' }} className="row">
              <button className="btn" onClick={() => exportStops('csv')}>Export CSV</button>
              <button className="btn" onClick={() => exportStops('geojson')}>Export GeoJSON</button>
            </span>
          </div>
          <div className="table-wrap" style={{ maxHeight: 480 }}>
            <table className="data">
              <thead><tr><th>Stop</th><th>Name</th><th>Status</th><th className="num">Body</th><th>Borough</th><th className="num">To D/C</th><th>Routes</th></tr></thead>
              <tbody>{stopRows.map((p) => (
                <tr key={String(p.stop_id)}>
                  <td className="mono">{p.stop_id}</td><td>{p.stop_name}</td>
                  <td><span className={`pill st-${p.status}`}>{p.status}</span></td>
                  <td className="num">{p.d_id}</td><td>{p.boroname}</td>
                  <td className="num">{p.dist_to_d_edge_ft == null ? 'island' : `${Math.round(Number(p.dist_to_d_edge_ft))} ft`}</td>
                  <td className="wrap mono small">{p.routes}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
}
