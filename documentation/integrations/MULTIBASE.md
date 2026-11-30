# Motor local multibases

## Inventário de origem

| Referência recuperada | Aplicação no projeto |
| --- | --- |
| ZIP Linux v1.2.0 e BUILD_ID `ed6e2f2c491a03472fb3fe71a0d4b28dc37fc70f` | Referência do runtime instalado, proteção de loopback, adaptadores Scopus e WoS, histórico, seleção de pasta e Excel. |
| [PR 6, Builder local](https://github.com/LeonardoCamargoRossato/LCR-ResearchHub/pull/6) e [ADR-003](../decision-archive/ADR-003-scientific-local-runtime.md) | Contrato local, fixtures sintéticas, testes, políticas de retenção e distribuição. |
| [Branch do Builder online](https://github.com/LeonardoCamargoRossato/LCR-ResearchHub/tree/feat/v1-2-scientific-api-integration) | Protótipo com as mesmas bases, pesquisa, conexões, SQLite e exportação. O contrato atual usa a sessão, progresso por base e autorizações opacas do runtime local. |
| `APIServiceAgreement.pdf` e `TDM-Statement_2026.pdf`, cópias locais em `documentation/documentation-api/doc-api-scopus/` | Acordo de serviço API e escopo acadêmico autorizado da declaração TDM. Confirmar com a instituição quais termos regem a coleta e a retenção em Scopus. |
| [Padrão de organização LCR](https://docs.google.com/document/d/1mnoxV1gak5x_kX6KclcEH7PEN8QzYU3dX4JNzHUYHwI/edit) | Diretriz v1.3 consultada pelo Google Drive. Sustenta a organização incremental, o vínculo entre nome legível e identificador estável e a verificação de referências no Quality Gate. |

O diagnóstico existente usa a frase “naturalistic decision making”. Os arquivos recuperados não citam artigos específicos nem bibliotecas independentes de busca. HTTPX atende REST, ElementTree lê Atom, keyring acessa o chaveiro, openpyxl gera Excel e a biblioteca padrão gera CSV, ZIP e histórico SQLite. Vínculos adicionais com artigos ou repositórios do planejamento original dependem do material do Planner.

## Capacidades implementadas

| ID | Endpoint e formato | Acesso | Conversão e paginação | Validação |
| --- | --- | --- | --- | --- |
| scopus | `api.elsevier.com/content/search/scopus`, JSON | Chave e, quando concedido, token institucional | TITLE-ABS-KEY, TITLE, ABS, KEY, PUBYEAR; AND, OR, AND NOT; cursor, offset de contingência até 5.000 posições | Mock. Acesso real e retenção dependem dos termos e do perfil. [Elsevier](https://dev.elsevier.com/scopus.html) |
| wos | `api.clarivate.com/apis/wos-starter/v1/documents` ou `/api/wos`, JSON | Chave e produto habilitado | TS, TI, AB, AK, PY; Booleanos; página Starter ou offset Expanded, teto conservador de 100.000 na Starter | Mock. Campos, quota e direitos variam por licença. [Clarivate](https://developer.clarivate.com/apis/wos-starter) |
| ieee_xplore | `ieeexploreapi.ieee.org/api/v1/search/articles`, JSON | Chave emitida pela IEEE | `querytext`; expressão complexa em sintaxe nativa revisada; offset e teto conservador de 2.000 posições | Mock. Credencial, limites e termos de reutilização dependem do plano. [IEEE](https://developer.ieee.org/docs/read/Metadata_API_details) |
| semantic_scholar | `api.semanticscholar.org/graph/v1/paper/search/bulk`, JSON | Chave opcional; acesso público sujeito a limitação | Consulta nativa em `query`; token; total estimado, término pelo cursor | Mock. Aplicam-se os termos da API; disponibilidade sem chave depende de demanda. [AI2](https://api.semanticscholar.org/api-docs/graph) |
| springer_nature | `api.springernature.com/meta/v2/json`, JSON | Chave do produto Metadata | Consulta em `q`; offset `s` e tamanho `p` | Mock. Termos e quota do plano precisam de confirmação. [Springer Nature](https://dev.springernature.com/docs/api-endpoints/metadata-api/) |
| arxiv | `export.arxiv.org/api/query`, Atom | Público | all, ti e abs; AND, OR, AND NOT; offset, 3 segundos entre solicitações, teto de 30.000 | Mock. Direitos dos metadados e dos artigos devem ser verificados separadamente. [Manual arXiv](https://info.arxiv.org/help/api/user-manual.html) |
| crossref | `api.crossref.org/works`, JSON | Público | Ranking bibliográfico; consulta nativa para revisão de semântica; cursor | Mock. A Crossref disponibiliza metadados publicamente; resumos podem ter direitos de terceiros. [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) |
| europe_pmc | `www.ebi.ac.uk/EuropePMC/webservices/rest/search`, JSON | Público | TITLE, ABSTRACT, KW, PUB_YEAR; Booleanos; cursor | Mock. Direitos de textos e metadados variam com a origem. [Europe PMC](https://europepmc.org/RestfulWebService) |

As buscas usam somente APIs de metadados. O catálogo reporta `live_validated: false` enquanto faltar evidência de integração real. O diagnóstico individual informa ao usuário se a conexão do perfil foi aceita naquele runtime.

## Avaliação das outras bases

| Base | Acesso identificado | Decisão |
| --- | --- | --- |
| OpenAlex | Works REST com chave e orçamento de API | Pendente de implementação e confirmação do orçamento autorizado. [OpenAlex](https://help.openalex.org/) |
| OpenCitations | Index REST por identificador | Adequado para relações de citação por DOI/OCI, sem busca bibliográfica booleana equivalente na Index API. [OpenCitations](https://api.opencitations.net/index/v2) |
| PubMed | NCBI E-utilities, busca e recuperação em duas operações | Candidato para conector próprio. Revisar limites de ESearch para PubMed e estratégia autorizada de partição. [NCBI](https://www.ncbi.nlm.nih.gov/books/NBK25501/) |
| Dimensions | DSL Analytics API com chave e token | Depende de acesso Analytics/API autorizado. [Dimensions](https://docs.dimensions.ai/dsl/) |
| CORE | API v3, autenticação por chave | Confirmar nível de serviço, direitos de redistribuição e disponibilidade de metadados. [CORE](https://core.ac.uk/services/api) |
| DOAJ | API pública de busca de artigos e periódicos | Candidato. Revisar licença dos metadados e paginação antes de implementar. [DOAJ](https://doaj.org/api/) |
| DataCite | REST público para registros DOI, com busca e cursor | Candidato. Definir cobertura e equivalência de campos para tipos além de artigos. [DataCite](https://support.datacite.org/docs/api) |
| DBLP | Search API pública de publicações | Candidato. Revisar limites de janela e uso da API. [DBLP](https://dblp.org/faq/How+to+use+the+dblp+search+API.html) |
| OpenAIRE | API de busca do Graph | Candidato. Confirmar autenticação para o volume pretendido e paginação. [OpenAIRE](https://graph.openaire.eu/docs/apis/search-api/) |
| Lens.org | Scholarly API com token | Depende de aprovação, termos e plano de acesso. [Lens](https://docs.api.lens.org/) |

## Contrato local

Inicialize pelo mesmo endereço do runtime. Leia `/api/health` e use `X-LCR-Session` nas demais rotas, incluindo `/api/openapi.json`.

| Operação | Rota |
| --- | --- |
| Catálogo | GET `/api/providers` na chave `providers`; os perfis legados continuam disponíveis |
| Conexões | GET `/api/connections`; POST `/api/connections/batch` aceita `providers`, `profiles` e `refresh` |
| Projetos e perguntas | GET/POST `/api/projects`, GET/POST `/api/projects/{project_id}/questions` |
| Prévia de equação | POST `/api/research/convert` com `expression` e `providers`; devolve consulta ou limitação por base |
| Equação | POST `/api/research` com as propriedades existentes e, opcionalmente, `project_id`, `question_id`, `folder_id` e `overrides` |
| Coleta e histórico | POST `/api/research/{id}/run`; GET `/api/research` e `/api/research/{id}/progress` |
| Cancelamento e versões | POST `/api/research/{id}/cancel`, `/retry` ou `/repeat` |
| Artefatos | GET `/api/research/{id}/artifacts/{name}` ou `/api/research/{id}/download/{provider}/{csv\|xlsx}` |
| Pasta local | POST `/api/storage/select-folder`; o identificador autorizado serve na criação ou POST `/api/research/{id}/save-run` |
| Excel e abertura | Rotas existentes `/export`, `/exports`, `/open-file` e `/open-folder` |

O parser diferencia palavras, frases, campos e operadores, com precedência NOT, AND e OR. Use `AND NOT` quando aparecer depois de uma condição positiva. O filtro bibliográfico estruturado implementado é `year:AAAA` nos provedores compatíveis. Outros filtros requerem consulta nativa. O manifesto registra a consulta executada, a versão e as limitações. A indexação dá significados diferentes a campos aparentemente equivalentes.

A branch online aceita `generic_expression`, `scopus_query`, `web_of_science_query`, `insttoken` e `api_mode`. O runtime aceita esses aliases de entrada. O formato de saída, o controle de sessão, o progresso assíncrono e a escolha de pasta seguem o contrato local acima. A integração do Builder online depende da atualização do cliente ao contrato vigente.

## Arquivos e colunas

A pasta escolhida recebe Projeto, Pergunta, Equação e Execução, com identificadores estáveis em cada nível. A cópia privada fica em `${XDG_DATA_HOME:-~/.local/share}/lcr-research-hub/runs/`. O ZIP contém os CSVs de uma única execução. Manifesto e equações ficam ao lado do ZIP. Os hashes SHA-256 cobrem os CSVs, o ZIP e o texto. O manifesto tem nome fixo e fica fora da própria lista de hashes.

- `provider`, `provider_record_id` e `doi` identificam a origem e o identificador bibliográfico.
- `title`, `authors`, `affiliations`, `publication_year`, `publication_date`, `journal` e `publisher` identificam a publicação.
- `abstract`, `keywords`, `document_type` e `language` descrevem o documento.
- `citation_count`, `references`, `issn`, `isbn`, `url` e `open_access` registram referências, circulação e acesso conforme cada base.
- `query_id` e `retrieval_date` identificam equação e instante UTC de coleta.
- Colunas legadas preservam campos já mapeados, como palavras-chave indexadas, Keywords Plus, áreas, país e links. `provider_fields` contém metadados extras mapeados pelo adaptador.
- Células vazias indicam ausência de valor. Listas e objetos usam JSON. Textos com prefixo interpretável como fórmula recebem apóstrofo. O arquivo usa UTF-8 com BOM.

## Segurança e limites

A API valida loopback, Host, Origin, contexto de navegação e sessão. URLs dos provedores são fixas. O seletor gráfico concede uma pasta por ID opaco. A escrita usa descritores sem seguir symlinks, verifica a identidade da raiz e publica um diretório com nome por execução. Arquivos gerados têm modo 0600. O SQLite registra histórico e caminhos. Chaves e tokens ficam em memória ou em Secret Service/KWallet quando disponível. Sem chaveiro válido, o perfil dura até encerrar o processo. A expiração de quinze minutos vale para o cache do diagnóstico, e o provedor pode recusar a chave a qualquer momento. Nenhum dos oito adaptadores tem fluxo OAuth implementado.

As requisições compartilham espaçamento por provedor e um pool de quatro workers. HTTP 429 e indisponibilidade temporária recebem retentativas limitadas. Esperas longas retornam um estado consultável. Quotas contratuais são aplicadas pelos provedores. A coleta em curso cancela ao fim da requisição atual. A persistência de metadados exige confirmação de retenção. Se os termos impuserem descarte, o operador precisa remover as cópias privadas e exportadas conforme a licença.

O volume de cada execução precisa caber em memória durante a coleta e serialização. Retomada após interrupção do processo começa numa nova execução. As APIs podem alterar a coleção enquanto se pagina. Resultados truncados, falhas e totais estimados têm indicadores próprios. As contagens descrevem a execução, sem deduplicação entre bases. A validação em desktop Linux com chaveiro e Zenity fica pendente.
