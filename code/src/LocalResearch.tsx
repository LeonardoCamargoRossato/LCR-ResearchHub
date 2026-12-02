import { useLanguage } from './lib/i18n';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { localApi, type Health } from './lib/localApi';
import type { ResearchDraft, ScientificProvider, SourceKey } from './types/research';

type Connection = { configured: boolean; state: string; institution: string; mode: string; remembered: boolean; allow_enrichment?: boolean; scopus_full?: boolean; message?: string; reasons?: string[]; tested_at?: string; credential_storage?: string; authentication_verified?: boolean };
type Connections = Record<SourceKey, Connection>;
type Progress = { state: string; found: number | null; found_estimated?: boolean; requested: number | null; target?: number; quota?: Record<string, string>; recovered: number;
  exported: number; saved?: number; last_http?: number; requests?: number; next_eligible_at?: string;
  requires_intervention?: boolean; acquisition?: Record<string, number>; query: string; collection: string; limitations: string[]; unavailable?: string[]; startedAt?: string; finishedAt?: string };
export type Run = ResearchDraft & { progress: Partial<Record<SourceKey, Progress>>; exports: ExportFile[]; artifacts?: string[]; storage_error?: string; startedAt?: string; finishedAt?: string; version?: string; round?: number };
type ExportFile = { id: string; name: string; path: string; available?: boolean };
type Folder = { id: string; path: string };
type Scope = { project_id?: string; question_id?: string };
type Label = { id: string; name: string };

const errorText = (error: unknown) => error instanceof Error ? error.message : 'Operação indisponível.';

export function Settings({ health, back, providers }: {health: Health; back: () => void; providers: ScientificProvider[]}) {
  const {t} = useLanguage();
  const [data, setData] = useState<Connections>();
  const [error, setError] = useState('');
  const [validating, setValidating] = useState(false);
  const [rememberImport, setRememberImport] = useState(false);
  const [importResult, setImportResult] = useState('');
  useEffect(() => {
    localApi<Connections>(health, '/connections').then(setData).catch(e => setError(errorText(e)));
  }, [health]);
  return <section className="panel"><h2>{t("Credenciais das APIs")}</h2>
    <p>{t("O login CAFe dá acesso ao portal institucional. Gere uma chave no portal da API e confirme com sua biblioteca a licença, a rede ou VPN autorizada e a necessidade de token institucional.")}</p>
    {error && <p role="alert">{t(error)}</p>}
    <details><summary>{t("Importar chaves do terminal")}</summary>
      <label className="check"><input type="checkbox" checked={rememberImport} onChange={e=>setRememberImport(e.target.checked)}/>
        {t("Lembrar credenciais neste computador")}</label>
      <button className="secondary" onClick={async ()=>{
        try {
          const result = await localApi<{imported:string[]}>(health, '/credentials/import-environment', 'POST', {remember:rememberImport});
          setImportResult(result.imported.join(', ') || 'Nenhuma credencial nova encontrada.');
          setData(await localApi(health, '/connections'));
        } catch (error) { setError(errorText(error)); }
      }}>{t("Importar variáveis de ambiente")}</button>
      {importResult && <p role="status">{t(importResult)}</p>}
    </details>
    <button className="primary" disabled={validating || !providers.length} onClick={async () => {
      setValidating(true);
      setError('');
      try {
        setData(await localApi(health, '/connections/batch', 'POST', {providers: providers.filter(p=>p.implementation !== 'planned').map(p => p.id), refresh: true}));
      } catch (error) { setError(errorText(error)); }
      finally { setValidating(false); }
    }}>{t(validating ? 'Validando conexões…' : 'Validar todas as conexões')}</button>
    {data && <div className="query-grid">{providers.filter(provider => data[provider.id]).map(provider =>
      <ProviderSettings key={provider.id} initial={data[provider.id]} provider={provider.id} info={provider} health={health}/>)}</div>}
    <button className="secondary" onClick={back}>{t("Voltar à pesquisa")}</button>
  </section>;
}

