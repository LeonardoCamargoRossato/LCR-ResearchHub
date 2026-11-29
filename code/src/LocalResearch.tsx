import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { localApi, type Health } from './lib/localApi';
import type { ResearchDraft, SourceKey } from './types/research';

const names = { scopus: 'Scopus', wos: 'Web of Science' };
const fileNames = { scopus: 'Scopus', wos: 'WebOfScience' };
type Connection = { configured: boolean; state: string; institution: string; mode: string; remembered: boolean; allow_enrichment?: boolean; message?: string };
type Connections = Record<SourceKey, Connection>;
type Progress = { state: string; found: number | null; requested: number | null; target?: number; quota?: Record<string, string>; recovered: number;
  exported: number; query: string; collection: string; limitations: string[]; unavailable?: string[]; startedAt?: string; finishedAt?: string };
export type Run = ResearchDraft & { progress: Partial<Record<SourceKey, Progress>>; exports: ExportFile[] };
type ExportFile = { id: string; name: string; path: string; available?: boolean };
type Folder = { id: string; path: string };

const errorText = (error: unknown) => error instanceof Error ? error.message : 'Operação indisponível.';

export function Settings({ health, back }: {health: Health; back: () => void}) {
  const [data, setData] = useState<Connections>();
  const [error, setError] = useState('');
  useEffect(() => {
    localApi<Connections>(health, '/connections').then(setData).catch(e => setError(errorText(e)));
  }, [health]);
  return <section className="panel"><h2>Configurações de acesso</h2>
    <p>O login CAFe dá acesso ao portal institucional. Gere uma chave no portal da API e confirme com sua biblioteca a licença, a rede ou VPN autorizada e a necessidade de token institucional.</p>
    {error && <p role="alert">{error}</p>}
    {data && <div className="query-grid">{(['scopus','wos'] as const).map(provider =>
      <ProviderSettings key={provider} initial={data[provider]} provider={provider} health={health}/>)}</div>}
    <button className="secondary" onClick={back}>Voltar à pesquisa</button>
  </section>;
}

function ProviderSettings({health, provider, initial}: {health: Health; provider: SourceKey; initial: Connection}) {
  const [connection, setConnection] = useState(initial);
  const [institution, setInstitution] = useState(initial.institution);
  const [mode, setMode] = useState(initial.mode);
  const [remember, setRemember] = useState(initial.remembered);
  const [enrich, setEnrich] = useState(initial.allow_enrichment || false);
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const path = '/connections/' + provider;

  async function action(kind: string, form?: HTMLFormElement) {
    setBusy(kind);
    setNotice('');
    try {
      const values = form ? new FormData(form) : null;
      const key = String(values?.get('api_key') || '').trim();
      if (key) {
        const result = await localApi<Connection & {memory_only: boolean}>(health, path + '/configure', 'POST', {
          api_key: key, token: String(values?.get('token') || '').trim() || null,
          institution, mode, remember, allow_enrichment: enrich,
        });
        setConnection(result);
        form?.reset();
        if (result.memory_only) setNotice('Chaveiro seguro indisponível. Credenciais mantidas em memória.');
      } else if (kind === 'Salvando') {
        throw new Error('Informe a chave para salvar o perfil.');
      }
      if (kind === 'Validando conexão') setConnection(await localApi(health, path + '/validate', 'POST'));
      if (kind === 'Removendo') setConnection(await localApi(health, path, 'DELETE'));
    } catch (error) {
      setNotice(errorText(error));
    } finally {
      setBusy('');
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    void action(button?.value || 'Salvando', event.currentTarget);
  }

  return <form onSubmit={submit} className="provider-panel" autoComplete="off">
    <h3>{names[provider]}</h3>
    <p role="status">{busy || connection.state}{!busy && connection.message && ' · ' + connection.message}</p>
    <label>Instituição<select value={institution} onChange={e => setInstitution(e.target.value)}>
      <option value="UFRGS">Universidade Federal do Rio Grande do Sul — UFRGS</option>
      <option value="ITA">Instituto Tecnológico de Aeronáutica — ITA</option>
      <option value="outro">Outro acesso autorizado</option>
    </select></label>
    <label>API Key<input name="api_key" type="password" autoComplete="new-password" maxLength={4096}/></label>
    {provider === 'scopus' ? <>
      <label>Institutional Token, quando aplicável<input name="token" type="password" autoComplete="new-password" maxLength={4096}/></label>
      <label className="check"><input type="checkbox" checked={enrich} onChange={e => setEnrich(e.target.checked)}/> Minha licença autoriza recuperação e retenção de resumos e referências pelo Abstract Retrieval.</label>
    </> : <label>Modalidade<select value={mode} onChange={e => setMode(e.target.value)}>
      <option value="starter">Web of Science Starter API</option><option value="expanded">Web of Science Expanded API</option>
    </select></label>}
    {provider === 'wos' && mode === 'expanded' && <label className="check"><input type="checkbox" checked={enrich}
      onChange={e => setEnrich(e.target.checked)}/> Minha licença autoriza recuperação e retenção de referências pelo Expanded.</label>}
    <label className="check"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)}/> Lembrar credenciais neste computador</label>
    <div className="actions">
      <a href={provider === 'scopus' ? 'https://dev.elsevier.com/' : 'https://developer.clarivate.com/'} target="_blank" rel="noreferrer">Obter API Key</a>
      <a href="https://www.periodicos.capes.gov.br/" target="_blank" rel="noreferrer">Acessar Portal CAPES</a>
    </div>
    <div className="actions">
      <button className="primary" value="Validando conexão" disabled={!!busy}>Testar conexão</button>
      <button className="secondary" value="Salvando" disabled={!!busy}>Salvar credenciais</button>
      <button className="secondary" type="button" disabled={!!busy || !connection.configured} onClick={() => void action('Removendo')}>Remover credenciais</button>
    </div>
    {notice && <p role="alert">{notice}</p>}
  </form>;
}

