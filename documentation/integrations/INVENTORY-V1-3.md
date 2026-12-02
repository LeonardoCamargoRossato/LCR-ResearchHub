# Inventário de conectores v1.3

O snapshot no aplicativo contém todas as 31 entradas do inventário de 01/12/2026, na ordem da interface solicitada. O diagnóstico histórico do inventário aparece separado do estado de autenticação e de metadados da execução atual. Os dados históricos refletem as amostras indicadas na origem. Uma resposta válida com zero registros comprova formato e acesso à busca, mas não confirma cobertura de metadados.

## Implementados localmente

| Grupo | Conectores | Evidência e restrições |
|---|---|---|
| Principais | Scopus, Springer Nature Meta V2, IEEE Xplore, NASA ADS / SciX, Springer Nature Open Access, Web of Science Starter, OpenAlex, DOAJ | Todos os oito têm adaptadores. Scopus Search e Abstract Retrieval têm permissões independentes. WoS Starter não fornece resumos. IEEE usa querytext documentado; boolean_text não foi homologado. Springer Meta e OA usam chaves e endpoints separados. Seus Booleanos ficam como não homologados. |
| Complementares com resumos | arXiv, PubMed, Europe PMC, PLOS, APS Harvest OA, Semantic Scholar Artigos | arXiv é uma fonte de pré-prints. APS oferece recuperação de um DOI APS no aplicativo e não entra em pesquisas temáticas. PubMed retorna metadados originais via EFetch. Semantic Scholar usa Bulk Boolean e respeita bloqueios de quota. PLOS usa metadados Solr. |
| Complementares com resumos limitados | Crossref, J-STAGE | Crossref é aproximação bibliográfica e aceita ISSN. J-STAGE faz busca aproximada por termos do título e trata ERR_001 com entrada vazia como sucesso sem registros. |

## Pendentes ou indisponíveis

- **Com evidência histórica, adaptador ainda pendente:** PubMed Central, OpenAIRE Graph, INSPIRE-HEP, ERIC, OSTI.GOV e zbMATH Open.
- **Recuperação ou autorização limitada:** SciELO ArticleMeta permanece visível como recuperação por PID ou coleção e sem consulta temática. CORE aguarda integração e confirmação de acesso. APS por coleção e período ainda não está disponível; a versão atual implementa a consulta individual por DOI.
- **Fora do seletor de artigos:** ScienceDirect, Web of Science Expanded, DBLP, Semantic Scholar Patentes, Web of Science Journals, Web of Science Researchers e InCites Document Level Metrics. As fontes técnicas são exibidas sem consulta automática. Expanded permanece no código legado para perfis já autorizados, separado da disponibilidade indicada no inventário.
- **zbMATH:** o 404 específico de ausência de resultados consta no inventário, mas o adaptador e esse tratamento ainda não estão integrados. O texto editorial de zbMATH não será tratado automaticamente como resumo original.

A execução atual usa mocks nos testes. O ambiente não resolveu hosts externos de aquisição e não acessou o chaveiro local para homologar. As evidências do inventário, inclusive Springer Meta/OA, SciX, DOAJ, PLOS e J-STAGE, não equivalem à homologação deste build ou do perfil em uso. Cinco modalidades são reservadas no contrato. A v1.3 emite Boolean unverified, Approximate search, Metadata retrieval e Unsupported query. Boolean strict exige homologação de equivalência e não é emitida na configuração atual.

## Fontes técnicas consultadas

[Inventário oficial](https://docs.google.com/spreadsheets/d/1I-GAolBgDHn0Fas7E1c7rfL1DVGsWAqjOjs6B6eMrh8/edit) · [NASA ADS / SciX](https://adsabs.github.io/scixhelp/api-scix/) · [Springer OA](https://dev.springernature.com/docs/api-endpoints/open-access/) · [APS Harvest](https://harvest.aps.org/docs/harvest-api) · [J-STAGE](https://www.jstage.jst.go.jp/static/pages/JstageServices/TAB3/-char/en) · [DOAJ](https://doaj.org/api/) · [PLOS](https://api.plos.org/solr/search-fields/)
