# Manual de uso: Finanças (banco de horas)

Este manual explica, passo a passo, como instalar, abrir, alimentar com arquivos e ler a tela do banco de horas. Para a parte técnica (como o código é organizado), veja `ARCHITECTURE.md`.

## 1. O que você precisa

- Um computador **pessoal** (Windows, Mac ou Linux). Não use um computador da empresa ou de cliente: as regras de sigilo do ambiente deles continuam valendo.
- Python 3.10 ou mais novo.
- Internet **só na primeira vez**, para instalar as bibliotecas.
- Os arquivos do seu RH, que você já tem:
  - **Espelho de Ponto** e relatórios **PES**, em Excel (`.xlsx`).
  - **Holerites** em PDF.

## 2. Instalação (uma vez só)

### 2.1 Instalar o Python

1. Baixe em python.org/downloads e abra o instalador.
2. Na primeira tela, **marque "Add python.exe to PATH"** antes de clicar em Install. Sem isso o `iniciar.bat` não encontra o Python.
3. Para conferir, abra o Prompt de Comando e digite `python --version`. Deve aparecer a versão (3.10 ou maior).

### 2.2 Colocar a pasta no computador

1. Copie a pasta `financas` para um lugar fixo, por exemplo `C:\Financas`. Evite pastas sincronizadas (OneDrive) para o programa.
2. Não renomeie as pastas internas (`src`, `web`, `config`, `data`).

### 2.3 Primeira execução

1. Dê dois cliques em `iniciar.bat` (Windows) ou, no Mac/Linux, rode `./iniciar.sh` no terminal.
2. Uma janela preta abre e instala as bibliotecas (pode demorar alguns minutos na primeira vez). Quando terminar, aparece a linha `Finanças em http://localhost:8765`.
3. O navegador abre sozinho. Se não abrir, digite `http://localhost:8765` no navegador.
4. Sem arquivos nas pastas, a tela mostra um aviso pedindo o espelho de ponto. É normal: o próximo passo resolve.

## 3. Onde colocar os arquivos

```
financas/
└── data/
    ├── ponto/        <- espelhos de ponto (.xlsx)
    ├── holerites/    <- holerites (.pdf)
    └── processado/   <- criado pelo sistema; não mexa
```

### 3.1 Ponto (`data/ponto/`)

- Formato: **`.xlsx`**. Não serve `.xls`, `.csv` ou PDF.
- Serve o **Espelho de Ponto** do portal e os relatórios **PES**. O sistema reconhece pela coluna "Entrada" no cabeçalho.
- Arquivos de outro tipo, como os extratos do banco de horas, são ignorados (sem erro).
- Pode ter vários arquivos, de períodos diferentes, **com dias repetidos**. O sistema soma tudo sem duplicar.
- Não há regra de nome. Pode deixar como baixou.
- **Na primeira vez**, coloque o espelho que cobre o banco inteiro (do dia 11 de fevereiro, junho ou outubro até hoje). Se quiser ver o histórico, coloque também os períodos anteriores.

### 3.2 Holerites (`data/holerites/`)

- Formato: **PDF**, com "Folha" no nome do arquivo (por exemplo `12345.Folha.102026.pdf`).
- Arquivos de adiantamento (nome com "adiant") são ignorados.
- Subpastas (`2026/10 - outubro/...`) funcionam.
- Dos holerites o sistema tira o salário, o DSR médio, a faixa de IR e o histórico do que o banco já pagou. Coloque todos que tiver; os mais recentes valem mais.

### 3.3 Usar outras pastas (inclusive de rede)

Edite `config/settings.json` (no Bloco de Notas) e troque os caminhos:

```json
"sources": {
  "timesheets": "C:/Users/seu_usuario/Documentos/ponto",
  "payslips": "Z:/holerites",
  "processed": "data/processado"
}
```

- Use barras normais (`C:/pasta`) ou barras invertidas **duplas** (`C:\\pasta`).
- Caminho de rede: `"\\\\servidor\\compartilhada\\ponto"` (quatro barras no início). Unidade mapeada (`Z:/...`) também funciona.
- **Depois de editar, feche e abra o programa de novo.** A configuração só é lida ao iniciar.

## 4. Uso no dia a dia

### 4.1 Abrir

1. Dê dois cliques em `iniciar.bat`.
2. Deixe a janela preta aberta enquanto usa. Para encerrar, feche a janela (ou Ctrl+C).
3. Se quiser um atalho: clique com o botão direito em `iniciar.bat` > Enviar para > Área de trabalho.

### 4.2 Atualizar os números

1. Baixe o espelho de ponto novo no portal e salve em `data/ponto/`. Pode ser só o período recente.
2. Na página, clique em **Atualizar agora**. A página também atualiza sozinha a cada minuto e quando você volta para a aba.
3. Se saiu um holerite novo, salve-o em `data/holerites/` e clique em Atualizar agora.

Rotina sugerida: toda vez que baixar o espelho (por exemplo, no fim de cada semana) e depois de cada holerite.

### 4.3 O que acontece com os arquivos

