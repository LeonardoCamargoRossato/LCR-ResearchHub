export const API_BASE = '';

export async function apiHealth() {
  const response = await fetch(API_BASE + '/api/health');
  if (!response.ok) throw new Error('Backend indisponível');
  return response.json();
}
export async function configureProvider(provider: string, payload: unknown) {
  const response = await fetch(API_BASE + '/api/connections/' + provider + '/configure', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  if (!response.ok) throw new Error((await response.json()).detail || 'Falha ao configurar conexão');
  return response.json();
}
export async function validateProvider(provider: string) {
  const response = await fetch(API_BASE + '/api/connections/' + provider + '/validate', {method:'POST'});
  if (!response.ok) throw new Error((await response.json()).detail || 'Falha ao validar conexão');
  return response.json();
}
export async function createResearch(payload: unknown) {
  const response = await fetch(API_BASE + '/api/research', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  if (!response.ok) throw new Error('Falha ao criar pesquisa');
  return response.json();
}
export async function runResearch(id: string) {
  const response = await fetch(API_BASE + '/api/research/' + id + '/run', {method:'POST'});
  if (!response.ok) throw new Error((await response.json()).detail || 'Falha ao executar pesquisa');
  return response.json();
}
export async function selectFolder() {
  const response = await fetch(API_BASE + '/api/storage/select-folder', {method:'POST'});
  if (!response.ok) throw new Error((await response.json()).detail || 'Seletor de pastas indisponível');
  return response.json();
}
