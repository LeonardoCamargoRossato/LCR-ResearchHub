export type QueryFilters = { startYear?: string; endYear?: string; documentType?: string; language?: string };

export function buildQueries(expression: string, filters: QueryFilters = {}) {
  const raw = expression.trim();
  const hasScopus = /TITLE-ABS-KEY\s*\(/i.test(raw);
  const hasWos = /\bTS\s*=\s*\(/i.test(raw);
  const scopus = hasScopus ? raw : 'TITLE-ABS-KEY(\n  ' + raw + '\n)';
  const wos = hasWos ? raw : 'TS=(\n  ' + raw + '\n)';
  return { scopus: appendFilters(scopus, filters), webOfScience: appendFilters(wos, filters) };
}

function appendFilters(query: string, filters: QueryFilters) {
  const parts = [
    filters.startYear ? 'PUBYEAR > ' + (Number(filters.startYear) - 1) : '',
    filters.endYear ? 'PUBYEAR < ' + (Number(filters.endYear) + 1) : '',
    filters.documentType ? 'DOCTYPE("' + filters.documentType + '")' : '',
    filters.language ? 'LANGUAGE("' + filters.language + '")' : ''
  ].filter(Boolean);
  return parts.length ? '(' + query + ') AND ' + parts.join(' AND ') : query;
}