- Cada arquivo novo é **somado** ao que já foi processado. Dia repetido não duplica.
- O resultado fica em `data/processado/ponto/`, um arquivo por ciclo do banco.
- Você **pode apagar** os arquivos de `data/ponto/` depois de processados: os dados continuam valendo. Ainda assim, guarde os originais em outro lugar.
- O **ciclo atual** aceita atualização: vale a versão do arquivo mais recente.
- Depois da **data de corte** do banco (10/02, 10/06 e 10/10), o ciclo fica **fechado** e não muda mais. Se um arquivo trouxer um dia diferente de um ciclo fechado, ele é ignorado e aparece em "Dados processados" como ignorado.

## 5. Como ler a tela

### 5.1 Cartões do topo

| Cartão | O que significa |
|---|---|
| **Saldo do banco hoje** | Horas acumuladas no banco até a última batida do ponto, e quanto valeria se fosse pago hoje (líquido e bruto). |
| **Pagamento de DD/MM (excedente)** | O que cai no próximo holerite por passar de 50h no mês. É R$ 0 quando o mês fechou abaixo de 50h. |
| **Fechamento de DD/MM, pago em DD/MM** | Previsão do que o banco paga no fim do ciclo, com a data em que cai. |
| **Total ainda a receber neste banco** | Soma dos pagamentos que ainda vão cair. |

Os valores aparecem em **líquido** (o que cai na conta) e **bruto**. O DSR já está incluído em todos.

### 5.2 Tabelas e gráfico

- **O que cai em cada pagamento:** uma linha por holerite do ciclo. "Acima de 50h" é o excedente do mês (pago naquele holerite). "Banco pago" aparece no holerite do fechamento. A etiqueta "previsto" marca meses que ainda não terminaram.
- **Gráfico por mês:** azul escuro é o que já foi apurado, azul claro é a projeção, laranja é o que passa de 50h (pago no mês). A linha vermelha é o limite de 50h.
- **Quanto vale cada hora a mais:** valor da hora trabalhada em dia útil, sábado, domingo e feriado, até 120h e acima de 120h.
- **Já pago pelo banco de horas:** histórico lido dos seus holerites.
- **Dias apurados:** dia a dia do ciclo atual (clique para abrir), com as batidas e o crédito de cada dia.
- **Dados processados:** os ciclos (fechado ou aberto), os arquivos lidos e as alterações detectadas (clique para abrir).
- **Parâmetros usados:** salário, DSR e líquido, e de onde vieram.

### 5.3 As regras usadas no cálculo

- Dia útil: horas do dia menos 8h. Variação de até 10 minutos é ignorada.
- Sábado: conta 1 para 1.
- Domingo e feriado: cada hora vale 1h24 no banco (+40%).
- Cada mês de apuração (dia 11 ao dia 10) entra no banco com no máximo 50h positivas e 40h negativas. O que passa de 50h é pago no holerite do mês, a 75%.
- No fechamento, o saldo é pago a 75% até 120h e a 100% acima, mais o DSR.
- Líquido = bruto menos o IR na faixa do seu holerite (o INSS já está no teto).
- A **projeção** dos dias que faltam usa a média dos últimos 15 dias úteis com ponto. Fins de semana e feriados futuros não entram.
- **Datas de pagamento:** último dia útil do mês (dia 30 em dezembro), como nos seus holerites.

### 5.4 Monte sua visão (qualquer pergunta sobre os seus dados)

Menu **Visão geral → Monte sua visão**. Em vez de esperar uma tela nova, você monta a visão:

1. **Fonte de dados:** Ponto (dia a dia), Ganho por hora (mês a mês), Holerites, Compras no cartão, Conta corrente ou Entradas e saídas.
2. **Agrupar por:** um campo (dia, mês, categoria, estabelecimento...). Datas agrupam por dia, semana, mês, trimestre, ano ou dia da semana.
3. **Separar em séries por** (opcional): cria uma cor por valor (ex.: tipo de dia, grupo de categoria).
4. **Medir:** soma, média, mínimo, máximo, quantidade, valores distintos, **razão (A ÷ B)** e % do total. Razão de dinheiro por horas sai em R$/h.
5. **Filtros:** últimos N dias, ano, a partir de/até, "é um de", "contém", maior/menor que.
6. **Salvar visão:** fica em "Suas visões" e abre de novo com os dados do dia. Fica gravada em `data/processado/visoes.json`.

Há visões prontas para começar, como **Quanto ganho por hora**, **Que horas eu chego e saio** e **Para onde vai o dinheiro do cartão**. "Ver as linhas da fonte" mostra os dados por trás do número, e "Baixar CSV" leva a tabela para o Excel.

Ganho por hora = (bruto da folha − INSS − IR) ÷ horas batidas no ponto naquele mês. Adiantamento e empréstimo consignado não entram, porque não mudam quanto vale a sua hora. Meses em que o banco de horas é pago, ou com férias, ficam acima da média.

## 6. Conferência depois da primeira carga

1. Compare o **Saldo do banco hoje** com o seu extrato oficial do banco de horas. Diferenças de até 1 a 2h são esperadas.
2. Compare a tabela **Já pago pelo banco de horas** com os holerites. Devem bater exatamente.
3. Abra **Dados processados** e confira se os ciclos e os arquivos aparecem como esperado.

