import { describe, expect, it } from 'vitest';
import { cell, flatten, resultsCsv, RESULT_COLUMNS, toCsv } from './csv';
import type { CheckResult } from './types';

describe('csv', () => {
  it('quotes cells that need it', () => {
    expect(cell('plain')).toBe('plain');
    expect(cell('a,b')).toBe('"a,b"');
    expect(cell('say "hi"')).toBe('"say ""hi"""');
    expect(cell(null)).toBe('');
    expect(cell(0)).toBe('0');
  });

  it('writes header and rows', () => {
    expect(toCsv([{ a: 1, b: 'x,y' }], ['a', 'b'])).toBe('a,b\n1,"x,y"\n');
  });

  it('flattens a check result into the API column set', () => {
    const r: CheckResult = {
      id: 's1', asset_type: 'bus_shelter', lat: 40.85, lon: -73.79, result: 'OK', exposure: 'D',
      pressure_psf: 33.9, capacity_psf: 34.5, ratio: 0.983, capacity_is_placeholder: true,
      location: {
        category: 'D', basis: 'Whole-island D', status: 'in', d_id: 40, boroname: 'Bronx',
        dist_to_dc_line_ft: null, borderline: false, alternate_category: null,
      },
      alternate: null,
    };
    const row = flatten(r);
    expect(Object.keys(row)).toEqual([...RESULT_COLUMNS]);
    expect(row.d_id).toBe(40);
    const csv = resultsCsv([r]).split('\n');
    expect(csv[0]).toBe(RESULT_COLUMNS.join(','));
    expect(csv[1].startsWith('s1,bus_shelter,40.85,-73.79,,OK,D,in,40,Bronx,,33.9,34.5,0.983')).toBe(true);
  });
});
