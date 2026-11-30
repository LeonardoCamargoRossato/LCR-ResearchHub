import { useEffect, useMemo, useState } from 'react';
import { buildQueries } from './lib/queryBuilder';
import type { ResearchDraft, SourceKey } from './types/research';
import { apiHealth } from './services/api';

const demoQuestion = 'Como a inteligência artificial contribui para a tomada de decisão em ambientes organizacionais complexos?';
const demoKeywords = ['Artificial intelligence', 'Naturalistic decision making', 'Sensemaking', 'Decision support systems'];
const emptyDraft = (): ResearchDraft => ({ id: crypto.randomUUID(), name: '', question: '', keywords: [], expression: '', methodology: 'cienciometrica', sources: ['scopus','wos'], driveFolder: '', queries: {scopus:'',webOfScience:''}, genericExpression:'', scopusQuery:'', webOfScienceQuery:'', createdAt: new Date().toISOString(), status:'rascunho' });

export default function App() {
  const [page, setPage] = useState<'home'|'new'|'history'|'about'|'learn'|'settings'>('home');
  const [menu, setMenu] = useState(false);
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<ResearchDraft>(emptyDraft());
  const [history, setHistory] = useState<ResearchDraft[]>(() => JSON.parse(localStorage.getItem('lcr-research-history') || '[]'));
  const [modal, setModal] = useState(false);
  const [saved, setSaved] = useState(false);
  const [backend, setBackend] = useState<{status:string;version?:string}|null>(null);
  useEffect(() => { apiHealth().then(setBackend).catch(() => setBackend(null)); }, []);
  const queries = useMemo(() => buildQueries(draft.expression || draft.keywords.map(k => `"${k}"`).join(' AND ')), [draft.expression, draft.keywords]);
  useEffect(() => { if (page === 'new') setSaved(false); }, [page]);

  const update = (patch: Partial<ResearchDraft>) => setDraft(d => ({...d, ...patch}));
  const goHome = () => { setPage('home'); setStep(0); };
  const start = () => { setDraft(emptyDraft()); setStep(0); setPage('new'); };
  const save = () => {
    const ready = {...draft, genericExpression: draft.expression, scopusQuery: queries.scopus, webOfScienceQuery: queries.webOfScience, name: draft.name || `Pesquisa ${new Date().toLocaleDateString('pt-BR')}`, queries, status:'preparada' as const};
    const next = [ready, ...history.filter(x => x.id !== ready.id)];
    setHistory(next); localStorage.setItem('lcr-research-history', JSON.stringify(next)); setDraft(ready); setSaved(true); setStep(5);
  };
  const toggleSource = (source: SourceKey) => update({sources: draft.sources.includes(source) ? draft.sources.filter(s => s !== source) : [...draft.sources, source]});
  const addKeyword = (value: string) => { const k=value.trim(); if(k && !draft.keywords.includes(k)) update({keywords:[...draft.keywords,k]}); };
  return <div className="app">
    <header><button className="menu-button" aria-label="Abrir menu" onClick={()=>setMenu(!menu)}>⋮</button><span className="brand" onClick={goHome}>LCR Research Hub</span></header>
    {menu && <><button className="scrim" aria-label="Fechar menu" onClick={()=>setMenu(false)} /><nav className="side-menu">
      {[['Início','home'],['Nova pesquisa','new'],['Pesquisas anteriores','history'],['Sobre o autor','about'],['Saiba mais','learn'],['Configurações de acesso','settings']].map(([label,key])=><button key={key} onClick={()=>{setPage(key as typeof page);setMenu(false)}}>{label}</button>)}
    </nav></>}
    <main>
      {page==='home' && <section className="hero"><p className="eyebrow">SCIENTIFIC DATA COLLECTION</p><h1>LCR Research Hub</h1><p className="lead">Automatize a coleta e a organização dos seus dados científicos.</p><p>Realize pesquisas em diferentes bases acadêmicas e exporte os resultados em arquivos locais organizados por equação.</p><div className="actions"><a className="secondary download-link" href="https://github.com/LeonardoCamargoRossato/LCR-ResearchHub/archive/refs/heads/main.zip" download="LCR-ResearchHub-local-v1.1.zip">Baixar nova versão para rodar localmente</a><button className="primary" onClick={start}>Começar nova pesquisa</button><button className="secondary" onClick={()=>setPage('history')}>Pesquisas anteriores</button></div><div className={"notice " + (backend ? "connected" : "warning")}><strong>{backend ? "Aplicação local — backend conectado" : "Backend indisponível"}</strong><span>{backend ? "Runtime local ativo · Backend " + (backend.version || "conectado") : "Execute bash code/scripts/start.sh e recarregue esta página."}</span></div></section>}
      {page==='new' && <ResearchFlow step={step} setStep={setStep} draft={draft} update={update} queries={queries} modal={modal} setModal={setModal} addKeyword={addKeyword} toggleSource={toggleSource} save={save} saved={saved} />}
      {page==='history' && <section className="panel"><div className="panel-head"><div><p className="eyebrow">HISTÓRICO</p><h2>Pesquisas anteriores</h2></div><button className="primary" onClick={start}>Nova pesquisa</button></div>{history.length===0?<p className="muted">Nenhuma pesquisa preparada ainda.</p>:<div className="history-list">{history.map(item=><article key={item.id}><div><strong>{item.name}</strong><span>{new Date(item.createdAt).toLocaleString('pt-BR')} · {item.sources.join(' + ')}</span></div><button className="secondary" onClick={()=>{setDraft(item);setStep(5);setPage('new')}}>Abrir</button></article>)}</div>}</section>}
      {page==='about' && <Info title="Sobre o autor">Leonardo Camargo Rossato é pesquisador e engenheiro de sistemas de IA. O Research Hub segue o LCR Workflow: organização compreensível, rastreabilidade, segurança e manutenção.</Info>}
      {page==='learn' && <Info title="Saiba mais"><p>A V1 automatiza a preparação da coleta de metadados. Ela não realiza uma revisão bibliográfica completa nem substitui a análise do pesquisador.</p><p>Scopus e Web of Science possuem sintaxes, coleções, quotas e campos diferentes. O sistema preserva essa proveniência.</p></Info>}
      {page==='settings' && <AccessSettings />}
    </main><footer>by <a href="https://leonardocamargorossato.github.io/LCR-SolutionsArchitecture-IA-Quantum/#/" target="_blank" rel="noreferrer">Leonardo Camargo Rossato</a></footer>
  </div>;
}
function AccessSettings() {
  const [provider, setProvider] = useState<'scopus'|'wos'>('scopus');
  const [institution, setInstitution] = useState('UFRGS');
  const [key, setKey] = useState('');
  const [status, setStatus] = useState('Não configurado');
  const [message, setMessage] = useState('');
  const save = async () => {
    setStatus('Configurando...');
    try {
      const response = await fetch('/api/connections/' + provider + '/configure', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({institution, api_key:key, api_mode:'starter', remember:false})});
      if (!response.ok) throw new Error((await response.json()).detail || 'Falha');
      setStatus('Configurado');
      setMessage('Credencial enviada somente ao backend local.');
    } catch (error) { setStatus('Erro'); setMessage(error instanceof Error ? error.message : 'Backend indisponível'); }
  };
  const validate = async () => {
    setStatus('Validando...');
    try {
      const response = await fetch('/api/connections/' + provider + '/validate', {method:'POST'});
      if (!response.ok) throw new Error((await response.json()).detail || 'Falha na validação');
      setStatus('Conectado');
      setMessage('Conexão validada por consulta real.');
    } catch (error) { setStatus('Falha'); setMessage(error instanceof Error ? error.message : 'Não foi possível validar'); }
  };
  return <section className="panel narrow"><p className="eyebrow">ACESSOS LOCAIS</p><h2>Configurações de acesso</h2><p className="muted">As credenciais ficam no backend local e nunca são armazenadas no navegador ou no GitHub.</p><div className="choice source"><select value={provider} onChange={e=>setProvider(e.target.value as 'scopus'|'wos')}><option value="scopus">Scopus</option><option value="wos">Web of Science</option></select><select value={institution} onChange={e=>setInstitution(e.target.value)}><option>UFRGS</option><option>ITA</option></select></div><label>API Key<input type="password" value={key} onChange={e=>setKey(e.target.value)} autoComplete="off" /></label><div className="actions"><button className="primary" onClick={save}>Salvar credencial</button><button className="secondary" onClick={validate}>Testar conexão</button></div><div className="status-grid"><span>Estado</span><b className="status">{status}</b></div>{message&&<p className="muted">{message}</p>}<p className="copy"><a href="https://dev.elsevier.com/" target="_blank" rel="noreferrer">Obter API Key Scopus</a> · <a href="https://developer.clarivate.com/" target="_blank" rel="noreferrer">Web of Science</a> · <a href="https://www.periodicos.capes.gov.br/" target="_blank" rel="noreferrer">Portal CAPES</a></p></section>;
}

