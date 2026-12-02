import { LanguageContext, useLanguage, type Language } from './lib/i18n';
import { useCallback, useEffect, useState } from 'react';
import { Execution, Settings, type Run } from './LocalResearch';
import { localApi, runtimeIsLocal, type Health } from './lib/localApi';
import type { ResearchDraft, ScientificProvider, SourceKey } from './types/research';

const publicProviders: ScientificProvider[] = [
  {id:'scopus', name:'Scopus', group:'primary', selectable:true},
  {id:'wos', name:'Web of Science Starter', group:'primary', selectable:true},
  {id:'arxiv', name:'arXiv', group:'complementary_abstracts', selectable:true},
  {id:'crossref', name:'Crossref', group:'complementary_limited', selectable:true},
];

const demoQuestion = 'Como a inteligência artificial contribui para a tomada de decisão em ambientes organizacionais complexos?';
const demoKeywords = ['Artificial intelligence', 'Naturalistic decision making', 'Sensemaking', 'Decision support systems'];
const emptyDraft = (): ResearchDraft => ({ id: crypto.randomUUID(), name: '', question: '', keywords: [], genericExpression: '', scopusQuery: '', webOfScienceQuery: '', methodology: 'cienciometrica', sources: [], journal_articles_only: true, createdAt: new Date().toISOString(), status:'rascunho' });

type LegacyDraft = ResearchDraft & { expression?: string; queries?: {scopus: string; webOfScience: string} };
function publicHistory(): ResearchDraft[] {
  try {
    const entries = JSON.parse(localStorage.getItem('lcr-research-history') || '[]') as LegacyDraft[];
    return entries.map(({ id, name, question, keywords, sources, createdAt, status, genericExpression, scopusQuery, webOfScienceQuery, expression, queries }) => ({
      id, name, question, keywords, sources, createdAt, status, methodology: 'cienciometrica',
      genericExpression: genericExpression ?? expression ?? '',
      scopusQuery: scopusQuery ?? queries?.scopus ?? '',
      webOfScienceQuery: webOfScienceQuery ?? queries?.webOfScience ?? '',
    }));
  } catch {
    return [];
  }
}

export default function App() {
  const [language, setLanguage] = useState<Language>(() => localStorage.getItem('lcr-language') === 'pt' ? 'pt' : 'en');
  useEffect(() => {
    document.documentElement.lang = language === 'pt' ? 'pt-BR' : 'en';
    localStorage.setItem('lcr-language', language);
  }, [language]);
  return <LanguageContext.Provider value={language}><AppContent setLanguage={setLanguage}/></LanguageContext.Provider>;
}

