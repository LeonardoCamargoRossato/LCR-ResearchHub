# Executar o Research Hub V1.2 no Linux Mint

Instale Python 3.10 ou posterior com suporte a venv, Node.js compatível com Vite 6 (recomendado Node 20), npm e, para selecionar pastas, Zenity. Para abrir arquivos pelo aplicativo, use uma sessão gráfica com o LibreOffice Calc ou outra associação para XLSX.

Extraia o ZIP em uma pasta nova. A partir da raiz extraída, execute:

```bash
bash code/scripts/setup.sh
bash code/scripts/start.sh
```

A partir de `code/scripts/`, use `bash setup.sh` e `bash start.sh`. Abra http://127.0.0.1:8765. Se a porta estiver ocupada, consulte a mensagem do terminal e encerre somente a instância anterior que você iniciou. Use Ctrl+C no terminal do aplicativo para encerrá-lo.

Abra **Configurações de acesso**, escolha o perfil, insira a chave e teste a conexão. Na primeira pesquisa, selecione **Teste de integração**. Após a coleta, escolha a pasta ou use **Baixar XLSX** e **Baixar CSV**. Consulte o [guia de credenciais](../integrations/README.md).

## Atualização

Extraia cada versão em uma nova pasta e rode os scripts nessa pasta. Preserve as planilhas nas pastas onde foram salvas. O histórico V1.2 fica em `${XDG_DATA_HOME:-$HOME/.local/share}/lcr-research-hub/history.sqlite3`. O histórico público continua armazenado na origem do website. Abra uma pesquisa no website, baixe o JSON e use **Importar pesquisa preparada** no histórico da aplicação local. Formatos antigos com `expression` e `queries` são aceitos.

As credenciais permanecem no chaveiro do sistema somente quando essa opção foi autorizada e o chaveiro está disponível. Sem chaveiro compatível, configure novamente depois de reiniciar o backend.

## Coleta multibases

Nos perfis de acesso, use a validação em lote e configure individualmente as chaves concedidas. No fluxo local, escolha as bases, associe a equação a um projeto e a uma pergunta se desejar, revise a conversão ou informe a consulta nativa e confirme os direitos de retenção. Depois da coleta, use o botão de ZIP para obter todos os CSVs ou selecione uma pasta local para publicar CSVs, manifesto e texto das equações. Os resultados continuam disponíveis no histórico após encerrar o processo. Os detalhes do contrato, das permissões e do armazenamento estão no [guia multibases](../integrations/MULTIBASE.md).
