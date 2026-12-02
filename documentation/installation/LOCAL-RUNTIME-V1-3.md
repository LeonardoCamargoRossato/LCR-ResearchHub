# LCR ResearchHub v1.3.0 — Multi-API Acquisition Engine

## Instalação e execução

Extraia `LCR-ResearchHub-v1.3.0-linux.zip` em uma pasta própria com Python 3.12, Node.js 20+ e npm. Zenity é necessário para usar o seletor gráfico de pastas.

```bash
bash code/scripts/setup.sh
bash code/scripts/start.sh
```

Abra `http://127.0.0.1:8765`. O histórico usa o diretório XDG de dados ou `~/.local/share/lcr-research-hub`. A versão anterior pode ser mantida em outra pasta. Na primeira leitura, o app importa registros do SQLite anterior para arquivos JSON sem modificar o banco original. Pesquisas antigas e suas exportações continuam disponíveis. Uma aquisição iniciada na v1.3 pode retomar a paginação nas novas rodadas.

## Exemplo de validação

1. Crie uma pesquisa chamada **Quantum Sensing Navigation**, com a pergunta **How is quantum sensing used for GNSS-denied navigation?**
2. Digite `"quantum sensing" AND "GNSS-denied navigation"` em Equations. Deixe **Journal Articles Only** ativo. Para limitar a pesquisa a EPJ Quantum Technology, use ISSN `2196-0763`; Advanced Quantum Technologies usa `2511-9044`. Confira quais bases aplicam a restrição no resumo prévio. O acesso direto à Wiley segue pendente.
3. Configure a chave e teste cada provedor autorizado em **API Credentials**. Para reaproveitar chaves exportadas no terminal que iniciou o backend, clique em **Import environment variables**. Escolha explicitamente se deseja lembrar.
4. Para uma primeira revisão sem licença institucional, selecione Crossref e, se desejado, arXiv. A busca bibliográfica da Crossref precisa de aprovação para aproximação. arXiv é uma exceção declarada de pré-prints. Para testar Springer ou IEEE, use o perfil autorizado correspondente.
5. Em Run search, escolha um diretório de saída e **Test search**. Confira a consulta, os filtros e os direitos de retenção. Inicie a busca.
6. Abra `Researches/<data_nome_id>` na pasta escolhida. Cada fonte tem `Resultados.xlsx`. `ResumoPesquisa.xlsx` e `ControleAquisicao.xlsx` mostram a cobertura e o cursor. CSVs, relatórios e manifestos também estão disponíveis como artefatos da rodada.
7. Se houver falhas transitórias, inicie uma nova rodada. Quando existir backoff, o app mostra o próximo horário conhecido. Volte pelo histórico depois de reiniciar o aplicativo. Use o encerramento manual para gravar os resultados já recebidos e manter a possibilidade de retomada.

## Controle local

Cada página aceita é gravada de forma atômica com sua continuação e linhas. A planilha de controle acompanha os checkpoints e pode ser regenerada. Os dados estão em `acquisitions/<id>`; os artefatos finais ficam em `runs/<id>-round-<n>`. A exportação usa IDs independentes e verifica a identidade da pasta selecionada. A gravação incremental pode gerar trabalho de reescrita para planilhas grandes. Os checkpoints permitem reconstruí-las. Cursors expirados ou indisponíveis nunca reiniciam automaticamente a coleta desde a primeira página.

As rodadas adicionais têm janela de 30 segundos para iniciar chamadas e timeout HTTP limitado ao tempo restante. Backoff usa relógio persistente, Retry-After e jitter para retentativas transitórias. Um fornecedor pode manter a requisição HTTP aberta em fases múltiplas. O app preserva páginas válidas recebidas mesmo se a preparação da planilha terminar após o prazo.

## Credenciais

O app tenta usar Secret Service ou KWallet. Na ausência do chaveiro, a opção explícita de lembrar usa `~/.config/lcr-researchhub/credentials.env`, ou o caminho equivalente em `XDG_CONFIG_HOME`. O diretório tem modo 700 e o arquivo tem modo 600. O arquivo é lido como dados. Ele não deve ser avaliado pelo shell. A chave completa nunca é devolvida pela API local. Sem persistência explícita, o perfil dura somente até encerrar o processo.

As chaves importadas vêm do ambiente do backend. A importação ignora variáveis vazias e perfis que já possuem credenciais. A autorização usa o servidor local em loopback e a proteção de sessão já existente. As consultas autenticadas saem apenas do backend.