function AppContent({setLanguage}: {setLanguage: (language: Language) => void}) {
  const {t, language, locale} = useLanguage();
  const [page, setPage] = useState<'home'|'new'|'history'|'about'|'learn'|'settings'>('home');
  const [menu, setMenu] = useState(false);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<ResearchDraft>(emptyDraft);
  const [history, setHistory] = useState(publicHistory);
  const [localHistory, setLocalHistory] = useState<Run[]>([]);
  const [modal, setModal] = useState(false);
  const [credentialDialog, setCredentialDialog] = useState<SourceKey>();
  const [saved, setSaved] = useState(false);
  const [providers, setProviders] = useState<ScientificProvider[]>([]);
  const [catalogError, setCatalogError] = useState('');
  const [health, setHealth] = useState<Health>();
  const [runId, setRunId] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState('');
  const loopback = ['localhost', '127.0.0.1'].includes(location.hostname);
  const [runtime, setRuntime] = useState<'checking'|'public'|'local'|'offline'>(loopback ? 'checking' : 'public');
  useEffect(() => {
    let live = true;
    if (!loopback) return;
    fetch('/api/health', { cache: 'no-store', signal: AbortSignal.timeout(3500) })
      .then(r => { if (!r.ok) throw new Error(); return r.json() as Promise<Health>; })
      .then(value => {
        if (!live) return;
        if (!runtimeIsLocal(value)) throw new Error();
        setHealth(value);
        setRuntime('local');
      }).catch(() => { if (live) setRuntime('offline'); });
    return () => { live = false; };
  }, [loopback]);
  const refreshCatalog = useCallback(() => {
    if (!health) return Promise.resolve();
    return localApi<{providers: ScientificProvider[]}>(health, '/providers')
      .then(catalog => setProviders(catalog.providers || []))
      .catch(error => setCatalogError(error.message));
  }, [health]);
  useEffect(() => { void refreshCatalog(); }, [refreshCatalog, page]);
  useEffect(() => {
    if (!health || page !== 'history') return;
    setHistoryError('');
    localApi<Run[]>(health, '/research').then(setLocalHistory).catch(e => setHistoryError(e.message));
  }, [health, page]);

  const update = (patch: Partial<ResearchDraft>) => setDraft(d => ({...d, ...patch}));
  const goHome = () => { setPage('home'); setStep(0); };
  const start = () => { setDraft(emptyDraft()); setRunId(null); setSaved(false); setStep(0); setPage('new'); };
  const open = (item: ResearchDraft, local = false) => {
    setDraft(item); setRunId(local && item.status !== 'preparada' ? item.id : null); setStep(5); setPage('new'); setSaved(false);
  };
  const duplicate = () => open({...draft, id: crypto.randomUUID(), createdAt: new Date().toISOString(), status: 'rascunho', mode: 'custom'});
  const save = () => {
    const ready = {...draft, name: draft.name || `${t('Pesquisa')} ${new Date().toLocaleDateString(locale)}`,
      status:'preparada'};
    const next = [ready, ...history.filter(x => x.id !== ready.id)];
    setHistory(next); localStorage.setItem('lcr-research-history', JSON.stringify(next)); setDraft(ready); setSaved(true); setStep(5);
  };
  async function importResearch(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !health) return;
    try {
      const item = JSON.parse(await file.text()) as LegacyDraft;
      const saved = await localApi<Run>(health, '/research', 'POST', {
        ...item, mode: 'custom', authorize_retention: false, genericExpression: item.genericExpression ?? item.expression,
        scopusQuery: item.scopusQuery ?? item.queries?.scopus, webOfScienceQuery: item.webOfScienceQuery ?? item.queries?.webOfScience,
      });
      open(saved);
    } catch (e) {
      setHistoryError(e instanceof Error ? e.message : 'Arquivo inválido.');
    }
  }
  const catalog = health ? providers : publicProviders;
  const selectable = new Set(catalog.filter(provider => provider.selectable).map(provider => provider.id));
  const toggleSource = (source: SourceKey) => {
    if (selectable.has(source) || draft.sources.includes(source)) update({sources: draft.sources.includes(source) ? draft.sources.filter(s => s !== source) : [...draft.sources, source]});
  };
  async function testProvider(provider: SourceKey) {
    if (!health) return;
    await localApi(health, '/connections/' + provider + '/validate?refresh=true', 'POST');
    await refreshCatalog();
  }
  const addKeyword = (value: string) => setDraft(current => ({
    ...current, keywords: [...new Set([...current.keywords, ...splitKeywords(value)])],
  }));
  return <div className="app">
    <header><button className="menu-button" aria-label={t("Abrir menu")} onClick={()=>setMenu(!menu)}>⋮</button><span className="brand" onClick={goHome}>LCR Research Hub</span>
      <select className="language-picker" aria-label={t("Idioma")} value={language} onChange={e => setLanguage(e.target.value as Language)}>
        <option value="en">English</option><option value="pt">Português</option>
      </select>
    </header>
    {menu && <><button className="scrim" aria-label={t("Fechar menu")} onClick={()=>setMenu(false)} /><nav className="side-menu">
      {[['Início','home'],['Nova pesquisa','new'],['Pesquisas anteriores','history'],['Sobre o autor','about'],['Saiba mais','learn'],['Configurações de acesso','settings']].map(([label,key])=><button key={key} onClick={()=>{setPage(key as typeof page);setMenu(false)}}>{t(label)}</button>)}
    </nav></>}
    <main>
      {runtime === 'local' && <p className="muted" role="status">{t("Aplicação local — backend conectado")} · V{health?.version}</p>}
      {runtime === 'checking' && <p role="status">{t("Verificando o backend local…")}</p>}
      {runtime === 'offline' && <div className="notice" role="alert"><strong>{t("Backend local indisponível")}</strong><span>{t("Reinicie com")} <code>bash code/scripts/start.sh</code> {t("e recarregue a página.")}</span></div>}
      {page==='home' && <section className="hero"><h1>LCR Research Hub <small>V1.3</small></h1><p className="lead">{t("Prepare pesquisas científicas e exporte os resultados em Excel.")}</p><div className="actions">
      {runtime === 'public' && <a className="secondary download-link" href={import.meta.env.BASE_URL + 'LCR-ResearchHub-v1.3.0-linux.zip'}>{t("Baixar LCR Research Hub — V1.3")}</a>}
      <button className="primary" onClick={start}>{t("Começar nova pesquisa")}</button><button className="secondary" onClick={()=>setPage('history')}>{t("Pesquisas anteriores")}</button></div>
      {runtime === 'public' && <p className="muted">{t("Prepare a pesquisa no website. Para consultar as bases e gerar planilhas, abra a aplicação local.")}</p>}</section>}
      {catalogError && <p role="alert">{t(catalogError)}</p>}
      {page==='new' && <ResearchFlow providers={catalog} configure={health ? () => setPage('settings') : undefined}
        testProvider={health ? testProvider : undefined} configureProvider={health ? setCredentialDialog : undefined} step={step} setStep={setStep} draft={draft} update={update} modal={modal} setModal={setModal} addKeyword={addKeyword} toggleSource={toggleSource} finalStep={
        health ? <Execution key={draft.id} providers={providers} health={health} draft={draft} runId={runId} setRunId={setRunId} configure={()=>setPage('settings')} duplicate={duplicate} newResearch={start}/> :
        runtime === 'public' ? <><h2>{t("Preparar pesquisa")}</h2>{saved && <p role="status">{t("Pesquisa salva no histórico deste navegador.")}</p>}
          <div className="actions"><button className="primary" onClick={save}>{t("Salvar pesquisa preparada")}</button>
          <button className="secondary" onClick={() => {
            const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], {type:'application/json'}));
            const a = document.createElement('a'); a.href = url; a.download = language === 'en' ? 'Research.json' : 'Pesquisa.json'; a.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 30000);
          }}>{t("Baixar pesquisa para aplicação local")}</button></div></> : <h2>{t("Executar pesquisa")}</h2>
      }/>}
      {page==='history' && <section className="panel"><div className="panel-head"><h2>{t("Pesquisas anteriores")}</h2><button className="primary" onClick={start}>{t("Nova pesquisa")}</button></div>
      {health && <label>{t("Importar pesquisa preparada")}<input type="file" accept=".json,application/json" onChange={e => void importResearch(e)}/></label>}
      {historyError && <p role="alert">{t(historyError)}</p>}
      <div className="history-list">{(health ? localHistory : history).map(item=><article key={item.id}><div><strong>{item.name}</strong><span>{new Date(item.createdAt).toLocaleString(locale)} · {t(item.status)}</span></div><button className="secondary" onClick={()=>open(item, !!health)}>{t("Abrir")}</button></article>)}</div></section>}
      {page==='about' && <Info title={t("Sobre o autor")}>{t("Leonardo Camargo Rossato é pesquisador e engenheiro de sistemas de IA. O Research Hub segue o LCR Workflow: organização compreensível, rastreabilidade, segurança e manutenção.")}</Info>}
      {page==='learn' && <Info title={t("Saiba mais")}><p>Frontend V1.3.0 · Build {import.meta.env.VITE_BUILD_ID || 'local'}</p>
      {health && <p>Backend V{health.version} · Build {health.build}</p>}
      <p>{t("TITLE-ABS-KEY busca título, resumo e palavras-chave no Scopus. TS usa a indexação de tópico da Core Collection, incluindo Keywords Plus. A cobertura varia entre as bases.")}</p></Info>}
      {page==='settings' && (health ? <Settings providers={providers} health={health} back={()=>setPage('new')}/> :
        <Info title={t("Configurações de acesso")}>{t("Abra a aplicação local para configurar as credenciais.")}</Info>)}
      {credentialDialog && health && <div className="modal-backdrop" onClick={()=>setCredentialDialog(undefined)}>
        <div className="modal" role="dialog" aria-modal="true" aria-label={t("Credenciais das APIs")} onClick={event=>event.stopPropagation()}>
          <Settings providers={providers.filter(provider=>provider.id===credentialDialog)} health={health}
            back={()=>{setCredentialDialog(undefined);void refreshCatalog();}}/>
        </div>
      </div>}
    </main><footer>{t("por")} <a href="https://leonardocamargorossato.github.io/LCR-SolutionsArchitecture-IA-Quantum/#/" target="_blank" rel="noreferrer">Leonardo Camargo Rossato</a></footer>
  </div>;
}
function Info({title,children}:{title:string;children:React.ReactNode}) { return <section className="panel narrow"><p className="eyebrow">LCR RESEARCH HUB</p><h2>{title}</h2><div className="copy">{children}</div></section> }
function ResearchFlow({providers,configure,testProvider,configureProvider,step,setStep,draft,update,modal,setModal,addKeyword,toggleSource,finalStep}:{providers: ScientificProvider[];configure?:()=>void;configureProvider?:(id:SourceKey)=>void;testProvider?:(id:SourceKey)=>Promise<void>;step:number;setStep:(n:number)=>void;draft:ResearchDraft;update:(p:Partial<ResearchDraft>)=>void;modal:boolean;setModal:(v:boolean)=>void;addKeyword:(v:string)=>void;toggleSource:(s:SourceKey)=>void;finalStep:React.ReactNode}) {
 const {t} = useLanguage();
 const exampleQuery = '("naturalistic decision making" OR "sensemaking") AND ("artificial intelligence" OR "decision support")';
 const labels=['Metodologia','Identificação','Palavras-chave','Equações','Bases','Executar pesquisa'];
 return <section className="panel"><div className="stepper">{labels.map((x,i)=><button className={i===step?'active':''} key={x} onClick={()=>i<=step&&setStep(i)}><span>{i+1}</span>{t(x)}</button>)}</div>
 {step===0&&<div className="flow"><h2>{t("Qual metodologia de revisão bibliográfica você deseja utilizar?")}</h2><div className="choice selected"><div><strong>{t("Revisão cienciométrica")}</strong><small>{t("Disponível na V1")}</small></div><button className="info" onClick={()=>setModal(true)} aria-label={t("Informações sobre revisão cienciométrica")}>i</button></div><div className="choice disabled"><div><strong>{t("Revisão sistemática")}</strong><small>{t("Em breve")}</small></div></div><div className="choice disabled"><div><strong>{t("Revisão narrativa")}</strong><small>{t("Em breve")}</small></div></div><button className="primary next" onClick={()=>setStep(1)}>{t("Continuar")}</button>{modal&&<div className="modal-backdrop" onClick={()=>setModal(false)}><div className="modal" role="dialog" aria-modal="true" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setModal(false)}>×</button><h3>{t("O que é cienciometria?")}</h3><p>{t("A cienciometria é o estudo quantitativo da produção científica. Utiliza publicações, citações, autores, instituições, palavras-chave e relações entre áreas para investigar a evolução e a estrutura da atividade científica.")}</p><p>{t("Na V1, o aplicativo automatiza a coleta de metadados como preparação para análises posteriores.")}</p></div></div>}</div>}
 {step===1&&<div className="flow"><h2>{t("Identifique sua pesquisa")}</h2><label>{t("Nome da pesquisa")}<input value={draft.name} onChange={e=>update({name:e.target.value})} placeholder={t("Ex.: IA e decisão naturalista")} /></label><label>{t("Pergunta central")}<textarea value={draft.question} onChange={e=>update({question:e.target.value})} placeholder={t(demoQuestion)}/></label><button className="secondary" onClick={() => update({
   name: draft.name.trim() ? draft.name : t("IA e decisão naturalista"),
   question: draft.question.trim() ? draft.question : t(demoQuestion),
 })}>{t("Exemplos para os campos")}</button><div className="nav-actions"><button className="secondary" onClick={()=>setStep(0)}>{t("Voltar")}</button><button className="primary" onClick={()=>setStep(2)}>{t("Continuar")}</button></div></div>}
 {step===2&&<div className="flow"><h2>{t("Quais palavras-chave fazem parte da pesquisa?")}</h2><KeywordEditor keywords={draft.keywords} addKeyword={addKeyword} update={update}/><div className="nav-actions"><button className="secondary" onClick={()=>setStep(1)}>{t("Voltar")}</button><button className="primary" onClick={()=>setStep(3)}>{t("Continuar")}</button></div></div>}
 {step===3&&<div className="flow">
   <h2>{t("Construa a equação de busca")}</h2>
   <p className="muted">{t("Digite uma equação. O aplicativo adapta a consulta a cada base selecionada.")}</p>
   <label>{t("Equação personalizada")}<textarea value={draft.genericExpression}
     onChange={e=>update({genericExpression:e.target.value, scopusQuery:'', webOfScienceQuery:'', overrides:{}})}
     placeholder={exampleQuery}/></label>
   <button className="secondary" onClick={()=>{if (!draft.genericExpression.trim()) update({genericExpression:exampleQuery, scopusQuery:'', webOfScienceQuery:'', overrides:{}});}}>
     {t("Exemplos para os campos")}
   </button>
   <details className="publication-options">
     <summary>{t("Filtros opcionais de publicação")}</summary>
     <div className="query-grid">
       <label>{t("Ano inicial")}<input type="number" min={1000} max={2999} value={draft.publication_start ?? ''}
         onChange={e=>update({publication_start:e.target.value ? Number(e.target.value) : undefined})}/></label>
       <label>{t("Ano final")}<input type="number" min={1000} max={2999} value={draft.publication_end ?? ''}
         onChange={e=>update({publication_end:e.target.value ? Number(e.target.value) : undefined})}/></label>
     </div>
     <label>ISSN<input maxLength={9} placeholder="2196-0763" value={draft.journal_issn || ''}
       onChange={e=>update({journal_issn:e.target.value.toUpperCase() || undefined})}/></label>
     <p>{t("Periódicos prioritários")}: EPJ Quantum Technology (2196-0763) · Advanced Quantum Technologies (2511-9044)</p>
   </details>
   <div className="nav-actions"><button className="secondary" onClick={()=>setStep(2)}>{t("Voltar")}</button>
     <button className="primary" disabled={!draft.genericExpression.trim() ||
       Boolean(draft.journal_issn && !/^\d{4}-\d{3}[\dX]$/.test(draft.journal_issn)) ||
       [draft.publication_start, draft.publication_end].some(year=>year !== undefined && (!Number.isInteger(year) || year < 1000 || year > 2999)) ||
       Boolean(draft.publication_start && draft.publication_end && draft.publication_start > draft.publication_end)}
       onClick={()=>setStep(4)}>{t("Confirmar equações")}</button></div>
 </div>}
 {step===4&&<div className="flow">
   <h2>{t("Em quais bases científicas você deseja realizar esta pesquisa?")}</h2>
   <label className="check"><input type="checkbox" checked={draft.journal_articles_only !== false}
     onChange={e=>update({journal_articles_only:e.target.checked})}/>{t("Somente artigos de periódicos")}</label>
   <DatabaseGroups providers={providers} expression={draft.genericExpression} selected={draft.sources} toggle={toggleSource} configure={configure}
     testProvider={testProvider} configureProvider={configureProvider}
     selectGroup={(ids, enabled)=>update({sources:enabled ? [...new Set([...draft.sources,...ids])] : draft.sources.filter(id=>!ids.includes(id))})}/>
   <div className="nav-actions"><button className="secondary" onClick={()=>setStep(3)}>{t("Voltar")}</button>
     <button className="primary" disabled={!draft.sources.some(id=>providers.some(p=>p.id===id && p.selectable))}
       onClick={()=>{
         const pending = providers.find(p=>draft.sources.includes(p.id) && requiresCredential(p));
         if (pending && configureProvider) { configureProvider(pending.id); return; }
         update({sources:draft.sources.filter(id=>providers.some(p=>p.id===id && p.selectable))});setStep(5);
       }}>
       {t("Continuar")}
     </button>
   </div>
 </div>}
 {step===5&&<div className="flow">{finalStep}<button className="secondary" onClick={()=>setStep(4)}>{t("Voltar")}</button></div>}
 </section>
}
function splitKeywords(value: string) {
  return value.split(/[,;\r\n\t]+/)
    .map(term => term.trim().replace(/^(?:[-*•]+|\d+[.)])\s+/, '').trim())
    .filter(Boolean);
}

