# Scopus — aquisição de abstracts

A busca inicial usa a Scopus Search API. A recuperação adicional, quando autorizada, usa exclusivamente o endpoint oficial da Abstract Retrieval API:

    GET https://api.elsevier.com/content/abstract/doi/{DOI}?view=META_ABS

A aplicação registra o endpoint, a view, o status HTTP e o estado da recuperação no próprio registro. Os estados incluem retrieved, no_abstract, not_found, credential_rejected, quota_exceeded e provider_error.

As views BASIC, META, META_ABS e FULL possuem conjuntos de campos e restrições diferentes. A documentação da Elsevier informa que META_ABS é a view prioritária para metadados e abstract, enquanto FULL e REF podem depender de entitlements adicionais. A aplicação não tenta contornar essas restrições e não usa outra base para completar o abstract.

Referências oficiais:

- https://dev.elsevier.com/documentation/AbstractRetrievalAPI.wadl
- https://dev.elsevier.com/sc_abstract_retrieval_views.html
- https://dev.elsevier.com/academic_research_scopus.html

A autenticação institucional via CAPES/CAFe não é tratada como prova automática de entitlement programático. API Key, InstToken, quotas e permissões devem ser validados separadamente.
