export type Health = { service: string; status: string; runtime: string; version: string; build: string; session: string };

export function runtimeIsLocal(health: Partial<Health>) {
  return health.service === 'lcr-research-hub' && health.status === 'ok' && health.runtime === 'local' && Boolean(health.session);
}

export async function localApi<T>(health: Health, path: string, method = 'GET', body?: unknown, binary = false): Promise<T> {
  const response = await fetch('/api' + path, {
    method, cache: 'no-store',
    headers: { 'X-LCR-Session': health.session, ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'Falha na comunicação com o aplicativo local.');
  }
  return binary ? await response.blob() as T : await response.json();
}
