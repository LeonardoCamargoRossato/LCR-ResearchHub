# ADR-004 — Aquisição científica multibases

**Estado** — Implementado localmente, sujeito à revisão e à validação dos provedores ao vivo.

O runtime do ADR-003 permanece no loopback e as rotas legadas preservam o cliente instalado. O catálogo central fornece metadados e a seleção do frontend local. O parser produz uma árvore booleana. Adaptadores conservadores oferecem uma consulta nativa explícita quando campos, operadores ou frases não têm equivalência confirmada.

O motor usa um pool global de quatro workers para reaproveitar HTTPX síncrono e os adaptadores existentes. Cada provedor tem uma janela de requisições compartilhada. Uma falha individual preserva os demais resultados. Cada repetição tem um identificador próprio que referencia a mesma equação. As tabelas novas coexistem com o histórico anterior.

A saída principal é CSV por base. O runtime mantém artefatos privados e uma representação compactada dos registros para gerar Excel posteriormente. A cópia externa usa a autorização do seletor local e uma pasta nova por execução. O manifesto descreve cobertura e integridade dos arquivos. Aplicabilidade de retenção depende da licença e da autorização expressa na preparação.

A etapa de aquisição bruta preserva todas as linhas, inclusive ocorrências repetidas. Cada coluna preenchida pelo detalhe identifica seu endpoint do mesmo provedor. A retenção de payloads nativos e a recuperação de referências que exigem chamadas adicionais são controles explícitos de coleta. Os relatórios registram cobertura, falhas e quota sem armazenar cabeçalhos de autenticação.

A hierarquia de provedores separa prioridade e seleção de autenticação e evidência de metadados. Ativação de bases complementares adicionais exige uma amostra no perfil atual. A modalidade de periódicos compõe filtros nativos antes da requisição. OpenAlex verifica orçamento gratuito em uma chamada separada cujas informações de autenticação não são persistidas. Com a retenção bruta autorizada, a reconstrução de resumo mantém disponível o índice original.
