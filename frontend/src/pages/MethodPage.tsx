import type { Asset, Meta } from '../lib/types';

export default function MethodPage({ assets, meta }: { assets: Asset[]; meta: Meta | null }) {
  return (
    <div className="page">
      <div className="page-inner prose">
        <h2 className="block">Method</h2>

        <h3>What this tool answers</h3>
        <p>
          For a street asset at a location: which NYC Building Code wind exposure category applies (§1609.4.3), what wind
          pressure that produces on the asset, and whether it is within the asset's rated capacity.
        </p>

        <h3>Exposure categories</h3>
        <ul>
          <li><b>D: coastal.</b> Within 600 ft (or 20× structure height) inland of a shoreline the code figures mark as D, plus islands the figures mark as entirely D. Traced from Figures 1609.4.3(1)–(5).</li>
          <li><b>C: open / near shore.</b> The code default wherever B or D does not apply. The figures show C within 2,600 ft (or 20× height) of the shoreline.</li>
          <li><b>B: sheltered urban.</b> Dense built-up terrain upwind. {meta?.bc_mapped
            ? 'B/C zones are derived from distance to the shoreline, not traced from the figures: confirm C vs B against the code figure.'
            : 'B/C are not mapped yet, so C is assumed everywhere outside D (conservative).'}</li>
        </ul>

        <h3>Wind pressure</h3>
        <div className="formula">qz = 0.00256 · Kz · Kzt · Kd · Ke · V²&nbsp;&nbsp;&nbsp;p = qz · G · Cf</div>
        <p>
          V is the basic design wind speed from Table 1609.3 by risk category ({Object.entries(meta?.wind_speeds_mph ?? {}).map(([k, v]) => `${k}: ${v} mph`).join(' · ')}).
          Kz comes from ASCE 7-16 Table 26.10-1 for the asset's height and exposure. Kzt = Ke = 1. The asset's rated capacity is
          converted to the same ultimate-pressure basis, so the ratio compares like with like.
        </p>

        <h3>Results</h3>
        <ul>
          <li><span className="pill OK">OK</span> demand ≤ rated capacity.</li>
          <li><span className="pill EXCEEDS">EXCEEDS</span> demand &gt; rated capacity.</li>
          <li><span className="pill VERIFY">VERIFY</span> within 300 ft of the traced D/C line, and the outcome flips between D and C. Georeferencing error is up to a few hundred feet, so check on site.</li>
        </ul>

        <h3>Asset ratings</h3>
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Asset</th><th className="num">Height</th><th>Risk</th><th className="num">Cf</th><th>Rating</th><th className="num">Capacity</th><th>Source</th></tr></thead>
            <tbody>{assets.map((a) => (
              <tr key={a.key}>
                <td>{a.name}</td><td className="num">{a.height_ft} ft</td><td>{a.risk_category}</td><td className="num">{a.cf}</td>
                <td className="mono small">{a.rating.wind_speed_mph ? `${a.rating.wind_speed_mph} mph, Exp. ${a.rating.exposure ?? 'C'}` : `${a.rating.pressure_psf} psf ${a.rating.basis ?? 'ultimate'}`}</td>
                <td className="num">{a.rated_pressure_psf.toFixed(1)} psf</td>
                <td className="wrap small">{a.placeholder ? <span className="pill VERIFY">placeholder</span> : a.source ?? 'rated'}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="small">Ratings are edited in <code>core/assets.yaml</code>.</p>

        <h3>Data</h3>
        <ul>
          <li>Exposure D zones: {meta?.d_bodies ?? 66} bodies, EPSG:2263, rebuilt by <code>python -m pipeline zones</code>.</li>
          <li>Bus stops: MTA GTFS ({meta?.stops.gtfs_total_stops?.toLocaleString() ?? '—'} stops), point-in-polygon against D. Stop points stand in for pole locations.</li>
          <li>Code: NYC Building Code §1609.3 and §1609.4.3 (2022 BC, Chapter 16); ASCE 7-16 Ch. 26 and 29.</li>
        </ul>
        <p><b>{meta?.disclaimer}</b></p>
      </div>
    </div>
  );
}
