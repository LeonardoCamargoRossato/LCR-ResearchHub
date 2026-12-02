// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from './App';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const health = {service:'lcr-research-hub',status:'ok',runtime:'local',version:'1.3.0',session:'fixture',build:'test'};
const connections = {
  scopus:{configured:false,state:'Não configurado',institution:'UFRGS',mode:'starter',remembered:false},
  wos:{configured:false,state:'Não configurado',institution:'UFRGS',mode:'starter',remembered:false},
};

afterEach(() => { vi.unstubAllGlobals(); localStorage.clear(); });

describe('fluxo local', () => {
  it('reconhece o backend, abre configurações e mantém equações independentes', async () => {
    let openAlexVerified = false;
    vi.stubGlobal('fetch', vi.fn(async (path: string) => {
      if (path.includes('/openalex/validate')) openAlexVerified = true;
      const providers = [
        {id:'scopus', group:'primary', selectable:true, credentials_configured:true, name:'Scopus', filename:'Scopus', authentication:'key + optional institutional token'},
        {id:'wos', group:'primary', selectable:true, credentials_configured:true, name:'Web of Science', filename:'WebOfScience', authentication:'key'},
        {id:'arxiv', group:'complementary_abstracts', selectable:true, name:'arXiv', filename:'arXiv', authentication:'none'},
        {id:'crossref', group:'complementary_limited', selectable:true, name:'Crossref', filename:'Crossref', authentication:'none'},
        {id:'openalex', group:'primary', selectable:openAlexVerified, name:'OpenAlex', implementation:'implemented', live_validated:openAlexVerified},
      ];
      const payload = path.endsWith('/health') ? health : path.endsWith('/providers') ? {providers} : path.endsWith('/projects') ? [] :
        path.endsWith('/convert') ? {providers: {scopus:{query:'TITLE-ABS-KEY(quantum)'}, wos:{query:'TS=(quantum)'},
          arxiv:{query:'all:quantum'}, openalex:{query:'quantum'}, crossref:{query:'quantum sensing', warning:'Approximate Crossref query'}}} :
        path.includes('/scopus/validate') ? {...connections.scopus, state:'Conectado com limitações', reasons:['Starter fornece metadados básicos conforme o plano.']} :
        path.includes('/wos/validate') ? {...connections.wos, state:'Conectado'} : connections;
      return new Response(JSON.stringify(payload));
    }));
    const node = document.createElement('div');
    document.body.append(node);
    const root = createRoot(node);
    const click = async (label: string) => {
      const button = [...node.querySelectorAll('button')].find(e => e.textContent === label);
      expect(button, label).toBeTruthy();
      await act(async () => { button?.click(); });
    };
    try {
      await act(async () => { root.render(<App/>); });
      expect(node.textContent).toContain('Local application — backend connected');
      const language = node.querySelector<HTMLSelectElement>('[aria-label="Language"]')!;
      async function selectLanguage(value: string) {
        await act(async () => {
          language.value = value;
          language.dispatchEvent(new Event('change', {bubbles: true}));
        });
      }
      await selectLanguage('pt');
      expect(node.textContent).toContain('Aplicação local — backend conectado');
      expect(localStorage.getItem('lcr-language')).toBe('pt');
      await selectLanguage('en');
      expect(node.textContent).not.toContain('Baixar LCR Research Hub');
      await click('⋮');
      await click('API connections');
      expect(node.querySelectorAll('input[type=password]').length).toBe(3);
      const [scopus, wos] = node.querySelectorAll('form');
      await act(async () => { [...scopus.querySelectorAll('button')].find(b => b.textContent === 'Test connection')!.click(); });
      await act(async () => { [...wos.querySelectorAll('button')].find(b => b.textContent === 'Test connection')!.click(); });
      expect(scopus.dataset.outcome).toBe('limited');
      expect(scopus.textContent).toContain('Starter provides basic metadata under your plan.');
      expect(wos.dataset.outcome).toBe('success');
      await click('Back to research');
      await click('Continue');
      const name = node.querySelector('input')!;
      await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(name, 'My research');
        name.dispatchEvent(new Event('input', {bubbles:true}));
      });
      await click('Example Text Fields');
      expect(name.value).toBe('My research');
      expect(node.querySelector('textarea')!.value).toContain('How does artificial intelligence');
      await click('Continue');
      await act(async () => {
        const paste = new Event('paste', {bubbles: true, cancelable: true});
        Object.defineProperty(paste, 'clipboardData', {
          value: {getData: () => '1. Quantum Computing\n• Quantum Sensing; Operational Excellence, Quantum Computing'},
        });
        node.querySelector('[aria-label="Keywords"]')!.dispatchEvent(paste);
      });
      expect([...node.querySelectorAll('.tag')].map(tag => tag.textContent)).toEqual([
        'Quantum Computing ×', 'Quantum Sensing ×', 'Operational Excellence ×',
      ]);
      await click('Example Text Fields');
      expect(node.querySelectorAll('.tag')).toHaveLength(3);
      await click('Continue');
      await click('Example Text Fields');
      const inputs = node.querySelectorAll('textarea');
      expect(inputs).toHaveLength(1);
      expect(inputs[0].value).toContain('naturalistic decision making');
      await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(inputs[0], 'quantum AND sensing');
        inputs[0].dispatchEvent(new Event('input', {bubbles:true}));
      });
      await click('Example Text Fields');
      expect(inputs[0].value).toBe('quantum AND sensing');
      await click('Confirm queries');
      expect(node.textContent).toContain('arXiv');
      expect(node.textContent).toContain('Primary Scientific Databases');
      expect(node.textContent).toContain('Complementary databases with abstracts');
      expect([...node.querySelectorAll('label')].find(l => l.textContent === 'Journal Articles Only')!.querySelector('input')!.checked).toBe(true);
      expect([...node.querySelectorAll('label')].find(l => l.textContent === 'OpenAlex')!.querySelector('input')!.disabled).toBe(true);
      const openAlex = [...node.querySelectorAll('label')].find(l => l.textContent === 'OpenAlex')!.closest('article')!;
      await act(async () => { openAlex.querySelector('button')!.click(); });
      expect([...node.querySelectorAll('label')].find(l => l.textContent === 'OpenAlex')!
        .closest('article')!.classList.contains('database-primary')).toBe(true);
      const groups = [...node.querySelectorAll('.database-group')];
      expect(groups).toHaveLength(3);
      const toggleAll = (index: number) => groups[index].querySelector<HTMLInputElement>('input')!;
      const scopusCheckbox = [...groups[0].querySelectorAll('label')].find(l=>l.textContent==='Scopus')!.querySelector('input')!;
      await act(async () => { scopusCheckbox.click(); });
      expect(toggleAll(0).indeterminate).toBe(true);
      await act(async () => { toggleAll(0).click(); toggleAll(1).click(); toggleAll(2).click(); });
      expect(toggleAll(0).checked).toBe(true);
      await click('Continue');
      expect(node.textContent).toContain('TITLE-ABS-KEY(quantum)');
      expect(node.textContent).toContain('Approximate Crossref query');
      expect(node.textContent).toContain('Run the approximate queries shown above.');
      expect(node.textContent).toContain('Test search');
      expect(node.textContent).toContain('Configure access');
    } finally {
      await act(async () => { root.unmount(); });
      node.remove();
    }
  });
});
