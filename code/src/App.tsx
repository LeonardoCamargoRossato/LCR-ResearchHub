import { useEffect, useMemo, useState } from 'react';
import { Execution, Settings, type Run } from './LocalResearch';
import { localApi, runtimeIsLocal, type Health } from './lib/localApi';
import { buildQueries } from './lib/queryBuilder';
import type { ResearchDraft, ScientificProvider, SourceKey } from './types/research';

const demoQuestion = 'Como a inteligência artificial contribui para a tomada de decisão em ambientes organizacionais complexos?';
const demoKeywords = ['Artificial intelligence', 'Naturalistic decision making', 'Sensemaking', 'Decision support systems'];
const emptyDraft = (): ResearchDraft => ({ id: crypto.randomUUID(), name: '', question: '', keywords: [], genericExpression: '', scopusQuery: '', webOfScienceQuery: '', methodology: 'cienciometrica', sources: ['scopus','wos'], createdAt: new Date().toISOString(), status:'rascunho' });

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
  const [page, setPage] = useState<'home'|'new'|'history'|'about'|'learn'|'settings'>('home');
  const [menu, setMenu] = useState(false);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<ResearchDraft>(emptyDraft);
  const [history, setHistory] = useState(publicHistory);
  const [localHistory, setLocalHistory] = useState<Run[]>([]);
  const [modal, setModal] = useState(false);
  const [saved, setSaved] = useState(false);
  const [providers, setProviders] = useState<ScientificProvider[]>([]);
  const [catalogError, setCatalogError] = useState('');
  const [health, setHealth] = useState<Health>();
  const [runId, setRunId] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState('');
  const loopback = ['localhost', '127.0.0.1'].includes(location.hostname);
  const [runtime, setRuntime] = useState<'checking'|'public'|'local'|'offline'>(loopback ? 'checking' : 'public');
  const suggestions = useMemo(() => buildQueries(draft.genericExpression || draft.keywords.map(k => JSON.stringify(k)).join(' AND ')),
    [draft.genericExpression, draft.keywords]);
  const queries = {scopus: draft.scopusQuery, webOfScience: draft.webOfScienceQuery};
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
  useEffect(() => {
    if (!health) return;
    localApi<{providers: ScientificProvider[]}>(health, '/providers')
      .then(catalog => setProviders(catalog.providers || []))
      .catch(error => setCatalogError(error.message));
  }, [health]);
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
    const ready = {...draft, name: draft.name || `Pesquisa ${new Date().toLocaleDateString('pt-BR')}`,
      scopusQuery: queries.scopus, webOfScienceQuery: queries.webOfScience, status:'preparada'};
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
  const toggleSource = (source: SourceKey) => update({sources: draft.sources.includes(source) ? draft.sources.filter(s => s !== source) : [...draft.sources, source]});
  const addKeyword = (value: string) => setDraft(current => ({
    ...current, keywords: [...new Set([...current.keywords, ...splitKeywords(value)])],
  }));
  return <div className="app">
    <header><button className="menu-button" aria-label="Abrir menu" onClick={()=>setMenu(!menu)}>⋮</button><span className="brand" onClick={goHome}>LCR Research Hub</span></header>
    {menu && <><button className="scrim" aria-label="Fechar menu" onClick={()=>setMenu(false)} /><nav className="side-menu">
      {[['Início','home'],['Nova pesquisa','new'],['Pesquisas anteriores','history'],['Sobre o autor','about'],['Saiba mais','learn'],['Configurações de acesso','settings']].map(([label,key])=><button key={key} onClick={()=>{setPage(key as typeof page);setMenu(false)}}>{label}</button>)}
    </nav></>}
    <main>
      {runtime === 'local' && <p className="muted" role="status">Aplicação local — backend conectado · V{health?.version}</p>}
      {runtime === 'checking' && <p role="status">Verificando o backend local…</p>}
      {runtime === 'offline' && <div className="notice" role="alert"><strong>Backend local indisponível</strong><span>Reinicie com <code>bash code/scripts/start.sh</code> e recarregue a página.</span></div>}
      {page==='home' && <section className="hero"><h1>LCR Research Hub <small>V1.2</small></h1><p className="lead">Prepare pesquisas científicas e exporte os resultados em Excel.</p><div className="actions">
      {runtime === 'public' && <a className="secondary download-link" href={import.meta.env.BASE_URL + 'LCR-ResearchHub-v1.2.0-linux.zip'}>Baixar LCR Research Hub — V1.2</a>}
      <button className="primary" onClick={start}>Começar nova pesquisa</button><button className="secondary" onClick={()=>setPage('history')}>Pesquisas anteriores</button></div>
      {runtime === 'public' && <p className="muted">Prepare a pesquisa no website. Para consultar as bases e gerar planilhas, abra a aplicação local.</p>}</section>}
      {catalogError && <p role="alert">{catalogError}</p>}
      {page==='new' && <ResearchFlow providers={health ? providers : [{id:'scopus', name:'Scopus'}, {id:'wos', name:'Web of Science'}]} step={step} setStep={setStep} draft={draft} update={update} queries={queries} modal={modal} setModal={setModal} addKeyword={addKeyword} toggleSource={toggleSource} suggest={() => update({scopusQuery:suggestions.scopus, webOfScienceQuery:suggestions.webOfScience})} finalStep={
        health ? <Execution key={draft.id} providers={providers} health={health} draft={draft} runId={runId} setRunId={setRunId} configure={()=>setPage('settings')} duplicate={duplicate} newResearch={start}/> :
        runtime === 'public' ? <><h2>Preparar pesquisa</h2>{saved && <p role="status">Pesquisa salva no histórico deste navegador.</p>}
          <div className="actions"><button className="primary" onClick={save}>Salvar pesquisa preparada</button>
          <button className="secondary" onClick={() => {
            const url = URL.createObjectURL(new Blob([JSON.stringify({...draft, scopusQuery: queries.scopus, webOfScienceQuery: queries.webOfScience}, null, 2)], {type:'application/json'}));
            const a = document.createElement('a'); a.href = url; a.download = 'Pesquisa.json'; a.click();
            window.setTimeout(() => URL.revokeObjectURL(url), 30000);
          }}>Baixar pesquisa para aplicação local</button></div></> : <h2>Executar pesquisa</h2>
      }/>}
      {page==='history' && <section className="panel"><div className="panel-head"><h2>Pesquisas anteriores</h2><button className="primary" onClick={start}>Nova pesquisa</button></div>
      {health && <label>Importar pesquisa preparada<input type="file" accept=".json,application/json" onChange={e => void importResearch(e)}/></label>}
      {historyError && <p role="alert">{historyError}</p>}
      <div className="history-list">{(health ? localHistory : history).map(item=><article key={item.id}><div><strong>{item.name}</strong><span>{new Date(item.createdAt).toLocaleString('pt-BR')} · {item.status}</span></div><button className="secondary" onClick={()=>open(item, !!health)}>Abrir</button></article>)}</div></section>}
      {page==='about' && <Info title="Sobre o autor">Leonardo Camargo Rossato é pesquisador e engenheiro de sistemas de IA. O Research Hub segue o LCR Workflow: organização compreensível, rastreabilidade, segurança e manutenção.</Info>}
      {page==='learn' && <Info title="Saiba mais"><p>Frontend V1.2.0 · Build {import.meta.env.VITE_BUILD_ID || 'local'}</p>
      {health && <p>Backend V{health.version} · Build {health.build}</p>}
      <p>TITLE-ABS-KEY busca título, resumo e palavras-chave no Scopus. TS usa a indexação de tópico da Core Collection, incluindo Keywords Plus. A cobertura varia entre as bases.</p></Info>}
      {page==='settings' && (health ? <Settings providers={providers} health={health} back={()=>setPage('new')}/> :
        <Info title="Configurações de acesso">Abra a aplicação local para configurar as credenciais.</Info>)}
    </main><footer>by <a href="https://leonardocamargorossato.github.io/LCR-SolutionsArchitecture-IA-Quantum/#/" target="_blank" rel="noreferrer">Leonardo Camargo Rossato</a></footer>
  </div>;
}
function Info({title,children}:{title:string;children:React.ReactNode}) { return <section className="panel narrow"><p className="eyebrow">LCR RESEARCH HUB</p><h2>{title}</h2><div className="copy">{children}</div></section> }
function ResearchFlow({providers,step,setStep,draft,update,queries,modal,setModal,addKeyword,toggleSource,suggest,finalStep}:{providers: Pick<ScientificProvider, "id" | "name">[];step:number;setStep:(n:number)=>void;draft:ResearchDraft;update:(p:Partial<ResearchDraft>)=>void;queries:{scopus:string;webOfScience:string};modal:boolean;setModal:(v:boolean)=>void;addKeyword:(v:string)=>void;toggleSource:(s:SourceKey)=>void;suggest:()=>void;finalStep:React.ReactNode}) {
 const labels=['Metodologia','Identificação','Palavras-chave','Equações','Bases','Executar pesquisa'];
 return <section className="panel"><div className="stepper">{labels.map((x,i)=><button className={i===step?'active':''} key={x} onClick={()=>i<=step&&setStep(i)}><span>{i+1}</span>{x}</button>)}</div>
 {step===0&&<div className="flow"><h2>Qual metodologia de revisão bibliográfica você deseja utilizar?</h2><div className="choice selected"><div><strong>Revisão cienciométrica</strong><small>Disponível na V1</small></div><button className="info" onClick={()=>setModal(true)} aria-label="Informações sobre revisão cienciométrica">i</button></div><div className="choice disabled"><div><strong>Revisão sistemática</strong><small>Em breve</small></div></div><div className="choice disabled"><div><strong>Revisão narrativa</strong><small>Em breve</small></div></div><button className="primary next" onClick={()=>setStep(1)}>Continuar</button>{modal&&<div className="modal-backdrop" onClick={()=>setModal(false)}><div className="modal" role="dialog" aria-modal="true" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setModal(false)}>×</button><h3>O que é cienciometria?</h3><p>A cienciometria é o estudo quantitativo da produção científica. Utiliza publicações, citações, autores, instituições, palavras-chave e relações entre áreas para investigar a evolução e a estrutura da atividade científica.</p><p>Na V1, o aplicativo automatiza a coleta de metadados como preparação para análises posteriores.</p></div></div>}</div>}
 {step===1&&<div className="flow"><h2>Identifique sua pesquisa</h2><label>Nome da pesquisa<input value={draft.name} onChange={e=>update({name:e.target.value})} placeholder="Ex.: IA e decisão naturalista" /></label><label>Pergunta central<textarea value={draft.question} onChange={e=>update({question:e.target.value})} placeholder={demoQuestion}/></label><div className="nav-actions"><button className="secondary" onClick={()=>setStep(0)}>Voltar</button><button className="primary" onClick={()=>setStep(2)}>Continuar</button></div></div>}
 {step===2&&<div className="flow"><h2>Quais palavras-chave fazem parte da pesquisa?</h2><KeywordEditor keywords={draft.keywords} addKeyword={addKeyword} update={update}/><div className="nav-actions"><button className="secondary" onClick={()=>setStep(1)}>Voltar</button><button className="primary" onClick={()=>{if (!queries.scopus && !queries.webOfScience) suggest();setStep(3)}}>Continuar</button></div></div>}
 {step===3&&<div className="flow"><h2>Construa a equação de busca</h2><p className="muted">A conversão é determinística e transparente. Você pode editar a expressão antes de confirmar.</p><label>Equação personalizada<textarea value={draft.genericExpression} onChange={e=>update({genericExpression:e.target.value})} placeholder={'("naturalistic decision making" OR "sensemaking")\nAND\n("artificial intelligence" OR "decision support")'} /></label><button className="secondary" onClick={suggest}>Gerar sugestões da expressão genérica</button><div className="query-grid"><label>Scopus<textarea value={queries.scopus} onChange={e=>update({scopusQuery:e.target.value})}/></label><label>Web of Science<textarea value={queries.webOfScience} onChange={e=>update({webOfScienceQuery:e.target.value})}/></label></div><div className="nav-actions"><button className="secondary" onClick={()=>setStep(2)}>Voltar</button><button className="primary" onClick={()=>{update({scopusQuery:queries.scopus,webOfScienceQuery:queries.webOfScience});setStep(4)}}>Confirmar equações</button></div></div>}
 {step===4&&<div className="flow"><h2>Em quais bases científicas você deseja realizar esta pesquisa?</h2>{providers.map(provider => <SourceChoice key={provider.id} label={provider.name} active={draft.sources.includes(provider.id)} onClick={()=>toggleSource(provider.id)} />)}<div className="nav-actions"><button className="secondary" onClick={()=>setStep(3)}>Voltar</button><button className="primary" disabled={!draft.sources.length} onClick={()=>setStep(5)}>Continuar</button></div></div>}
 {step===5&&<div className="flow">{finalStep}<button className="secondary" onClick={()=>setStep(4)}>Voltar</button></div>}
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
      }} aria-label="Palavras-chave" placeholder="Cole uma lista ou digite uma palavra-chave"/>
      <button className="secondary" onClick={add}>Adicionar</button>
    </div>
    <p className="muted">Separe os termos por vírgulas, ponto e vírgula ou quebras de linha.</p>
    {keywords.length === 0 && <button className="sample" onClick={() => update({keywords: demoKeywords})}>Usar exemplo</button>}
  </div>;
}
function SourceChoice({label,active=false,disabled=false,onClick}:{label:string;active?:boolean;disabled?:boolean;onClick?:()=>void}) { return <button className={`choice source ${active?'selected':''} ${disabled?'disabled':''}`} disabled={disabled} onClick={onClick}><span className={`checkbox ${active?'checked':''}`}>{active?'✓':''}</span><strong>{label}</strong>{disabled&&<small>Em breve</small>}</button> }