function ProviderSettings({health, provider, initial, info}: {health: Health; provider: SourceKey; initial: Connection; info: ScientificProvider}) {
  const {t} = useLanguage();
  const [connection, setConnection] = useState(initial);
  const [institution, setInstitution] = useState(initial.institution);
  const [mode, setMode] = useState(initial.mode);
  const [remember, setRemember] = useState(initial.remembered);
  const [full, setFull] = useState(initial.scopus_full || false);
  const [enrich, setEnrich] = useState(initial.allow_enrichment || false);
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const path = '/connections/' + provider;
  useEffect(() => setConnection(initial), [initial]);

  async function action(kind: string, form?: HTMLFormElement) {
    setBusy(kind);
    setNotice('');
    try {
      const values = form ? new FormData(form) : null;
      const key = String(values?.get('api_key') || '').trim();
      if (key) {
        const result = await localApi<Connection & {memory_only: boolean}>(health, path + '/configure', 'POST', {
          api_key: key, token: String(values?.get('token') || '').trim() || null,
          institution, mode, remember, allow_enrichment: enrich, scopus_full: full && enrich,
        });
        setConnection(result);
        form?.reset();
        if (result.memory_only) setNotice('Chaveiro seguro indisponível. Credenciais mantidas em memória.');
      } else if (kind === 'Salvando') {
        throw new Error('Informe a chave para salvar o perfil.');
      }
      if (kind === 'Validando conexão') setConnection(await localApi(health, path + '/validate?refresh=true', 'POST'));
      if (kind === 'Removendo') setConnection(await localApi(health, path, 'DELETE'));
    } catch (error) {
      const message = errorText(error);
      if (kind === 'Validando conexão') {
        setConnection(current => ({ ...current, state: 'Falha na validação', reasons: [], message }));
      } else {
        setNotice(message);
      }
    } finally {
      setBusy('');
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    void action(button?.value || 'Salvando', event.currentTarget);
  }

  const outcome = connection.state === 'Conectado' ? 'success' :
    connection.state === 'Conectado com limitações' ? 'limited' : undefined;
  const reasons = connection.reasons?.length ? connection.reasons :
    outcome === 'limited' ? [connection.message || 'Campos dependem da licença e do plano da API.'] : [];
  return <form onSubmit={submit} className="provider-panel" data-outcome={busy ? undefined : outcome} autoComplete="off">
    <h3>{info.name}</h3>
    <p>{t("Credenciais configuradas")}: {t(connection.configured && info.authentication !== 'none' ? "Sim" : info.authentication === 'none' ? "Dispensadas" : "Não")}</p>
    {connection.tested_at && <p>{t("Último teste")}: {new Date(connection.tested_at).toLocaleString()}</p>}
    {connection.authentication_verified && <p>{t("Autenticação verificada")}</p>}
    {connection.credential_storage && <p>{t(connection.credential_storage === 'file' ? "Arquivo local protegido" : "Chaveiro seguro")}</p>}
    {info.authentication_note && <p>{t(info.authentication_note)}</p>}
    <div role="status">
      <strong>{t(busy || connection.state)}</strong>
      {!busy && reasons.length > 0 && <ul>{reasons.map(reason => <li key={reason}>{t(reason)}</li>)}</ul>}
      {!busy && !reasons.length && connection.message && <p>{t(connection.message)}</p>}
    </div>
    {info.authentication !== 'none' && <>
    <label>{t("Instituição")}<select value={institution} onChange={e => setInstitution(e.target.value)}>
      <option value="UFRGS">{t("Universidade Federal do Rio Grande do Sul — UFRGS")}</option>
      <option value="ITA">{t("Instituto Tecnológico de Aeronáutica — ITA")}</option>
      <option value="outro">{t("Outro acesso autorizado")}</option>
    </select></label>
    <label>{t("Chave de API")}<input name="api_key" type="password" autoComplete="new-password" maxLength={4096}/></label>
    {provider === 'scopus' ? <>
      <label>{t("Institutional Token, quando aplicável")}<input name="token" type="password" autoComplete="new-password" maxLength={4096}/></label>
      <label className="check"><input type="checkbox" checked={enrich} onChange={e => setEnrich(e.target.checked)}/> {t("Minha licença autoriza recuperação e retenção de resumos e referências pelo Abstract Retrieval.")}</label>
      {enrich && <label className="check"><input type="checkbox" checked={full} onChange={e => setFull(e.target.checked)}/>
        {t("Minha licença também autoriza a visão FULL do Scopus.")}</label>}
    </> : provider === 'wos' && <label>{t("Modalidade")}<select value={mode} onChange={e => setMode(e.target.value)}>
      <option value="starter">Web of Science Starter API</option><option value="expanded">Web of Science Expanded API</option>
    </select></label>}
    {provider === 'wos' && mode === 'expanded' && <label className="check"><input type="checkbox" checked={enrich}
      onChange={e => setEnrich(e.target.checked)}/> {t("Minha licença autoriza recuperação e retenção de referências pelo Expanded.")}</label>}
    <label className="check"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)}/> {t("Lembrar credenciais neste computador")}</label>
    <div className="actions">
      {provider === 'openalex' && <a href="https://openalex.org/settings/api" target="_blank" rel="noreferrer">{t("Gerenciar chave OpenAlex")}</a>}
      <a href={info.documentation} target="_blank" rel="noreferrer">{t("Obter API Key")}</a>
      <a href="https://www.periodicos.capes.gov.br/" target="_blank" rel="noreferrer">{t("Acessar Portal CAPES")}</a>
    </div>
    </>}
    <div className="actions">
      <button className="primary" value="Validando conexão" disabled={!!busy}>{t("Testar conexão")}</button>
      {info.authentication !== 'none' && <><button className="secondary" value="Salvando" disabled={!!busy}>{t("Salvar credenciais")}</button>
      <button className="secondary" type="button" disabled={!!busy || !connection.configured} onClick={() => void action('Removendo')}>{t("Remover credenciais")}</button></>}
    </div>
    {notice && <p role="alert">{t(notice)}</p>}
  </form>;
}