Se algo não bater, o extrato do banco é o número oficial.

## 7. Avisos que a tela pode mostrar

| Aviso | O que fazer |
|---|---|
| "Faltam N dia(s) do período..." | O espelho não cobre o início do período. Coloque na pasta o arquivo que cobre essas datas. |
| "N dia(s) útil(eis) sem batida... tratados como 0h" | Folga, feriado local ou dia sem ponto. Se for feriado local, adicione em `calendar.extra_holidays` (ver 8) e reinicie. |
| "N dia(s) de ciclo já fechado vieram diferentes... ignorados" | Um arquivo novo discorda de um ciclo fechado. Veja os dias em Dados processados. Para aceitar a nova versão, reprocesse o ciclo (ver 9). |
| "...Usando só os dados já processados" | A pasta de entrada ficou indisponível (por exemplo, rede desconectada). Os dados antigos continuam, mas nada novo foi lido. |

## 8. Configurações (`config/settings.json`)

Depois de editar, feche e abra o programa.

| Campo | Para que serve |
|---|---|
| `port` | porta do endereço local (padrão 8765) |
| `open_browser` | `false` para não abrir o navegador ao iniciar |
| `sources.timesheets`, `sources.payslips`, `sources.processed` | pastas de ponto, holerites e dados processados |
| `payroll.salary` | salário fixo; `null` lê do holerite mais recente |
| `payroll.dsr_pct` | DSR fixo em %; `null` calcula dos holerites |
| `payroll.ir_pct` | faixa de IR fixa em %; `null` lê dos holerites |
| `payroll.hours_divisor` | horas do mês do contrato (200) |
| `payroll.december_payday` | dia limite de pagamento em dezembro (30) |
| `calendar.extra_holidays` | datas extras, por exemplo `["2027-02-08"]` |
| `calendar.corpus_christi` | `true` se a empresa dá esse feriado |

## 9. Correções

### Aceitar uma nova versão de um ciclo fechado

1. Mantenha os arquivos corretos em `data/ponto/`. Se houver mais de um arquivo com o mesmo dia, vale o mais recente.
2. Feche o programa.
3. Apague o `.json` do ciclo em `data/processado/ponto/`. O nome é a data de início do ciclo, por exemplo `2026-06-11.json`.
4. Abra o programa. O ciclo é refeito com os arquivos da pasta de entrada.

Atenção: isso descarta o histórico de alterações daquele ciclo.

### Refazer tudo do zero

Feche o programa, apague o conteúdo de `data/processado/` e abra de novo. Só refaz o que ainda estiver na pasta de entrada.

## 10. Cópia de segurança e atualização do programa

- **Backup:** copie `data/processado/` e a pasta com os seus arquivos originais. O `data/processado/` é a única cópia consolidada se você apagar os originais.
- **Atualizar o programa:** substitua as pastas `src/` e `web/` pelas novas. Mantenha `config/` e `data/`.

## 11. Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| `'python' não é reconhecido` ou abre a Microsoft Store | O Python não está no PATH. Reinstale marcando "Add python.exe to PATH". |
| Janela fecha logo e nada abre | Abra o Prompt de Comando na pasta e rode `iniciar.bat` para ver a mensagem de erro. |
| Navegador não abre | Digite `http://localhost:8765`. |
| Página em branco ou sem atualizar | Recarregue com Ctrl+F5. |
| "O servidor local não respondeu" | A janela preta foi fechada. Abra o `iniciar.bat` de novo. |
| Erro de porta em uso (`address already in use`) | Já existe outra janela do programa aberta, ou outra aplicação usa a 8765. Feche a anterior ou troque `port` em `settings.json`. |
| "Pasta não encontrada ou sem acesso" | Confira o caminho no `settings.json` (barras) e se a rede ou unidade está conectada. |
| "Nenhum registro de ponto encontrado" | A pasta de ponto está vazia ou os arquivos não são `.xlsx` de espelho (cabeçalho "Entrada"). |
| "Não encontrei o salário" | Coloque holerites na pasta ou informe `payroll.salary`. |
| Holerites não aparecem no histórico | O nome do arquivo precisa ter "Folha" e ser PDF. Adiantamentos são ignorados. |
| Valores muito diferentes do extrato | Confira se o espelho cobre o ciclo inteiro e se há avisos na tela. |

## 12. Limites

- Valores são estimativas: o cálculo bateu exatamente com o extrato oficial em 13 de 16 meses, e nos demais a diferença foi de até 1h30.
- Dia útil sem batida conta como 0h (não como falta).
- A projeção assume o seu ritmo recente. Se o ritmo mudar, a previsão muda.
- Feriados locais e pontos facultativos precisam ser informados em `calendar.extra_holidays`.
- O sistema só lê o espelho de ponto e o holerite nos layouts suportados. Não coloque nas pastas nada que venha de sistemas de clientes.
- Só o PDF de holerite no layout "recibo do portal de RH" é lido (primeira página).
