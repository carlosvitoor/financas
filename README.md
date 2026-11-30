# Finanças

Sistema local de controle financeiro pessoal. Você guarda os arquivos (ponto, holerites, depois extratos) em pastas comuns, e o sistema lê, calcula e mostra tudo no navegador. Nada sai do seu computador.

Telas hoje: **Banco de horas**. Próximas: salário, gastos, etc. (cada uma é um módulo independente, veja `ARCHITECTURE.md`).

Manual de uso completo, passo a passo: **MANUAL.md**.

## Como usar

1. Instale o Python 3.10 ou mais novo (python.org, marcando "Add Python to PATH").
2. Coloque os arquivos nas pastas:
   - `data/ponto/` (entrada): Espelho de Ponto do portal da BRQ e relatórios PES (`.xlsx`), de qualquer período. Pode haver dias repetidos entre arquivos. Também dá para enviar pela tela (botão "Adicionar espelho de ponto" ou arrastando o arquivo). Em ambos os casos o arquivo é renomeado para `ponto_AAAA-MM-DD_a_AAAA-MM-DD.xlsx`, com o primeiro e o último dia que ele contém (`_2`, `_3`... se o período se repetir). Planilhas que não são espelho de ponto ficam com o nome original.
   - `data/holerites/`: todos os recibos da BRQ em PDF (folha, adiantamento, 13º, PLR, férias), com qualquer nome. O tipo é reconhecido pelo título do recibo. A aba **Salário** mostra o ano inteiro (recebido e previsto até 31/12); o banco de horas usa só as folhas mensais. A aba **FGTS** soma o "FGTS do Mês" de cada recibo; informe o saldo do app FGTS na própria tela (fica em `data/processado/fgts.json`) para o rendimento e a previsão usarem a taxa real.
   - **Entradas x Saídas** (Visão geral) junta sozinha toda fonte que declara `flows` no seu `ModuleSpec` (contrato em `src/financas/core/flows.py`). Para uma fonte nova de entrada ou saída aparecer lá e em Entradas, basta o módulo dela declarar o próprio fluxo. Nos meses com extrato da conta, a base é o extrato (o que de fato entrou e saiu): o saldo inicial + entradas − saídas + o que ficou fora da conta (investimentos, consórcio...) tem de dar o saldo final do extrato, e salário e faturas pagas são conferidos com holerites e faturas. Nos meses sem extrato, valem as previsões de cada fonte.
   - `data/cartoes/<cartão>/`: faturas do cartão em PDF (hoje: Itaú). São renomeadas para `<cartão>_AAAA-MM.pdf` (mês do vencimento) e conferidas com os totais impressos. As categorias que você escolhe na aba **Saídas › Cartões** ficam em `data/cartoes/categorias.json` e valem por estabelecimento.
   - `data/conta/itau/`: extratos da conta corrente Itaú em PDF (um mês por arquivo, ou partes de mês). São renomeados para `itau_AAAA-MM.pdf` e conferidos pelo saldo de cada dia. O mesmo período enviado duas vezes: vale o emitido por último (o outro vira `.anterior.pdf.bak`). Salário, fatura do cartão Itaú e investimentos não contam como saída nem entrada; Pix vindo de outra conta sua conta como entrada. As suas classificações (aba **Saídas › Conta corrente**) ficam em `data/conta/regras.json` e valem por destino/origem.
   - `data/mercado-livre/vendas.xlsx`: suas vendas no Mercado Livre, uma linha por venda (Data, Produto, Quantidade, Custo, Recebido já sem tarifas). A aba **Mercado Livre** baixa e recebe essa planilha; ao enviar uma nova, a anterior vira `vendas.anterior.xlsx`.
   - **Categorias** (Visão geral): uma lista só, em dois níveis (grupo → categoria), para o extrato e os cartões (`src/financas/core/categorias.py`). O que você cria e as suas palavras-chave ficam em `data/categorias.json`; a categoria escolhida para um nome fica em `data/cartoes/categorias.json` (cartão) ou `data/conta/regras.json` (conta).
   - Para usar pastas suas (inclusive de rede), troque os caminhos em `config/settings.json`.
