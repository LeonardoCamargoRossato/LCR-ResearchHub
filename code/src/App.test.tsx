// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from './App';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const health = {service:'lcr-research-hub',status:'ok',runtime:'local',version:'1.2.0',session:'fixture',build:'test'};
const connections = {
  scopus:{configured:false,state:'Não configurado',institution:'UFRGS',mode:'starter',remembered:false},
  wos:{configured:false,state:'Não configurado',institution:'UFRGS',mode:'starter',remembered:false},
};

afterEach(() => vi.unstubAllGlobals());

describe('fluxo local', () => {
  it('reconhece o backend, abre configurações e mantém equações independentes', async () => {
    vi.stubGlobal('fetch', vi.fn(async (path: string) => {
      const providers = [
        {id:'scopus', name:'Scopus', filename:'Scopus', authentication:'key + optional institutional token'},
        {id:'wos', name:'Web of Science', filename:'WebOfScience', authentication:'key'},
        {id:'arxiv', name:'arXiv', filename:'arXiv', authentication:'none'},
      ];
      const payload = path.endsWith('/health') ? health : path.endsWith('/providers') ? {providers} : path.endsWith('/projects') ? [] : connections;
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
      expect(node.textContent).toContain('Aplicação local — backend conectado');
      expect(node.textContent).not.toContain('Baixar LCR Research Hub');
      await click('⋮');
      await click('Configurações de acesso');
      expect(node.querySelectorAll('input[type=password]').length).toBe(3);
      await click('Voltar à pesquisa');
      await click('Continuar');
      await click('Continuar');
      await act(async () => {
        const paste = new Event('paste', {bubbles: true, cancelable: true});
        Object.defineProperty(paste, 'clipboardData', {
          value: {getData: () => '1. Quantum Computing\n• Quantum Sensing; Operational Excellence, Quantum Computing'},
        });
        node.querySelector('[aria-label="Palavras-chave"]')!.dispatchEvent(paste);
      });
      expect([...node.querySelectorAll('.tag')].map(tag => tag.textContent)).toEqual([
        'Quantum Computing ×', 'Quantum Sensing ×', 'Operational Excellence ×',
      ]);
      await click('Continuar');
      const inputs = node.querySelectorAll('textarea');
      const wosBefore = inputs[2].value;
      await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(inputs[1], 'TITLE-ABS-KEY(test)');
        inputs[1].dispatchEvent(new Event('input', {bubbles:true}));
      });
      expect(inputs[1].value).toBe('TITLE-ABS-KEY(test)');
      expect(inputs[2].value).toBe(wosBefore);
      await click('Confirmar equações');
      expect(node.textContent).toContain('arXiv');
      await click('Continuar');
      expect(node.textContent).toContain('Teste de integração');
      expect(node.textContent).toContain('Configurar acesso');
    } finally {
      await act(async () => { root.unmount(); });
      node.remove();
    }
  });
});