function KeywordEditor({keywords,addKeyword,update}: {
  keywords: string[];
  addKeyword: (value: string) => void;
  update: (patch: Partial<ResearchDraft>) => void;
}) {
  const {t} = useLanguage();
  const [value,setValue] = useState('');
  function add() {
    addKeyword(value);
    setValue('');
  }
  return <div>
    <div className="tags">{keywords.map(k => <button key={k} className="tag"
      onClick={() => update({keywords: keywords.filter(x => x !== k)})}>{k} ×</button>)}</div>
    <div className="tag-input">
      <input value={value} onChange={event => setValue(event.target.value)} onPaste={event => {
        const text = event.clipboardData.getData('text/plain');
        if (!/[,;\r\n\t]/.test(text)) return;
        event.preventDefault();
        addKeyword(text);
      }} onKeyDown={event => {
        if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
          event.preventDefault();
          add();
        }
      }} aria-label={t("Palavras-chave")} placeholder={t("Cole uma lista ou digite uma palavra-chave")}/>
      <button className="secondary" onClick={add}>{t("Adicionar")}</button>
    </div>
    <p className="muted">{t("Separe os termos por vírgulas, ponto e vírgula ou quebras de linha.")}</p>
    <button className="secondary" onClick={() => {
      if (!keywords.length && !value.trim()) update({keywords: demoKeywords});
    }}>{t("Exemplos para os campos")}</button>
  </div>;
}
const databaseGroups = [
  {id:'primary', title:'Bases científicas primárias', description:'Periódicos científicos e principais provedores de metadados.', color:'primary'},
  {id:'complementary_abstracts', title:'Complementares com resumos', description:'Preprints, artigos, repositórios e relatórios com cobertura variável de resumos.', color:'complementary'},
  {id:'complementary_limited', title:'Complementares com resumos limitados', description:'Índices bibliográficos com resumos ausentes, irregulares ou de outra natureza.', color:'pending'},
] as const;

