# Entrega Builder Codex — motor local multibases

Branch `feat/local-multibase-acquisition`, com base no commit do ZIP instalado, `ed6e2f2c491a03472fb3fe71a0d4b28dc37fc70f`. A branch do protótipo do Builder online e a main divergiam dessa base. A tarefa preserva a API do runtime instalado, aceita aliases do protótipo e registra as mudanças de contrato para integração.

Ambiente conferido: Python 3.12.3, FastAPI 0.115.6, Uvicorn 0.34.0, HTTPX 0.28.1, SQLite 3.45.1, React 18.3.1, TypeScript 5.9.3 e Vite 6.4.6. Sem alteração de dependências.

Verificação local:

- `cd code && npm run build` e `npm test -- --maxWorkers=2 --minWorkers=1` (3 testes).
- `cd code && .venv/bin/python -m unittest discover -s backend/tests -v` (11 testes).
- ZIP público gerado a partir da lista permitida e validado com `python3 -m zipfile -t`.
- Testes HTTP com MockTransport cobrem os oito provedores. O teste Cienciometria cria quatro equações, valida credenciais em lote, testa cache, executa duas equações, recupera ZIP e XLSX sem chamadas novas e repete somente a base que falhou. Outro teste executa os oito conectores simultaneamente com amostras sintéticas.
- A instalação limpa em diretório temporário parou em `pip install`, sem acesso ao índice para baixar FastAPI. A suíte usou o ambiente já instalado. O ambiente também falhou ao resolver os hosts públicos de Crossref e arXiv. Sem validação ao vivo ou verificação de licença institucional.
- O runtime lançou o Uvicorn na porta 8765. O contrato de saúde e a autorização foram exercitados por transporte ASGI.
- A publicação Pages, a verificação em Linux Mint com Zenity e chaveiro e a validação com o Builder online dependem da integração e revisão.

Veja [inventário, contrato e segurança](../integrations/MULTIBASE.md) e [decisão de arquitetura](../decision-archive/ADR-004-local-multibase.md).

A colagem de listas na etapa Palavras-chave cria uma tag por termo separado por linha, vírgula, ponto e vírgula ou tabulação. O teste React cobre listas com marcadores, termos compostos e duplicatas.

## Aquisição bruta

Modo de teste usa a equação do pesquisador, com teto de dez registros por base. A coleta preserva duplicatas e lacunas, habilita Scopus META_ABS por DOI no perfil autorizado, adiciona PubMed EFetch e publica relatórios de cobertura e HTTP. O diagnóstico Scopus local ficou bloqueado por DNS e indisponibilidade de credencial autorizada nesse ambiente. Veja o [contrato de aquisição bruta](../integrations/RAW-ACQUISITION.md).

## Interface bilíngue

A interface abre em inglês e guarda a seleção de português neste navegador. Os exemplos de identificação, palavras-chave e equações preenchem somente campos vazios. Os testes de conexão mostram sucesso em verde e acesso parcial em amarelo com os motivos do diagnóstico. O resultado descreve as operações testadas e a modalidade configurada. O formato dos dados e dos relatórios de aquisição continua compatível com a entrega anterior.

A etapa Equações recebe uma única expressão original. A execução mostra automaticamente as traduções de todas as bases selecionadas, inclusive no modo de teste. A confirmação de adaptações aproximadas é verificada no navegador e na API.

A seleção agrupa quatro bases primárias e complementares ativas ou pendentes. O modo padrão aplica filtros nativos de periódicos e mantém arXiv como pré-print separado. OpenAlex foi implementado com cursor, resumo reconstruído a partir do índice original e verificação de orçamento gratuito por página. Veja [estados reais, filtros e permissões](../integrations/PROVIDER-PRIORITIES.md).

## v1.3.0 — Multi-API Acquisition Engine

Catálogo de 31 APIs, três cards, credenciais locais e filtros estruturados. Checkpoints atomizam registros e continuidade por página; planilhas incrementais e rodadas retomáveis mantêm o histórico, sem executar novamente fontes concluídas. Consulte [instalação e exemplo](../installation/LOCAL-RUNTIME-V1-3.md), [arquitetura](../decision-archive/ADR-005-file-backed-acquisition.md) e [inventário e pendências](../integrations/INVENTORY-V1-3.md).
