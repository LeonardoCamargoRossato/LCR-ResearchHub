export function buildQueries(expression: string) {
  const raw = expression.trim();
  if (!raw) return {scopus: '', webOfScience: ''};
  const generic = /^TITLE-ABS-KEY\s*\(([\s\S]*)\)$/i.exec(raw)?.[1]
    ?? /^TS\s*=\s*\(([\s\S]*)\)$/i.exec(raw)?.[1] ?? raw;
  return {
    scopus: /^TITLE-ABS-KEY\s*\(/i.test(raw) ? raw : 'TITLE-ABS-KEY(\n  ' + generic.trim() + '\n)',
    webOfScience: /^TS\s*=\s*\(/i.test(raw) ? raw : 'TS=(\n  ' + generic.trim() + '\n)',
  };
}