3. Dê dois cliques em `iniciar.bat` (Windows) ou rode `./iniciar.sh`. Na primeira vez ele cria um ambiente virtual e instala as dependências. O navegador abre em `http://localhost:8765`.

## Como o ponto é empilhado

O sistema guarda o que já processou em `data/processado/ponto/`, um arquivo por ciclo do banco. Você não precisa mexer nessa pasta.

- Cada arquivo novo na pasta de entrada é somado ao que já existe. Dia repetido não duplica.
- Depois da **data de corte** do banco (10/02, 10/06, 10/10), o ciclo fica **fechado**: os dias já guardados não mudam mais, mesmo que um arquivo novo traga outra versão (ela aparece em "Dados processados" como ignorada).
- O **ciclo atual** aceita atualização: vale a versão do arquivo mais recente. Quando um dia muda, a alteração fica registrada (antes, depois, arquivo e data).
- Os dados processados continuam valendo se você apagar os arquivos de entrada.
- Para reprocessar um ciclo (por exemplo, corrigir um ciclo fechado), apague o `.json` dele em `data/processado/ponto/` e mantenha os arquivos originais na pasta de entrada: ele é refeito na próxima leitura.

## Atualizando os números

Para atualizar os números: salve o arquivo novo na pasta e clique em "Atualizar agora". A página também se atualiza sozinha a cada minuto e quando você volta para a aba.

## Configuração (`config/settings.json`)

| Campo | Para que serve |
|---|---|
| `port`, `open_browser` | porta local e abertura automática do navegador |
| `sources.timesheets` | pasta do ponto. Caminho de rede: `"\\\\servidor\\pasta"` ou unidade mapeada (`"Z:/ponto"`) |
| `sources.payslips` | pasta dos holerites |
| `sources.processed` | pasta dos dados já processados (padrão `data/processado`) |
| `payroll.salary`, `dsr_pct`, `ir_pct` | `null` lê dos holerites; um número fixa o valor |
| `payroll.hours_divisor` | horas do mês do contrato (200) |
| `payroll.december_payday` | dia limite de pagamento em dezembro (30) |
| `calendar.extra_holidays` | datas extras, ex.: `["2027-02-08"]` (ponto facultativo, folga coletiva) |
| `calendar.corpus_christi` | `true` se a empresa dá o feriado |

## Testes

```
python -m venv .venv && . .venv/bin/activate      # no Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

A documentação interativa da API fica em `http://localhost:8765/docs`.

## Cuidados

- Rode no computador pessoal, não no notebook do Itaú. Os arquivos de ponto e holerite são da BRQ, mas o termo de sigilo e as regras do banco sobre o ambiente dele continuam valendo. Não coloque nas pastas nada que venha de sistemas do Itaú (GMUD, commits, logs, telas).
- O servidor escuta só em `127.0.0.1`. Outras máquinas da rede não conseguem abrir a página.
- Os valores são estimativas: o cálculo bateu exatamente com o extrato oficial em 13 de 16 meses, e nos demais a diferença foi de até 1h30. O extrato do banco é o número oficial.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "Pasta não encontrada ou sem acesso" | Confira o caminho em `config/settings.json` e se a rede ou unidade está conectada. |
| "Nenhum registro de ponto encontrado" | A pasta de ponto está vazia ou os arquivos não têm o layout do espelho (cabeçalho "Entrada"). |
| "Não encontrei o salário" | Coloque holerites na pasta ou informe `payroll.salary`. |
| Aviso "Faltam N dia(s) do período..." | Falta na pasta o espelho que cobre o início do banco (dia 11 do mês de início). |
| O servidor local não respondeu | O `iniciar.bat` não está rodando. |
