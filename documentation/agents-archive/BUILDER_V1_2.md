# Builder Work — LCR Research Hub V1.2

Planejamento original do Planner Chat para integração com Scopus e Web of Science. Implementação local registrada no [ADR-003](../decision-archive/ADR-003-scientific-local-runtime.md). A entrega preserva a branch preexistente e usa `feat/v1-2-scientific-api-integration-local`. [Pull request](https://github.com/LeonardoCamargoRossato/LCR-ResearchHub/pull/6)

## Quality Gates

```bash
cd code
npm run build
npm test -- --maxWorkers=2 --minWorkers=1
.venv/bin/python -m unittest discover -s backend/tests -v
cd ..
python3 code/scripts/package-linux.py /tmp/lcr-build
python3 -m zipfile -t /tmp/lcr-build/LCR-ResearchHub-v1.2.0-linux.zip
```

O frontend tem testes de identificação do runtime, equações e navegação até configurações e execução. O backend usa fixtures sintéticas para validação do contrato local, paginação, quota, cancelamento, exportação, segurança e histórico. A planilha de exemplo possui dados sintéticos. O CI executa esses testes, gera o ZIP e verifica a inicialização HTTP em loopback.

| Critério | Estado | Evidência ou dependência |
|---|---|---|
| API-01 | Aprovado | Descoberta de runtime coberta em teste React e contrato do backend. |
| API-02 | Aprovado | Interface de exportação local substitui a configuração legada. |
| API-03 | Pendente | Formulários e endpoints implementados. Verificar o chaveiro no Linux Mint. |
| API-04 | Aprovado | Redação de entradas inválidas, proteção de Host, Origin e sessão, fallback em memória. |
| API-05 | Aprovado | Testes de edição independente e preservação das equações. |
| API-06 | Bloqueado externamente | Diagnóstico ao vivo exige chave Scopus autorizada. |
| API-07 | Bloqueado externamente | Diagnóstico ao vivo exige chave Clarivate autorizada. |
| API-08 | Bloqueado externamente | Coleta Scopus exige chave e permissão institucional compatível. |
| API-09 | Bloqueado externamente | Coleta WoS exige chave e produto habilitado. |
| API-10 | Aprovado | Progresso deriva do total e dos registros recebidos. Simulação isolada no teste. |
| API-11 | Pendente | Autorização de diretório testada. Falta verificação gráfica do Zenity em Linux Mint. |
| API-12 | Aprovado | XLSX Scopus gerado e reaberto com fixture. |
| API-13 | Aprovado | XLSX Web of Science gerado e reaberto com fixture. |
| API-14 | Aprovado | CSV UTF-8 verificado em teste. |
| API-15 | Aprovado | Abas, contagens, identificadores, células literais e armazenamento de textos longos testados com fixtures. |
| API-16 | Aprovado | Histórico, releitura e cópia de arquivo após remoção de dados da sessão. |
| API-17 | Aprovado | HTTP 401, 403, 429, 5xx, falha parcial, cancelamento e proteção contra sobrescrita testados. |
| API-18 | Aprovado | V1.2 e identificação do build na interface e no pacote. |
| API-19 | Pendente | ZIP versionado. Nome do download publicado aguarda implantação Pages. |
| API-20 | Pendente | Scripts verificados sintaticamente. Resta a execução no computador do responsável. |
| API-21 | Pendente | Consulte os checks do PR para o estado do commit atual. |
| API-22 | Aprovado | Tutorial, credenciais, retenção, atualização e ADR documentados. |

## Validação com acesso real

Teste primeiro o perfil UFRGS de Scopus com a chave autorizada, quando disponível. Em seguida, execute a pesquisa de diagnóstico de dez registros, exporte XLSX e confira os totais. Repita para a modalidade de Web of Science concedida. Registre horários, status e quantidades. A evidência de integração deve preservar chaves, tokens e conteúdo cuja divulgação seja restrita. Confirme a licença de exportação e eventual transferência a serviços externos com a instituição.
