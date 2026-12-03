import { CATEGORY_TEXT, RESULT_TEXT, STATUS_TEXT, ft, psf } from '../lib/format';
import type { CheckResult } from '../lib/types';

export default function ResultCard({ r }: { r: CheckResult }) {
  if (r.result === 'ERROR' || !r.location || r.exposure == null) {
    return (
      <div className="card">
        <div className="verdict ERROR">Could not check</div>
        <p style={{ margin: 0, padding: 12 }}>{r.error}</p>
      </div>
    );
  }
  const loc = r.location;
  const cap = r.capacity_psf ?? 0;
  const demand = r.pressure_psf ?? 0;
  const scale = Math.max(cap, demand, r.alternate?.pressure_psf ?? 0) * 1.15 || 1;

  return (
    <article className="card" aria-live="polite">
      <div className="result-head">
        <div className={`cat-letter ${r.exposure}`} aria-label={`Exposure ${r.exposure}`}>{r.exposure}</div>
        <div className="cat-meta">
          <span className="k">Exposure category</span>
          <span className="v">{CATEGORY_TEXT[r.exposure]}</span>
          <span className="small">{STATUS_TEXT[loc.status]}</span>
        </div>
      </div>

      <div className={`verdict ${r.result}`}>
        <span>{RESULT_TEXT[r.result]}</span>
        <span className="ratio">{r.ratio != null ? `${Math.round(r.ratio * 100)}%` : ''}</span>
      </div>

      <div className="bar" role="img" aria-label={`Design pressure ${demand} psf versus rated capacity ${cap} psf`}>
        <div className={`fill ${demand > cap ? 'over' : ''}`} style={{ width: `${(demand / scale) * 100}%` }} />
        <div className="cap" style={{ left: `calc(${(cap / scale) * 100}% - 2px)` }} title="Rated capacity" />
      </div>
      <div className="bar-legend">
        <span>DEMAND {psf(demand)}</span>
        <span>CAPACITY {psf(cap)}</span>
      </div>

      <dl className="kv">
        <dt>Asset</dt><dd>{r.asset_name} · {r.height_ft} ft</dd>
        <dt>Wind speed</dt><dd>{r.wind_speed_mph} mph (Risk {r.risk_category})</dd>
        <dt>Kz</dt><dd>{r.kz}</dd>
        <dt>Basis</dt><dd style={{ fontFamily: 'var(--sans)' }}>{loc.basis}</dd>
        <dt>D body</dt><dd>{loc.d_id != null ? `#${loc.d_id} · ${loc.boroname}` : '—'}</dd>
        <dt>To D/C line</dt><dd>{loc.dist_to_dc_line_ft != null ? ft(loc.dist_to_dc_line_ft) : loc.d_id != null ? 'Whole-island D' : '—'}</dd>
        {r.alternate && (<><dt>If {r.alternate.exposure}</dt><dd>{psf(r.alternate.pressure_psf)} · {Math.round(r.alternate.ratio * 100)}% of capacity</dd></>)}
        <dt>Point</dt><dd>{r.lat.toFixed(5)}, {r.lon.toFixed(5)}</dd>
      </dl>

      {r.action && (
        <p className="flag action">
          <b>{r.result === 'EXCEEDS' ? 'Required action.' : 'If confirmed as D on site.'}</b> {r.action}
        </p>
      )}
      {r.source && <p className="flag"><b>Rating source.</b> {r.source}</p>}
      {loc.borderline && (
        <p className="flag"><b>Borderline.</b> Within 300 ft of the traced D/C line, inside the georeferencing error. Verify on site.</p>
      )}
      {r.capacity_is_placeholder && (
        <p className="flag"><b>Placeholder capacity.</b> This asset's rating is an illustrative default, not a DOT or manufacturer rating.</p>
      )}
    </article>
  );
}
