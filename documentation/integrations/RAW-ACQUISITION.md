# Aquisição de metadados científicos

O modo de teste executa a equação selecionada com limite de dez resultados por base. As consultas de demonstração são usadas apenas na validação explícita de conexão. O motor preserva repetições e registros sem DOI ou identificador. A extração de colunas bibliográficas é rastreável aos endpoints de origem. A aplicação não consulta outras bases para completar um registro.

## Scopus

O arquivo anterior acessível continha dez registros com DOI. A resolução de DNS de `api.elsevier.com` falhou e Secret Service/KWallet não estava disponível neste ambiente. Nenhuma requisição autenticada saiu, portanto o diagnóstico não tem HTTP, quota real, confirmação de permissão ou observação de resumo. O 401 de coleta anterior é evidência informada pelo operador. Uma busca bem-sucedida não confirma acesso ao endpoint de detalhe nem à visão solicitada.

- Search API descobre registros via `/content/search/scopus` com visão STANDARD.
- Abstract Retrieval consulta `/content/abstract/doi/{doi}?view=META_ABS` com a mesma chave e o InstToken, se concedido. Quando o registro não tem DOI utilizável, admite o EID do mesmo registro.
- BASIC e META oferecem conjuntos menores de campos. META_ABS inclui o resumo disponível. FULL oferece metadados mais ricos, que podem incluir referências, e pode exigir permissão adicional. O perfil usa `allow_enrichment: true` para habilitar o detalhe e `scopus_full: true` para solicitar FULL com autorização. Uma recusa da API não prova, por si só, ausência de acesso institucional ou de InstToken.
- A aplicação conserva os resultados da busca quando o detalhe falha, agrega HTTP e quota por endpoint e interrompe tentativas após rejeição de credencial/permissão ou esgotamento da quota. O resumo de Search tem precedência se já estiver presente.

[Endpoint oficial](https://dev.elsevier.com/documentation/AbstractRetrievalAPI.wadl) · [Matriz de visões](https://dev.elsevier.com/sc_abstract_retrieval_views.html) · [Chaves e quotas](https://dev.elsevier.com/api_key_settings.html) · [Política acadêmica](https://dev.elsevier.com/academic_research_scopus.html)

Para repetir o diagnóstico no Linux, a partir da raiz do projeto:

```bash
code/.venv/bin/python code/scripts/diagnose-scopus.py /caminho/Scopus.csv --authorized
```

O script usa a chave do chaveiro ou solicita entrada oculta em terminal interativo. Registra apenas posição no CSV, status, disponibilidade do resumo, mensagem segura e quota retornada. Para testar outras visões autorizadas, indique `--view BASIC`, `META` ou `FULL`. Cada execução pode consumir até dez chamadas de detalhe, além das retentativas de transporte contabilizadas. A execução para na primeira recusa de acesso, limite de quota ou erro de rede. O script não exibe o DOI ou o corpo retornado.

## Demais bases

| Base | Forma de aquisição e limite relevante |
| --- | --- |
| Web of Science | Expanded requer chave com produto habilitado. A busca fornece metadados detalhados autorizados. Referências são opcionais pelo endpoint próprio. Starter oferece cobertura menor. [Clarivate](https://developer.clarivate.com/apis/wos) |
| IEEE Xplore | Metadata API exige chave. A situação sem credencial continua explícita no perfil e na aquisição. Os termos indexados e, quando retornados, os termos do autor são exportados. [IEEE](https://developer.ieee.org/docs/read/Metadata_API_details) |
| Springer Nature | O endpoint Meta exige chave e produto habilitado. Campos retornados podem variar por plano. [Springer Nature](https://dev.springernature.com/docs/api-endpoints/metadata-api/) |
| PubMed | ESearch encontra PMIDs e EFetch devolve metadados XML em lote, com chave opcional e janela de 10.000 posições por equação. Resumos podem ter direitos de terceiros. [NCBI E-utilities](https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/) |
| Crossref | A API pública preserva DOI, referências depositadas e o resumo do registro quando fornecido. Direitos sobre resumos podem pertencer a terceiros. [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) |
| arXiv | API Atom pública, com resumo do registro e intervalo de três segundos. O código registra limites de paginação. [arXiv](https://info.arxiv.org/help/api/user-manual.html) |
| Semantic Scholar | Graph Bulk usa chave opcional e total estimado. Preserva o resumo retornado e as contagens fornecidas. A expansão paginada de referências pode ser habilitada na pesquisa. [AI2](https://api.semanticscholar.org/api-docs/graph) |
| Europe PMC | REST pública com `resultType=core`. A coleta distingue HTTP inesperado, resposta sem registros e resposta estruturalmente inválida. Referências podem ser coletadas pelo endpoint dedicado. [Europe PMC](https://europepmc.org/RestfulWebService) |

As nove integrações têm testes sintéticos. A cobertura contratual, a exportação e a redistribuição dependem da licença da base, do artigo e do perfil. Neste ambiente não houve validação ao vivo, inclusive para IEEE Xplore e Europe PMC.

## Contrato para o Builder online

A interface pode ler `progress.<provider>.acquisition` para contagens de resumos iniciais, complementares do mesmo provedor, ausentes, DOI presente/ausente e falhas de detalhe. `endpoints` agrega URLs sem identificadores sensíveis, contagem de tentativas, status e quota. Os artefatos incluem `relatorio-aquisicao.json` e `relatorio-tecnico.json`, além do manifesto, das equações e dos CSVs. A coluna `missing_fields` acompanha cada linha. Os campos adicionais têm proveniência própria.

Para exportar o payload nativo por registro, envie `preserve_raw: true` ao criar a pesquisa junto com a confirmação de retenção. JSON é armazenado como objeto original e XML como subárvore serializada. Isso não inclui o envelope HTTP, cabeçalhos ou bytes integrais da página. A opção depende de autorização para retenção e exportação do payload. Envie `retrieve_references: true` para consultar referências de Semantic Scholar e Europe PMC diretamente no provedor, quando a licença e a quota permitirem. O frontend oferece o seletor FULL no perfil Scopus quando o acesso a Abstract Retrieval está marcado. Os controles de payload bruto e referências complementares continuam disponíveis pela API.

A autenticação via CAPES não confirma a concessão da Abstract Retrieval API. A Elsevier informa que partes da marcação do resumo completo só estão disponíveis em XML. O adaptador Scopus atual solicita JSON e preserva os dados entregues nesse formato. A coleta em XML e a validação da matriz de visões com o perfil institucional ficam pendentes.

## Uma equação para todas as bases

Na etapa Equações, informe só a expressão original. A tela de execução consulta `POST /api/research/convert` e mostra a consulta gerada por provedor em todos os modos. O campo `warning` indica adaptação aproximada. A API exige `allow_approximate: true` para executar essas consultas e guarda o aviso no manifesto. Consultas nativas importadas sem expressão original continuam aceitas.

IEEE Xplore e Semantic Scholar recebem suas próprias formas de operadores booleanos. Crossref recebe termos bibliográficos e Springer Nature usa a busca Meta por palavras-chave quando a expressão não tem tradução verificada. Nas adaptações aproximadas, termos negados e restrições não representáveis podem ficar fora da consulta. As coberturas dos campos também variam entre as bases.

[IEEE Xplore](https://developer.ieee.org/docs/read/metadata_api_details/Leveraging_Boolean_Logic) · [Semantic Scholar](https://api.semanticscholar.org/api-docs/graphs) · [Crossref](https://community.crossref.org/t/advanced-set-boolean-operators/4596) · [Springer Nature](https://dev.springernature.com/docs/api-endpoints/meta-api/)