function ProjectSelection({health, scope, setScope, question}: {
  health: Health; scope: Scope; setScope: (scope: Scope) => void; question: string;
}) {
  const {t} = useLanguage();
  const [projects, setProjects] = useState<Label[]>([]);
  const [questions, setQuestions] = useState<Label[]>([]);
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const path = '/projects/' + scope.project_id + '/questions';

  useEffect(() => {
    localApi<Label[]>(health, '/projects').then(setProjects).catch(e => setError(errorText(e)));
  }, [health]);
  useEffect(() => {
    if (!scope.project_id) return;
    let active = true;
    localApi<Label[]>(health, path).then(items => { if (active) setQuestions(items); })
      .catch(e => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [health, path, scope.project_id]);

  async function create(project: boolean) {
    setError('');
    setBusy(true);
    try {
      const item = await localApi<Label>(health, project ? '/projects' : path, 'POST',
        {name: (project ? name : question).trim()});
      if (project) {
        setProjects(items => [...items, item]);
        setQuestions([]);
        setScope({project_id: item.id});
        setName('');
      } else {
        setQuestions(items => [...items, item]);
        setScope({...scope, question_id: item.id});
      }
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }

  return <details open={scope.project_id ? true : undefined}>
    <summary>{t("Organizar por projeto e pergunta")}</summary>
    {error && <p role="alert">{t(error)}</p>}
    <label>{t("Projeto")}<select value={scope.project_id || ''} disabled={busy} onChange={e => {
      setQuestions([]);
      setScope({project_id: e.target.value || undefined});
    }}>
      <option value="">{t("Sem projeto")}</option>
      {projects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    <label>{t("Nome do novo projeto")}<input value={name} maxLength={240} onChange={e => setName(e.target.value)}/></label>
    <button className="secondary" disabled={busy || !name.trim()} onClick={() => void create(true)}>{t("Criar projeto")}</button>
    {scope.project_id && <>
      <label>{t("Pergunta do projeto")}<select value={scope.question_id || ''} disabled={busy}
        onChange={e => setScope({...scope, question_id: e.target.value || undefined})}>
        <option value="">{t("Selecione uma pergunta")}</option>
        {questions.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <button className="secondary" disabled={busy || !question.trim()} onClick={() => void create(false)}>{t("Cadastrar a pergunta desta equação")}</button>
    </>}
  </details>;
}

function outcomeFor(progress: Progress) {
  if (progress.state === 'Concluída') return 'success';
  if (['Aguardando execução','Enviando equação','Recuperando registros','Recuperando metadados adicionais'].includes(progress.state)) return undefined;
  if (progress.requires_intervention) return 'problem';
  if (progress.recovered || ['Parcial','Quota excedida','Cancelada','Serviço indisponível'].includes(progress.state)) return 'limited';
  return 'problem';
}

export function Execution({ health, draft, runId, setRunId, configure, duplicate, newResearch, providers }: {
  providers: ScientificProvider[]; health: Health; draft: ResearchDraft; runId: string | null; setRunId: (id: string) => void;
  configure: () => void; duplicate: () => void; newResearch: () => void;
}) {
  const {t} = useLanguage();
  const [connection, setConnection] = useState<Connections>();
  const [run, setRun] = useState<Run>();
  const [files, setFiles] = useState<ExportFile[]>([]);
  const [folder, setFolder] = useState<Folder>();
  const [scope, setScope] = useState<Scope>({project_id: draft.project_id, question_id: draft.question_id});
  const [mode, setMode] = useState<NonNullable<ResearchDraft['mode']>>(draft.mode || 'test');
  const [limit, setLimit] = useState(draft.limit || 10);
  const [authorized, setAuthorized] = useState(false);
  const [subfolder, setSubfolder] = useState(true);
  const [remember, setRemember] = useState(false);
  const [csv, setCsv] = useState(true);
  const [allowApproximate, setAllowApproximate] = useState(false);
  const [preview, setPreview] = useState<Record<SourceKey, {query: string | null; limitation?: string; warning?: string; publication_filters?: string[]; publication_limitation?: string; query_mode?: string}>>({});
  const [previewing, setPreviewing] = useState(Boolean(draft.genericExpression.trim()));
  const [previewError, setPreviewError] = useState('');
  const providerInfo = (id: SourceKey) => providers.find(provider => provider.id === id);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [clock, setClock] = useState(Date.now());
  const [pollVersion, setPollVersion] = useState(0);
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
  }, [health, path, runId, pollVersion]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await action(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    if (runId || !draft.genericExpression.trim()) return;
    let active = true;
    setPreviewing(true);
    setPreview({});
    setPreviewError('');
    setAllowApproximate(false);
    localApi<{providers: typeof preview}>(health, '/research/convert', 'POST', {
      expression: draft.genericExpression, providers: draft.sources, journal_articles_only: draft.journal_articles_only !== false,
      publication_start: draft.publication_start, publication_end: draft.publication_end, journal_issn: draft.journal_issn,
    }).then(result => { if (active) setPreview(result.providers); })
      .catch(error => { if (active) setPreviewError(errorText(error)); })
      .finally(() => { if (active) setPreviewing(false); });
    return () => { active = false; };
  }, [health, draft.genericExpression, draft.sources, draft.journal_articles_only, draft.publication_start, draft.publication_end, draft.journal_issn, runId]);

  async function start() {
    const item = await localApi<Run>(health, '/research', 'POST', {
      ...draft, ...scope, folder_id: folder?.id, name: draft.name.trim(), question: draft.question.trim(), mode, limit, journal_articles_only: draft.journal_articles_only !== false, allow_approximate: allowApproximate, authorize_retention: authorized,
      ...(draft.genericExpression.trim() ? {overrides:{}, scopusQuery:'', webOfScienceQuery:''} : {}),
    });
    await localApi(health, '/research/' + item.id + '/run', 'POST');
    setRunId(item.id);
  }

  async function download(endpoint: string, filename: string) {
    const file = await localApi<Blob>(health, path + endpoint, 'GET', undefined, true);
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 30000);
    setRun(await localApi<Run>(health, path));
  }

  async function chooseFolder() {
    const selection = await localApi<Partial<Folder>>(health, '/storage/select-folder', 'POST');
    if (selection.id && selection.path) setFolder({id: selection.id, path: selection.path});
  }

  const hasGeneric = Boolean(draft.genericExpression.trim());
  const needsApproximation = Object.values(preview).some(item => item.warning);
  const queryBlocked = hasGeneric && (previewing || Boolean(previewError) ||
    draft.sources.some(provider => !preview[provider]?.query));
  const complete = run && !['executando', 'preparada'].includes(run.status);
  const missing = draft.sources.some(provider => !connection?.[provider]?.configured);
  const hasResults = complete && Object.values(run.progress).some(p => p && (p.recovered > 0 || p.state === 'Concluída'));
  const firstFile = files.find(f => f.available);
  return <>
    <h2>{run ? t('Pesquisa') + ' · ' + t(run.status) : t('Executar pesquisa')}</h2>
    <p><strong>{draft.name || t('Pesquisa sem nome')}</strong> · {t("Revisão cienciométrica")}</p><p>{draft.question}</p>
    {error && <p role="alert">{t(error)}</p>}
    {!runId && <>
      <ProjectSelection health={health} scope={scope} setScope={setScope} question={draft.question}/>
      <div className="actions">
        <button className="secondary" disabled={busy} onClick={() => void perform(chooseFolder)}>{t("Escolher pasta para a coleta")}</button>
        {folder && <><span>{folder.path}</span><button className="secondary" onClick={() => setFolder(undefined)}>{t("Remover seleção")}</button></>}
      </div>
      <label>{t("Modo de execução")}<select value={mode} onChange={e => setMode(e.target.value as typeof mode)}>
        <option value="test">{t("Teste de integração — 10 registros por base")}</option>
        <option value="custom">{t("Pesquisa personalizada")}</option>
        <option value="full">{t("Pesquisa completa — dentro dos limites autorizados")}</option>
      </select></label>
      {mode === 'custom' && <label>{t("Limite por base")}<input type="number" min={1} max={100000} value={limit || ''} onChange={e => setLimit(Number(e.target.value))}/></label>}
      {previewing && <p role="status">{t("Adaptando consultas…")}</p>}
      {previewError && <p role="alert">{t(previewError)}</p>}
      {draft.sources.map(id => {
        const legacy = draft.overrides?.[id] || (id === 'scopus' ? draft.scopusQuery : id === 'wos' ? draft.webOfScienceQuery : '');
        const converted = preview[id];
        return <div key={id}><h3>{providerInfo(id)?.name || id} · {t(connection?.[id]?.state || 'Consultando perfil')}</h3>
          {hasGeneric ? <>
            {converted?.query_mode && <p>{t(converted.query_mode)}</p>}
            {converted?.query && <pre>{converted.query}</pre>}
            {!!converted?.publication_filters?.length && <p>{t("Filtros de publicação")}: {converted.publication_filters.join(' · ')}</p>}
            {converted?.publication_limitation && <p>{t(converted.publication_limitation)}</p>}
            {converted?.warning && <p>{t(converted.warning)}</p>}
            {converted?.limitation && <p role="alert">{t(converted.limitation)}</p>}
          </> : legacy && <pre>{legacy}</pre>}
        </div>;
      })}
      {needsApproximation && <label className="check">
        <input type="checkbox" checked={allowApproximate} onChange={e => setAllowApproximate(e.target.checked)}/>
        {t("Aceito executar as consultas aproximadas exibidas acima.")}
      </label>}
      <label className="check"><input type="checkbox" checked={authorized} onChange={e => setAuthorized(e.target.checked)}/> {t("Confirmo que meu acesso autoriza esta coleta, a retenção local dos registros e a exportação dos campos retornados.")}</label>
      <div className="actions">
        {missing && <button className="secondary" onClick={configure}>{t("Configurar acesso")}</button>}
        <button className="primary" disabled={busy || queryBlocked || (needsApproximation && !allowApproximate) || !authorized || (!!scope.project_id && !scope.question_id) || !draft.name.trim() || !draft.question.trim() || (mode === 'custom' && (limit < 1 || limit > 100000))}
          onClick={() => void perform(start)}>{t("Executar pesquisa")}</button>
        {(!draft.name.trim() || !draft.question.trim()) && <span>{t("Preencha o nome e a pergunta central na etapa Identificação.")}</span>}
      </div>
    </>}
    {run && <section className="acquisition-summary" aria-label={t("Resumo da aquisição")}>
      <h3>{t("Resumo da aquisição")} · {t("Rodada")} {run.round || 1}</h3>
      <pre>{run.genericExpression}</pre>
      <p>{t("Fontes selecionadas")} {run.sources.length} · {t("Concluídas")} {Object.values(run.progress).filter(p=>p?.state==='Concluída').length}
        {' · '}{t("Parciais")} {Object.values(run.progress).filter(p=>p && outcomeFor(p)==='limited').length}
        {' · '}{t("Com erro")} {Object.values(run.progress).filter(p=>p && outcomeFor(p)==='problem').length}</p>
      <p>{t("Encontrados")} {Object.values(run.progress).reduce((n,p)=>n+(p?.found || 0),0)} · {t("Recuperados")} {Object.values(run.progress).reduce((n,p)=>n+(p?.recovered || 0),0)} · {t("Salvos")} {Object.values(run.progress).reduce((n,p)=>n+(p?.saved ?? p?.exported ?? 0),0)}</p>
      <p>{t("Tempo decorrido")}: {run.startedAt ? Math.max(0, Math.floor(((run.finishedAt ? Date.parse(run.finishedAt) : clock) - Date.parse(run.startedAt))/1000)) : 0} s</p>
      <p>{t("Totais de registros, não de artigos únicos.")}</p>
    </section>}
    {run && run.sources.map(provider => {
      const p = run.progress[provider];
      if (!p) return null;
      const elapsed = p.startedAt ? Math.max(0, Math.floor(((p.finishedAt ? Date.parse(p.finishedAt) : clock) - Date.parse(p.startedAt)) / 1000)) : 0;
      const workbook = [...files].reverse().find(f => f.name === (providerInfo(provider)?.filename || provider) + '.xlsx' && f.available);
      return <article key={provider} className="provider-panel" data-outcome={outcomeFor(p)}>
        <h3>{providerInfo(provider)?.name || provider}</h3><p role="status">{t(p.state)} · {elapsed} s · {p.collection}</p>
        <pre>{p.query}</pre>
        {(p.target != null || run.status === 'executando') && <progress aria-label={t("Progresso da fonte")}
          max={p.target || 1} value={p.target == null ? undefined : p.target === 0 ? 1 : Math.min(p.recovered,p.target)}/>}
        <p>{t("Salvos")} {p.saved ?? p.exported} · {t("Resumos")} {(p.acquisition?.abstract_initial || 0)+(p.acquisition?.abstract_same_provider_detail || 0)}
          {' · '}{t("Com palavras-chave")} {p.acquisition?.with_keywords ?? '—'}</p>
        <p>{t("Último HTTP")} {p.last_http ?? '—'} · {t("Requisições")} {p.requests ?? '—'}</p>
        {p.requires_intervention && <p>{t("Intervenção necessária")}</p>}
        {p.next_eligible_at && <p>{t("Próxima tentativa")}: {new Date(p.next_eligible_at).toLocaleString()}</p>}
        <p>{t(p.found_estimated ? 'Total estimado' : 'Encontrados')} {p.found ?? '—'} · {t("Solicitados")} {p.requested ?? '—'} · {t("Recuperados")} {p.recovered} · {t("Restantes")} {p.target == null ? '—' : Math.max(0, p.target - p.recovered)} · {t("Exportados")} {p.exported}</p>
        {p.quota && Object.keys(p.quota).length > 0 && <details><summary>{t("Quota informada pelo provedor")}</summary>
          <ul>{Object.entries(p.quota).map(([key, value]) => <li key={key}>{key} {value}</li>)}</ul></details>}
        {p.limitations.map((message, index) => <p key={index}>{t(message)}</p>)}
        {!!p.unavailable?.length && <details><summary>{t("Campos indisponíveis")}</summary>{p.unavailable.join(', ')}</details>}
        {complete && (p.recovered > 0 || p.state === 'Concluída' || workbook) && <div className="actions">
          {workbook && <button className="secondary" disabled={busy} onClick={() => void perform(async () => { await localApi(health, path + '/open-file', 'POST', {file_id: workbook.id}); })}>{t("Abrir planilha")}</button>}
          {['xlsx','csv'].map(format => <button key={format} className="secondary" disabled={busy} onClick={() => void perform(() => download('/download/' + provider + '/' + format, (providerInfo(provider)?.filename || provider) + '.' + format))}>{t("Baixar")} {format.toUpperCase()}</button>)}
        </div>}
      </article>;
    })}
    {run?.status === 'executando' && <button className="secondary" disabled={busy} onClick={() => void perform(async () => { await localApi(health, path + '/cancel', 'POST'); })}>{t("Encerrar aquisição com os resultados atuais")}</button>}
    {run?.storage_error && <p role="alert">{t(run.storage_error)}</p>}
    {complete && ['ResumoPesquisa.xlsx','ControleAquisicao.xlsx'].filter(name=>run.artifacts?.includes(name)).map(name=>
      <button key={name} className="secondary" disabled={busy} onClick={()=>void perform(()=>download('/artifacts/'+name,name))}>
        {t("Baixar")} {name}
      </button>)}
    {hasResults && <>
      {run.artifacts?.includes('Todos-os-CSVs.zip') && <button className="primary" disabled={busy}
        onClick={() => void perform(() => download('/artifacts/Todos-os-CSVs.zip', 'Todos-os-CSVs.zip'))}>{t("Baixar todos os CSVs (ZIP)")}</button>}
      <h3>{t("Onde você deseja salvar os resultados da pesquisa?")}</h3>
      <button className="secondary" disabled={busy} onClick={() => void perform(chooseFolder)}>{t(firstFile ? 'Salvar cópia em outro local' : 'Escolher pasta')}</button>
      {folder && <><p>{folder.path}</p>
        <label className="check"><input type="checkbox" checked={subfolder} onChange={e => setSubfolder(e.target.checked)}/> {t("Criar subpasta para esta pesquisa")}</label>
        <label className="check"><input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)}/> {t("Lembrar este local para futuras pesquisas")}</label>
        <label className="check"><input type="checkbox" checked={csv} onChange={e => setCsv(e.target.checked)}/> {t("Incluir arquivos CSV")}</label>
        <button className="primary" disabled={busy} onClick={() => void perform(async () => {
          setRun(await localApi<Run>(health, path + '/export', 'POST', { folder_id: folder.id, subfolder, remember, csv }));
          setFiles(await localApi<ExportFile[]>(health, path + '/exports'));
        })}>{t("Salvar planilhas")}</button>
        {!!run.artifacts?.length && <button className="secondary" disabled={busy} onClick={() => void perform(async () => {
          setRun(await localApi<Run>(health, path + '/save-run', 'POST', {folder_id: folder.id, remember}));
          setFiles(await localApi<ExportFile[]>(health, path + '/exports'));
        })}>{t("Salvar CSVs, ZIP e manifesto")}</button>}</>}
    </>}
    {files.map(file => <p key={file.id}>{file.path}{!file.available && ' · ' + t('Arquivo movido ou indisponível')}</p>)}
    <div className="actions">
      {firstFile && <button className="secondary" disabled={busy} onClick={() => void perform(async () => { await localApi(health, path + '/open-folder', 'POST', {file_id: firstFile.id}); })}>{t("Abrir pasta dos resultados")}</button>}
      {complete && Object.values(run.progress).some(result => result?.state !== 'Concluída') && <button className="secondary" disabled={busy}
        onClick={() => void perform(async () => {
          if (run.version === '1.3.0') {
            await localApi(health, path + '/round', 'POST');
            setPollVersion(current=>current+1);
          } else {
            const next = await localApi<{id: string}>(health, path + '/retry', 'POST');
            setRunId(next.id);
          }
        })}>{t("Realizar nova rodada com fontes parciais e com erro")}</button>}
      {complete && <><button className="secondary" onClick={duplicate}>{t("Nova pesquisa com estas equações")}</button><button className="secondary" onClick={newResearch}>{t("Nova pesquisa")}</button></>}
    </div>
  </>;
}
