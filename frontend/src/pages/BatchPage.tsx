import { useMemo, useRef, useState } from 'react';
import MapView from '../components/MapView';
import { api } from '../lib/api';
import { download, resultsCsv, SAMPLE_CSV } from '../lib/csv';
import { ft, psf } from '../lib/format';
import type { Asset, BatchResponse, Result } from '../lib/types';

const RESULTS: Result[] = ['EXCEEDS', 'VERIFY', 'OK', 'ERROR'];

export default function BatchPage({ assets }: { assets: Asset[] }) {
  const [file, setFile] = useState<File | null>(null);
  const [res, setRes] = useState<BatchResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [filter, setFilter] = useState<Result | 'ALL'>('ALL');
  const input = useRef<HTMLInputElement>(null);

  const run = async (f: File) => {
    setFile(f); setBusy(true); setErr(null); setRes(null); setFilter('ALL');
    try { setRes(await api.batch(f)); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  const rows = useMemo(() => (res?.rows ?? []).filter((r) => filter === 'ALL' || r.result === filter), [res, filter]);

  return (
    <div className="page">
      <div className="page-inner">
        <div className="batch-grid">
          <div style={{ display: 'grid', gap: 16 }}>
            <h2 className="block">Batch check</h2>
            <div
              className={`drop ${over ? 'over' : ''}`} role="button" tabIndex={0}
              onClick={() => input.current?.click()}
              onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && input.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setOver(true); }}
              onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f) run(f); }}
            >
              <strong>{busy ? 'Checking…' : file ? file.name : 'Drop a CSV here'}</strong>
              <span className="small">or click to choose a file · up to 5,000 rows</span>
              <input ref={input} type="file" accept=".csv,text/csv" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) run(f); e.target.value = ''; }} />
            </div>
            <div className="small">
              <p style={{ margin: '0 0 6px' }}>
                Columns: <code className="mono">asset_type</code> plus either <code className="mono">lat,lon</code> or <code className="mono">address</code>. <code className="mono">id</code> is optional and is echoed back.
                Addresses are geocoded (200 max per file).
              </p>
              <p style={{ margin: 0 }}>Asset types: {assets.map((a) => <code key={a.key} className="mono" style={{ marginRight: 6 }}>{a.key}</code>)}</p>
            </div>
            <div className="row">
              <button className="btn" onClick={() => download('sample_assets.csv', SAMPLE_CSV)}>Sample CSV</button>
              <button className="btn primary" disabled={!res} onClick={() => res && download('asset_check_results.csv', resultsCsv(res.rows))}>Download results</button>
            </div>
            {err && <div className="error-box">{err}</div>}
          </div>
          <div className="batch-map"><MapView points={res?.rows} fitPoints legend={false} /></div>
        </div>

        {res && (
          <>
            <div className="tiles">
              {RESULTS.map((k) => (
                <div key={k} className={`tile ${k === 'EXCEEDS' && res.summary[k] ? 'alert' : ''}`}>
                  <div className="n">{res.summary[k] ?? 0}</div>
                  <div className="k"><span className={`pill ${k}`}>{k}</span></div>
                </div>
              ))}
            </div>
            <div className="toolbar">
              <span className="label" style={{ margin: 0 }}>Show</span>
              <div className="seg">
                {(['ALL', ...RESULTS] as const).map((k) => (
                  <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)}>{k}</button>
                ))}
              </div>
            </div>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th>ID</th><th>Asset</th><th>Result</th><th>Exp.</th><th>Status</th><th>Body</th>
                    <th className="num">To D/C</th><th className="num">Demand</th><th className="num">Capacity</th><th className="num">Ratio</th><th>Action</th><th>Location / error</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr key={`${r.id}-${i}`}>
                      <td className="mono">{r.id}</td>
                      <td>{r.asset_name ?? r.asset_type}</td>
                      <td><span className={`pill ${r.result}`}>{r.result}</span></td>
                      <td>{r.exposure && <span className={`pill cat-${r.exposure}`}>{r.exposure}</span>}</td>
                      <td>{r.location && <span className={`pill st-${r.location.status}`}>{r.location.status}</span>}</td>
                      <td className="mono">{r.location?.d_id ?? ''}</td>
                      <td className="num">{r.location ? ft(r.location.dist_to_dc_line_ft) : ''}</td>
                      <td className="num">{r.pressure_psf != null ? psf(r.pressure_psf) : ''}</td>
                      <td className="num">{r.capacity_psf != null ? psf(r.capacity_psf) : ''}</td>
                      <td className="num">{r.ratio != null ? `${Math.round(r.ratio * 100)}%` : ''}</td>
                      <td className="small" title={r.action ?? ''}>{r.action ? (r.result === 'EXCEEDS' ? 'Reinforce foundation' : 'Field-verify; may need reinforcement') : ''}</td>
                      <td className="wrap">{r.error ?? r.address ?? (Number.isFinite(r.lat) ? `${r.lat?.toFixed(5)}, ${r.lon?.toFixed(5)}` : '')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