export function Execution({ health, draft, runId, setRunId, configure, duplicate, newResearch }: {
  health: Health; draft: ResearchDraft; runId: string | null; setRunId: (id: string) => void;
  configure: () => void; duplicate: () => void; newResearch: () => void;
}) {
  const [connection, setConnection] = useState<Connections>();
  const [run, setRun] = useState<Run>();
  const [files, setFiles] = useState<ExportFile[]>([]);
  const [folder, setFolder] = useState<Folder>();
  const [mode, setMode] = useState<NonNullable<ResearchDraft['mode']>>(draft.mode || 'test');
  const [limit, setLimit] = useState(draft.limit || 10);
  const [authorized, setAuthorized] = useState(false);
  const [subfolder, setSubfolder] = useState(true);
  const [remember, setRemember] = useState(false);
  const [csv, setCsv] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [clock, setClock] = useState(Date.now());
  const path = '/research/' + runId;

  useEffect(() => {
    localApi<Connections>(health, '/connections').then(setConnection).catch(e => setError(errorText(e)));
    localApi<Partial<Folder>>(health, '/storage/remembered-folder').then(result => {
      if (result.id && result.path) setFolder({id: result.id, path: result.path});
    }).catch(() => {});
  }, [health]);

  useEffect(() => {
    if (!runId) return;
    let alive = true;
    let timer: number | undefined;
    async function poll() {
      try {
        const current = await localApi<Run>(health, path + '/progress');
        if (!alive) return;
        setRun(current);
        setClock(Date.now());
        if (current.status === 'executando') timer = window.setTimeout(poll, 900);
        else {
          const exports = await localApi<ExportFile[]>(health, path + '/exports');
          if (alive) setFiles(exports);
        }
      } catch (e) {
        if (alive) setError(errorText(e));
      }
    }
    void poll();
    return () => { alive = false; window.clearTimeout(timer); };
  }, [health, path, runId]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await action(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }

  async function start() {
    const item = await localApi<Run>(health, '/research', 'POST', {
      ...draft, name: draft.name.trim(), question: draft.question.trim(), mode, limit, authorize_retention: authorized,
    });
    await localApi(health, '/research/' + item.id + '/run', 'POST');
    setRunId(item.id);
  }

  async function download(provider: SourceKey, format: string) {
    const file = await localApi<Blob>(health, path + '/download/' + provider + '/' + format, 'GET', undefined, true);
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = fileNames[provider] + '.' + format;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 30000);
    setRun(await localApi<Run>(health, path));
  }

  const complete = run && !['executando', 'preparada'].includes(run.status);
  const missing = draft.sources.some(provider => !connection?.[provider].configured);
  const hasResults = complete && Object.values(run.progress).some(p => p && (p.recovered > 0 || p.state === 'Concluída'));
  const firstFile = files.find(f => f.available);
  return <>
    <h2>{run ? 'Pesquisa ' + run.status : 'Executar pesquisa'}</h2>
    <p><strong>{draft.name || 'Pesquisa sem nome'}</strong> · Revisão cienciométrica</p><p>{draft.question}</p>
    {error && <p role="alert">{error}</p>}
    {!runId && <>
      <label>Modo de execução<select value={mode} onChange={e => setMode(e.target.value as typeof mode)}>
        <option value="test">Teste de integração — 10 registros por base</option>
        <option value="custom">Pesquisa personalizada</option>
        <option value="full">Pesquisa completa — dentro dos limites autorizados</option>
      </select></label>
      {mode === 'custom' && <label>Limite por base<input type="number" min={1} max={100000} value={limit || ''} onChange={e => setLimit(Number(e.target.value))}/></label>}
      {draft.sources.map(p => <div key={p}><h3>{names[p]} · {connection?.[p].state || 'Consultando perfil'}</h3>
        <pre>{mode === 'test' ? (p === 'scopus' ? 'TITLE-ABS-KEY("naturalistic decision making")' : 'TS=("naturalistic decision making")') :
          (p === 'scopus' ? draft.scopusQuery : draft.webOfScienceQuery)}</pre></div>)}
      <label className="check"><input type="checkbox" checked={authorized} onChange={e => setAuthorized(e.target.checked)}/> Confirmo que meu acesso autoriza esta coleta, a retenção temporária dos registros e a exportação dos campos retornados.</label>
      <div className="actions">
        {missing && <button className="secondary" onClick={configure}>Configurar acesso</button>}
        <button className="primary" disabled={busy || missing || !authorized || !draft.name.trim() || !draft.question.trim() || (mode === 'custom' && (limit < 1 || limit > 100000))}
          onClick={() => void perform(start)}>Executar pesquisa</button>
        {(!draft.name.trim() || !draft.question.trim()) && <span>Preencha o nome e a pergunta central na etapa Identificação.</span>}
      </div>
    </>}
    {run && run.sources.map(provider => {
      const p = run.progress[provider];
      if (!p) return null;
      const elapsed = p.startedAt ? Math.max(0, Math.floor(((p.finishedAt ? Date.parse(p.finishedAt) : clock) - Date.parse(p.startedAt)) / 1000)) : 0;
      const workbook = [...files].reverse().find(f => f.name === fileNames[provider] + '.xlsx' && f.available);
      return <article key={provider} className="provider-panel">
        <h3>{names[provider]}</h3><p role="status">{p.state} · {elapsed} s · {p.collection}</p>
        <pre>{p.query}</pre>
        <p>Encontrados {p.found ?? '—'} · Solicitados {p.requested ?? '—'} · Recuperados {p.recovered} · Restantes {p.target == null ? '—' : Math.max(0, p.target - p.recovered)} · Exportados {p.exported}</p>
        {p.quota && Object.keys(p.quota).length > 0 && <details><summary>Quota informada pelo provedor</summary>
          <ul>{Object.entries(p.quota).map(([key, value]) => <li key={key}>{key} {value}</li>)}</ul></details>}
        {p.limitations.map((message, index) => <p key={index}>{message}</p>)}
        {!!p.unavailable?.length && <details><summary>Campos indisponíveis</summary>{p.unavailable.join(', ')}</details>}
        {complete && (p.recovered > 0 || p.state === 'Concluída' || workbook) && <div className="actions">
          {workbook && <button className="secondary" disabled={busy} onClick={() => void perform(async () => { await localApi(health, path + '/open-file', 'POST', {file_id: workbook.id}); })}>Abrir planilha</button>}
          {['xlsx','csv'].map(format => <button key={format} className="secondary" disabled={busy} onClick={() => void perform(() => download(provider, format))}>Baixar {format.toUpperCase()}</button>)}
        </div>}
      </article>;
    })}
    {run?.status === 'executando' && <button className="secondary" disabled={busy} onClick={() => void perform(async () => { await localApi(health, path + '/cancel', 'POST'); })}>Cancelar coleta</button>}
    {hasResults && <>
      <h3>Onde você deseja salvar os resultados da pesquisa?</h3>
      <button className="secondary" disabled={busy} onClick={() => void perform(async () => {
        const selection = await localApi<Partial<Folder>>(health, '/storage/select-folder', 'POST');
        if (selection.id && selection.path) setFolder({id: selection.id, path: selection.path});
      })}>{firstFile ? 'Salvar cópia em outro local' : 'Escolher pasta'}</button>
      {folder && <><p>{folder.path}</p>
        <label className="check"><input type="checkbox" checked={subfolder} onChange={e => setSubfolder(e.target.checked)}/> Criar subpasta para esta pesquisa</label>
        <label className="check"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)}/> Lembrar este local para futuras pesquisas</label>
        <label className="check"><input type="checkbox" checked={csv} onChange={e => setCsv(e.target.checked)}/> Incluir arquivos CSV</label>
        <button className="primary" disabled={busy} onClick={() => void perform(async () => {
          setRun(await localApi<Run>(health, path + '/export', 'POST', { folder_id: folder.id, subfolder, remember, csv }));
          setFiles(await localApi<ExportFile[]>(health, path + '/exports'));
        })}>Salvar resultados</button></>}
    </>}
    {files.map(file => <p key={file.id}>{file.path}{!file.available && ' · Arquivo movido ou indisponível'}</p>)}
    <div className="actions">
      {firstFile && <button className="secondary" disabled={busy} onClick={() => void perform(async () => { await localApi(health, path + '/open-folder', 'POST', {file_id: firstFile.id}); })}>Abrir pasta dos resultados</button>}
      {complete && <><button className="secondary" onClick={duplicate}>Nova pesquisa com estas equações</button><button className="secondary" onClick={newResearch}>Nova pesquisa</button></>}
    </div>
  </>;
}
