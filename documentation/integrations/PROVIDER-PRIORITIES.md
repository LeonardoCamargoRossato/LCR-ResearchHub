# Prioridades das bases e aquisição de periódicos

## Catálogo e validação

O seletor agrupa quatro bases primárias em azul e as complementares em ativas (verde) e pendentes (cinza). A cor do grupo descreve a seleção. O estado de conexão, credenciais, autenticação e validação de metadados aparece separadamente. Um diagnóstico com amostra aproveitável verifica a recuperação, inclusive quando certas operações do plano têm limitações. Trocar ou remover o perfil invalida a evidência. A disponibilidade dinâmica fica na sessão do backend. Credenciais lembradas continuam no chaveiro.

| Base | Seleção inicial | Autenticação e situação |
| --- | --- | --- |
| Scopus | Primária | Chave e, quando aplicável, acesso institucional ou InstToken. Search e Abstract Retrieval META_ABS/FULL separados. Entitlement e resumos reais ainda pendentes. |
| Web of Science | Primária | Novo perfil sugere Expanded. Starter continua disponível. Resumos e referências dependem do produto. |
| IEEE Xplore | Primária | Requer chave do portal Metadata API. Resolva o perfil ausente pelo formulário de acesso. |
| Springer Nature | Primária | Requer chave para Meta v2. A API pode exigir planos específicos para filtros. |
| arXiv | Complementar ativa | API pública. O CSV exclusivo `arXiv.csv` identifica registros como pré-prints. |
| Crossref | Complementar ativa | API pública. A seleção está disponível sem diagnóstico prévio. |
| OpenAlex | Complementar pendente | Requer chave e diagnóstico com amostra aproveitável. Limite diário gratuito verificado antes de cada página. |
| Semantic Scholar | Complementar pendente | Chave opcional. O diagnóstico promove somente quando a API fornece amostra aproveitável. O HTTP 429 honra Retry-After e bloqueia uma nova coleta até revalidar. |
| PubMed | Complementar pendente | Chave opcional. ESearch e EFetch precisam responder com metadados válidos. |
| Europe PMC | Complementar pendente | API pública. Erro HTTP ou resposta inválida mantém a integração pendente e o erro visível. |
| ScienceDirect | Planejada | Visível e indisponível para execução. |

As dez integrações implementadas foram exercitadas com mocks HTTP. Neste ambiente, os dez hosts oficiais falharam na resolução de DNS e nenhum chaveiro seguro pôde ser acessado. As permissões, a autenticação e as respostas reais seguem sem validação para todos os provedores. Um erro complementar não impede os conectores primários de processar suas filas. O app registra status, endpoint e quota sem guardar chaves.

## Filtros nativos

**Journal Articles Only** é o padrão de novas pesquisas. O manifesto registra a opção, os filtros nativos e as limitações. Cada CSV conserva todos os registros retornados para a coleta. O tipo registrado pelo provedor orienta o filtro, enquanto a cobertura e a classificação dependem do índice.

- **Scopus** usa `SRCTYPE(j) AND (DOCTYPE(ar) OR DOCTYPE(re))`. A recuperação opcional de detalhe testa uma amostra por DOI (META_ABS e FULL, conforme a configuração). [Elsevier](https://dev.elsevier.com/sc_search_tips.html)
- **Web of Science** inclui `DT=(Article OR Review)` e exclui material editorial, anais, capítulos e a categoria Early Access na configuração estrita. Isso pode excluir publicações em processo de indexação definitiva. [Clarivate](https://developer.clarivate.com/apis/wos)
- **IEEE Xplore** usa `content_type=Journals`. A API documenta o filtro pela coleção. Outros tipos editoriais dentro de periódicos podem aparecer. [IEEE Xplore](https://developer.ieee.org/docs/read/metadata_api_details/Filtering_Parameters)
- **Springer Nature** usa `type:Journal` no endpoint `/meta/v2/json`. A documentação indica restrições de plano para a seleção por tipo. A aplicação preserva a recusa do provedor e registra o filtro. O subtipo editorial não está garantido para todas as licenças. [Meta API](https://dev.springernature.com/docs/api-endpoints/meta-api/) · [Filtros e planos](https://dev.springernature.com/docs/supported-query-params/)
- **Crossref** usa `type:journal-article`. A categoria não diferencia todos os subtipos editoriais. [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
- **OpenAlex** combina `type:article|review` com `primary_location.source.type:journal`. A classificação original é preservada. [Filtros OpenAlex](https://help.openalex.org/api/filtering/)
- **PubMed** usa tipos de publicação de periódicos, artigos de revisão e revisões sistemáticas, com exclusões nativas de editoriais, congressos e pré-prints. [NCBI E-utilities](https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/)
- **arXiv** permanece como fonte de pré-prints em arquivo próprio. **Europe PMC** usa `PUB_TYPE` e exclui a coleção de pré-prints. **Semantic Scholar** usa `publicationTypes`. Ambos registram que nem toda revisão indexada tem publicação em periódico confirmada. [Europe PMC](https://europepmc.org/docs/EBI_Europe_PMC_Web_Service_Reference.pdf#page=60) · [Semantic Scholar](https://api.semanticscholar.org/api-docs/graphs)

## Perfil gratuito OpenAlex

Obtenha a chave em [OpenAlex Settings](https://openalex.org/settings/api) e configure-a em API connections. O app verifica `/rate-limit` antes de cada página de Works. Recusa uma chave com saldo pré-pago ou orçamento diário acima do teto gratuito publicado de US$ 1. Também interrompe quando o saldo não cobre a próxima busca. Os valores resumidos de orçamento e os cabeçalhos de quota aparecem nos relatórios. A resposta de orçamento pode conter a própria chave e seu corpo fica fora dos artefatos. [Autenticação e quota](https://help.openalex.org/api/authentication/)

A consulta usa Booleanos em `search`, paginação por cursor e o payload oficial de Works. O resumo é reconstruído ordenando os tokens pelo índice de posição. A representação original `abstract_inverted_index` é preservada com `preserve_raw:true`, quando permitida. O DOI é preservado exatamente como entregue no registro. [OpenAlex Works](https://help.openalex.org/data/works/attributes/) · [Sintaxe de busca](https://help.openalex.org/api/searching/)