function requiresCredential(provider: ScientificProvider) {
  return Boolean(provider.authentication && !['none','optional key'].includes(provider.authentication) && !provider.credentials_configured);
}

function DatabaseGroups({providers, expression, selected, toggle, selectGroup, configure, testProvider, configureProvider}: {
  providers: ScientificProvider[]; expression: string; selected: SourceKey[]; toggle: (id: SourceKey) => void;
  selectGroup: (ids: SourceKey[], enabled: boolean) => void; configure?: () => void;
  configureProvider?: (id: SourceKey) => void; testProvider?: (id: SourceKey) => Promise<void>;
}) {
  const {t} = useLanguage();
  const [testing, setTesting] = useState<SourceKey>();
  const [errors, setErrors] = useState<Record<SourceKey,string>>({});

  const apsDoi = /^(?:doi:\s*)?10\.1103\/[a-z0-9._-]+$/i.test(expression.trim());
  const eligible = (p: ScientificProvider) => p.selectable && !requiresCredential(p) &&
    (apsDoi ? p.id === 'aps_harvest' : p.query_capability !== 'metadata_retrieval');

  async function test(id: SourceKey) {
    setErrors(current => ({...current, [id]:''}));
    setTesting(id);
    try { await testProvider?.(id); }
    catch (error) { setErrors(current => ({...current, [id]: error instanceof Error ? error.message : 'Operação indisponível.'})); }
    finally { setTesting(undefined); }
  }

  function renderSource(p: ScientificProvider, color: string) {
    return <article key={p.id} className={`database-option database-${eligible(p) ? color : 'pending'}`}>
      <label className="check"><input type="checkbox" disabled={!eligible(p) && !selected.includes(p.id)} checked={selected.includes(p.id)}
        onChange={()=>toggle(p.id)}/><strong>{p.name}</strong></label>
      {p.source_kind && <p>{t(p.source_kind)}</p>}
      <p>{p.implementation === 'planned' ? t("Integração futura") :
        <>{t(p.connection_state || "Aguardando validação")} · {t(p.live_validated ? "Metadados verificados" : "Metadados ainda não verificados")}</>}
      </p>
      {p.historical_status && <p>{t("Inventário anterior")}: {t(p.historical_status)}</p>}
      {p.abstracts && <p>{t("Resumos (amostra histórica)")}: {t(p.abstracts)}</p>}
      {p.query_capability === 'metadata_retrieval' && <p>{t("Recuperação por identificador ou coleção. Busca temática indisponível.")}</p>}
      {p.reasons?.map(reason => <p key={reason}>{t(reason)}</p>)}
      {p.message && !p.reasons?.length && <p>{t(p.message)}</p>}
      {errors[p.id] && <p role="alert">{t(errors[p.id])}</p>}
      <div className="database-actions">
        {configureProvider && requiresCredential(p) && <button className="secondary" onClick={()=>configureProvider(p.id)}>
          {t("Configurar acesso")}</button>}
        {testProvider && p.implementation !== 'planned' && !requiresCredential(p) && <button className="secondary" disabled={Boolean(testing)}
          onClick={()=>void test(p.id)}>{t(testing === p.id ? "Validando conexão" : "Testar conexão")}</button>}
        {p.documentation && <a href={p.documentation} target="_blank" rel="noreferrer">{t("Documentação da API")}</a>}
      </div>
      {p.metadata_capabilities && <details><summary>{t("Capacidades e quota")}</summary>
        <p>{t("Credenciais configuradas")}: {t(p.credentials_configured ? "Sim" : p.authentication === 'none' ? "Dispensadas" : "Não")}</p>
        {p.credentials_configured && <p>{t(p.authentication_verified ? "Autenticação verificada" : "Autenticação ainda não verificada")}</p>}
        <p>{p.metadata_capabilities.join(', ')}</p>
        {p.journal_limitation && <p>{t(p.journal_limitation)}</p>}
        {!!Object.keys(p.quota || {}).length && <ul>{Object.entries(p.quota || {}).map(([key,value])=><li key={key}>{key}: {value}</li>)}</ul>}
      </details>}
    </article>;
  }

  return <>
    {configure && <button className="secondary" onClick={configure}>{t("Credenciais das APIs")}</button>}
    {apsDoi && <p>{t("Modo de recuperação por DOI da APS.")}</p>}
    {databaseGroups.map(group => {
      const sources = providers.filter(p=>p.group===group.id);
      const ids = sources.filter(eligible).map(p=>p.id);
      const count = ids.filter(id=>selected.includes(id)).length;
      return <section key={group.id} className={`database-group database-${group.color}`}>
        <div className="database-heading"><h3>{t(group.title)}</h3>
          <label className="check"><input type="checkbox" disabled={!ids.length} checked={ids.length>0 && count===ids.length}
            ref={node=>{if(node) node.indeterminate=count>0 && count<ids.length;}}
            aria-checked={count>0 && count<ids.length ? 'mixed' : ids.length>0 && count===ids.length}
            onChange={e=>selectGroup(ids, e.target.checked)}/>{t("Selecionar todas")} ({count}/{ids.length})</label>
        </div>
        <p>{t(group.description)}</p>
        {sources.map(p=>renderSource(p, group.color))}
      </section>;
    })}
    <details><summary>{t("Catálogo técnico")}</summary>{providers.filter(p=>p.group==='technical').map(p=>renderSource(p,'pending'))}</details>
  </>;
}
