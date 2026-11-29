import { describe, expect, it } from 'vitest';
import { buildQueries } from './queryBuilder';
import { runtimeIsLocal } from './localApi';

describe('scientific equations and runtime', () => {
  it('creates distinct suggestions and keeps native wrappers', () => {
    expect(buildQueries('')).toEqual({ scopus: '', webOfScience: '' });
    expect(buildQueries('TITLE-ABS-KEY("science")').scopus).toBe('TITLE-ABS-KEY("science")');
    expect(buildQueries('TS=("science")').webOfScience).toBe('TS=("science")');
    expect(buildQueries('TS=("science")').scopus).toBe('TITLE-ABS-KEY(\n  "science"\n)');
  });
  it('requires an identified healthy local backend and session', () => {
    expect(runtimeIsLocal({ status: 'ok', runtime: 'local' })).toBe(false);
    expect(runtimeIsLocal({ service: 'lcr-research-hub', status: 'ok', runtime: 'local', session: 'fixture' })).toBe(true);
  });
});