function Info({title,children}:{title:string;children:React.ReactNode}) { return <section className="panel narrow"><p className="eyebrow">LCR RESEARCH HUB</p><h2>{title}</h2><div className="copy">{children}</div></section> }
function ResearchFlow({step,setStep,draft,update,queries,modal,setModal,addKeyword,toggleSource,save,saved}:{step:number;setStep:(n:number)=>void;draft:ResearchDraft;update:(p:Partial<ResearchDraft>)=>void;queries:{scopus:string;webOfScience:string};modal:boolean;setModal:(v:boolean)=>void;addKeyword:(v:string)=>void;toggleSource:(s:SourceKey)=>void;save:()=>void;saved:boolean}) {
 const labels=['Metodologia','Identificação','Palavras-chave','Equações','Bases','Executar pesquisa'];
 return <section className="panel"><div className="stepper">{labels.map((x,i)=><button className={i===step?'active':''} key={x} onClick={()=>i<=step&&setStep(i)}><span>{i+1}</span>{x}</button>)}</div>
 {step===0&&<div className="flow"><h2>Qual metodologia de revisão bibliográfica você deseja utilizar?</h2><div className="choice selected"><div><strong>Revisão cienciométrica</strong><small>Disponível na V1</small></div><button className="info" onClick={()=>setModal(true)} aria-label="Informações sobre revisão cienciométrica">i</button></div><div className="choice disabled"><div><strong>Revisão sistemática</strong><small>Em breve</small></div></div><div className="choice disabled"><div><strong>Revisão narrativa</strong><small>Em breve</small></div></div><button className="primary next" onClick={()=>setStep(1)}>Continuar</button>{modal&&<div className="modal-backdrop" onClick={()=>setModal(false)}><div className="modal" role="dialog" aria-modal="true" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setModal(false)}>×</button><h3>O que é cienciometria?</h3><p>A cienciometria é o estudo quantitativo da produção científica. Utiliza publicações, citações, autores, instituições, palavras-chave e relações entre áreas para investigar a evolução e a estrutura da atividade científica.</p><p>Na V1, o aplicativo automatiza a coleta de metadados como preparação para análises posteriores.</p></div></div>}</div>}
 {step===1&&<div className="flow"><h2>Identifique sua pesquisa</h2><label>Nome da pesquisa<input value={draft.name} onChange={e=>update({name:e.target.value})} placeholder="Ex.: IA e decisão naturalista" /></label><label>Pergunta central<textarea value={draft.question} onChange={e=>update({question:e.target.value})} placeholder={demoQuestion}/></label><div className="nav-actions"><button className="secondary" onClick={()=>setStep(0)}>Voltar</button><button className="primary" onClick={()=>setStep(2)}>Continuar</button></div></div>}
 {step===2&&<div className="flow"><h2>Quais palavras-chave fazem parte da pesquisa?</h2><KeywordEditor keywords={draft.keywords} addKeyword={addKeyword} update={update}/><div className="nav-actions"><button className="secondary" onClick={()=>setStep(1)}>Voltar</button><button className="primary" onClick={()=>setStep(3)}>Continuar</button></div></div>}
 {step===3&&<div className="flow"><h2>Construa a equação de busca</h2><p className="muted">A conversão é determinística e transparente. Você pode editar a expressão antes de confirmar.</p><label>Equação personalizada<textarea value={draft.expression} onChange={e=>update({expression:e.target.value})} placeholder={'("naturalistic decision making" OR "sensemaking")\nAND\n("artificial intelligence" OR "decision support")'} /></label><div className="query-grid"><label>Scopus<textarea value={draft.scopusQuery || queries.scopus} onChange={e=>update({scopusQuery:e.target.value})}/></label><label>Web of Science<textarea value={draft.webOfScienceQuery || queries.webOfScience} onChange={e=>update({webOfScienceQuery:e.target.value})}/></label></div><div className="nav-actions"><button className="secondary" onClick={()=>setStep(2)}>Voltar</button><button className="primary" onClick={()=>setStep(4)}>Confirmar equações</button></div></div>}
 {step===4&&<div className="flow"><h2>Em quais bases científicas você deseja realizar esta pesquisa?</h2><SourceChoice label="Scopus" active={draft.sources.includes('scopus')} onClick={()=>toggleSource('scopus')} /><SourceChoice label="Web of Science · Core Collection" active={draft.sources.includes('wos')} onClick={()=>toggleSource('wos')} /><SourceChoice label="IEEE Xplore" disabled /><SourceChoice label="PubMed" disabled /><SourceChoice label="arXiv" disabled /><div className="nav-actions"><button className="secondary" onClick={()=>setStep(3)}>Voltar</button><button className="primary" disabled={!draft.sources.length} onClick={()=>setStep(5)}>Continuar</button></div></div>}
 {step===5&&<div className="flow"><h2>Destino e preparação</h2><label>Pasta do Google Drive<input value={draft.driveFolder} onChange={e=>update({driveFolder:e.target.value})} placeholder="Cole o link da pasta autorizada (backend local)" /></label><div className="notice"><strong>Próxima etapa</strong><span>O backend local validará OAuth do Google, credenciais institucionais e conectividade antes de executar consultas reais.</span></div>{saved&&<div className="success">Pesquisa salva no histórico local. Nenhuma consulta externa foi executada.</div>}<div className="nav-actions"><button className="secondary" onClick={()=>setStep(4)}>Voltar</button><button className="primary" onClick={save}>Salvar pesquisa preparada</button></div></div>}
 </section>
}
function KeywordEditor({keywords,addKeyword,update}:{keywords:string[];addKeyword:(v:string)=>void;update:(p:Partial<ResearchDraft>)=>void}) { const [value,setValue]=useState(''); return <div><div className="tags">{keywords.map(k=><button key={k} className="tag" onClick={()=>update({keywords:keywords.filter(x=>x!==k)})}>{k} ×</button>)}</div><div className="tag-input"><input value={value} onChange={e=>setValue(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){addKeyword(value);setValue('')}}} placeholder="Digite uma palavra-chave e pressione Enter"/><button className="secondary" onClick={()=>{addKeyword(value);setValue('')}}>Adicionar</button></div>{keywords.length===0&&<button className="sample" onClick={()=>update({keywords:demoKeywords})}>Usar exemplo</button>}</div> }
function SourceChoice({label,active=false,disabled=false,onClick}:{label:string;active?:boolean;disabled?:boolean;onClick?:()=>void}) { return <button className={`choice source ${active?'selected':''} ${disabled?'disabled':''}`} disabled={disabled} onClick={onClick}><span className={`checkbox ${active?'checked':''}`}>{active?'✓':''}</span><strong>{label}</strong>{disabled&&<small>Em breve</small>}</button> }