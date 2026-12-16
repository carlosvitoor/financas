# Telas: como cada uma funciona

Guia rápido para consulta: o que cada tela mostra, de onde lê, onde grava, as regras que importam e quem
usa quem. Para a arquitetura (camadas, portas, testes de arquitetura) veja `ARCHITECTURE.md`.

Convenções que valem para todas:

- **Back**: `src/financas/<assunto>/<módulo>/` (router → service → domain puro → presenter/schemas).
  **Front**: `web/telas/<assunto>/<id>/page.js`. Menu e ordem: `src/financas/telas.py` (`_ORDER`).
- Um assunto só usa outro pela porta `financas.<assunto>.api` (o teste de arquitetura barra o resto).
  A camada `analise` junta os assuntos; nenhum assunto depende dela.
- Dados reais em `data/` e `config/settings.json`, fora do git. Escolhas do usuário em `data/processado/*.json`.
- `settings.start` (começo dos dados): lançamentos anteriores não contam. Holerites anteriores ainda entram como
  base de cálculo (médias, 13º).
- **Situação** de um valor (Mês a mês, Painel): *confirmado* (está no extrato), *estimado* (a data passou, mas o
  extrato ainda não chegou), *previsto* (data futura), *pelo menos* (fatura aberta: só o já preso).
  **O extrato manda**: depois que ele cobre um dia, as previsões daquele dia saem e vale o extrato.
- Meses que ainda vão chegar mostram **só o contratado**: nada de média nem de ritmo.
- GET é só leitura (há cache por versão dos dados + pré-aquecimento). Mudança de formato da API: rode
  `scripts/atualizar_contrato.py` (o teste `test_contrato_api` compara com `contratos/api.json`).
- Texto de tela em português, sem jargão em inglês; cada valor diz se é **líquido** ou **bruto**.
- **Uma fonte por dado, e o sistema segue a fonte sem reiniciar.** `config/settings.json` é relido quando muda
  (`AppContext.fresh`, também invalida o cache das respostas); `data/` idem pela versão dos dados.
  - Cofrinho e FGTS de **hoje**: só `patrimonio.api.cash_now` (Cofrinho e caixa, Início, Apartamento).
  - O que mandar ao cofrinho: só `patrimonio.api.cash_steps` (Início; Plano no mês de hoje). Meses seguintes do
    Plano são estimativa da regra do plano.
  - Valor de conta fixa: só Despesas fixas (`fixed_expenses`); Terapia semanal = R$ 170 x as sessões no dia da semana dela (`preferencias.json` "dia_das_sessoes", hoje sexta) desde o Pix anterior: 4 ou 5, nunca média; o mesmo `session_bills` em Fixas, Plano, Início e Calendário.
  - Conferir: com o app rodando, `python scripts/conferir_telas.py` compara as telas (sai 1 se algo não bater).
- **Fontes e conectores.** Cada área tem um `sources.py` (o conector): o único que sabe de onde vêm os dados dela
  e monta o repositório. Faturas e extratos têm um contrato (`ports.py`: `CardSource`, `AccountSource`); trocar PDF
  por outra origem é escrever outra classe com esse contrato e trocá-la no `sources.py`. Testes de arquitetura
  barram pasta aberta, repositório montado ou arquivo gravado fora do padrão.
  - Pastas de documentos (extratos, faturas): `core/documents.py`, uma regra só: nome padrão, cópia idêntica
    apagada, fica só o emitido por último (o outro é apagado; versão antiga não é guardada), envio pela tela igual.
  - O que você informa (cofrinho, fatura aberta, fixas, metas, FGTS...): `core/jsonfile.py`, gravação atômica.
  - Fatura aberta: uma gravação só (`/api/patrimonio/fatura-aberta`, histórico em `patrimonio.json`); o Início lê dali.
  - Parcelas antecipadas: `data/cartoes/quitacoes.json` (saiu do settings.json).
  - Data de corte do cofrinho: o dia do saldo que você informou. O que aconteceu até esse dia já está no saldo;
    "já foi para o cofrinho" (Plano e Início) conta só depois dele (`patrimonio.api.savings_moves`, a mesma lista).
- **Início, bloco do cofrinho:** um só ("Vai para o cofrinho até <fim da lista>"), separado por mês: o resto do mês de
  hoje é a meta do Plano; o último mês aparece como pedaço (de 01 até o fim da lista). O cartão "Guardar em <mês>" saiu.
  - Faturas, extrato, fixas, plano e caixa são calculados uma vez por versão dos dados (`ctx.memo`, `remembered`).

## Menu (reforma de 14/12/2026)
- 5 áreas no menu lateral (`core/modules.py → GROUPS`); as telas de cada área viram **abas** no topo (shell.js).
  A área e o nome da aba de cada tela são decididos só em `telas.py → _MENU` (o SPEC do assunto não muda).
  - Início: Início.
  - Gastos: Mês (gastos/resumo, `/api/gastos/resumo`: cartões + conta por grupo, um mês por vez, lido até o último dia que todas as fontes cobrem; sem parcelas, negócios, fatura e cofrinho) · Cartões · Conta corrente · Onde economizar · Classificar (= tela Categorias).
  - Contas e assinaturas: Fixas e assinaturas · Calendário (= Mês a mês) · Cartão de benefícios.
  - Meta do imóvel: Apartamento (analise/apartamento, `/api/apartamento/resumo`: meta em `settings.apartamento`; financia o máximo que cabe em 30% do salário-base bruto pela tabela Price, até 80% do preço; entrada com cofrinho + FGTS, taxas só com cofrinho; mês previsto = primeiro mês do Plano que cobre; compara moradia de hoje (fixas Aluguel + Condomínio) com parcela + seguros + condomínio novo, e aluguel com os juros da 1ª parcela) · Financiamento (analise/financiamento, `/api/financiamento/resumo?yearly=`: Price amortizando para reduzir prazo; simula `apartamento.yearly_extra` por ano + FGTS a cada `fgts_every` meses (depósito mensal × meses); com contrato registrado (data/processado/financiamento.json) acompanha saldo devedor, parcelas cortadas e juros poupados das amortizações registradas) · Plano · Cofrinho e caixa (= Patrimônio) · FGTS.
  - Trabalho e negócios: Salário · Banco de horas · Férias · Rescisão · Mercado Livre · Revenda.
- Fora do menu (`_HIDDEN`, rota continua): Painel — a "sobra prevista" dele conflitava com o Início.
- Tirados de todas as telas: "Atualizado às / Atualizar" (a tela já recarrega sozinha), título pequeno em maiúsculas
  (CSS `.eyebrow`), bloco em degradê (`.tile--hero` liso), cartões de borda colorida ("O que as fixas dizem",
  "Onde mexer", "Para ficar de olho"). Cartões: sem teto (o limite é o dia a dia do Plano, no Início).
  Patrimônio: sem a tabela e os blocos por período (o "teto p/ dia a dia" dele conflitava com o Início).
- Início: com `plano.card` (ex.: "nubank"), o gasto do dia a dia é só o que passou nesse cartão (fora parcelas e fatura); Itaú e conta ficam como obrigações, o benefício nunca entra. Sem `card`: cartões e conta juntos.
- Calendário: sem "Saldo hoje" e sem saldo final (dependiam do extrato atrasado); o rosa só marca dias de hoje em diante.
- Banco de horas: pagamentos em lista; valor da hora e histórico recolhidos. Mercado Livre: a aba Mês não repete a tabela de importações (fica em Estoque). Salário: sem o bloco de composição; números de apoio recolhidos.
- Listas no lugar de tabelas: `ui.js → list(items)`. Nomes de estabelecimento: `format.js → cleanName`.

## Mapa: quem alimenta quem

| Tela (id) | Assunto | Lê de | É lida por |
|---|---|---|---|
| Painel (`painel`) | analise | Mês a mês, Conta corrente, Cartões | - |
| Mês a mês (`mes`) | analise | conta (extrato), Salário, Banco de horas, Despesas fixas, Cartões, **Mercado Livre**, **Revenda** | Painel |
| Categorias (`categorias`) | gastos | cartões + conta | - |
| Salário (`salario`) | trabalho | holerites, Banco de horas | Mês a mês, Patrimônio, FGTS, Férias, Rescisão, conferência |
| Banco de horas (`banco-horas`) | trabalho | espelhos de ponto, holerites | Salário, FGTS, Férias, Rescisão, Mês a mês, Patrimônio |
| Férias (`ferias`) | trabalho | holerites (recibo de férias), Banco de horas | Rescisão (médias) |
| Rescisão (`rescisao`) | trabalho | holerites, Banco de horas, FGTS | - |
| Mercado Livre (`mercado-livre`) | mercado_livre | `vendas.xlsx`, `estoque.xlsx` | Mês a mês, Patrimônio (`sale_releases`) |
| Revenda (`revenda`) | revenda | `data/revenda/revenda.json` | Conta corrente, Mês a mês (`resale_payments`) |
| Cartões (`cartoes`) | gastos | PDFs de fatura | Painel, Mês a mês, Patrimônio, Despesas fixas |
| Conta corrente (`conta`) | analise | extrato, Despesas fixas, Revenda | Painel |
| Despesas fixas (`fixas`) | gastos | conta + cartões | Mês a mês, Patrimônio, Conta corrente |
| Cartão de benefícios (`beneficios`) | gastos | `config/settings.json → beneficio` | Despesas fixas (`benefit_fixed`) |
| Onde economizar (`economizar`) | gastos | cartões + conta, `config/settings.json → economizar` | - (isolada) |
| Plano de economia (`plano`) | analise | patrimônio (eventos), fixas, conta, benefícios, `settings → plano` | - (isolada) |
| Visão do patrimônio (`patrimonio`) | analise | extrato, Salário, Banco de horas, **Mercado Livre**, FGTS, Cartões, Despesas fixas | - |
| FGTS (`fgts`) | trabalho | holerites, Banco de horas | Patrimônio, Rescisão |

Fontes (pastas em `config/settings.json → sources`): `timesheets` (data/ponto), `payslips` (data/holerites),
`conta` (data/conta), `cartoes` (data/cartoes), `mercado_livre` (data/mercado-livre), `processed`
(data/processado), revenda em `data/revenda`.

---

## Visão geral

### Início — abas "Mês a mês" (`analise/mes`, a primeira tela) e "O que fazer com o dinheiro" (`analise/inicio`, `GET /api/inicio/resumo`)
- Início não mostra o imóvel nem "quanto dá para gastar" e não pede a fatura aberta: mostra o mês de hoje (na conta,
  ainda entra, ainda sai, termina com) e o quadro dos próximos meses. O cadastro da Revenda não entra na previsão.
- **O número que manda no app**: quanto ainda dá para gastar no dia a dia até a véspera do próximo adiantamento
  (dia a dia do Plano de economia - gasto do dia a dia lido no período; gasto do dia a dia = cartões e conta sem
  fixas, parcelas, negócios, cofrinho e pagamento de fatura). Outras telas não devem dar outro número para isso.
- Em volta: meta de guardar no mês, para o imóvel (cofrinho + FGTS agora e no fim do plano), **O que fazer com o
  dinheiro** e "Falta fazer" (extrato velho, fatura não enviada, sem categoria).
- **O que fazer com o dinheiro** (`inicio/domain.py: plan_cash`): entradas e contas certas do Patrimônio
  (`patrimonio.api.cash_now`) até a véspera do primeiro adiantamento depois de 3 semanas, com o total que entra, que
  sai e que vai para o cofrinho em cima. A conta fica perto de zero: de cada adiantamento/folha fica só o maior buraco
  que as contas certas abrem, contando só com as próximas folhas; 13º, banco de horas e vendas vão inteiros para o
  cofrinho; conta que não cabe sai do cofrinho no dia. **Nada é reservado para gasto futuro**: fatura entra só com o
  que está nela (o informado) + cobrança fixa que ainda cai antes de fechar (`patrimonio/events.py: charges_between`).
  Cada linha abre e mostra de onde vem o valor (regra, para quem, pagamentos dos últimos 6 meses); conta fixa tem
  "Valor de todo mês" (`POST /api/fixas/valor`, `fixas.json → mensal`, vale mais que a média do extrato) e
  "Não é conta fixa".
- **Fatura aberta** (`POST /api/inicio/fatura-aberta`): o valor que o app do banco mostra hoje, guardado em
  `data/processado/dia_a_dia.json` (uma leitura por dia; também grava o parcial do Patrimônio). O gasto do período
  soma PDFs + (última leitura − última leitura de antes do período); leituras até o fechamento do último PDF não contam.
- Plano: no mês de hoje, "Quando mandar para o cofrinho" é a lista do Início (`/api/inicio/resumo → cash.steps`);
  outros meses seguem a estimativa do plano.
- Despesas fixas: o valor do mês sai da **mediana** dos últimos 6 meses pagos em **todos** os extratos da conta
  (inclusive antes de `settings.start`, `load_account(full=True)`), com 3 meses ou mais; um pagamento atrasado
  (dois meses juntos) não puxa o valor. `fixas.json → mensal` (valor informado) vale mais que isso. Mês já pago
  no extrato vale o extrato.
- `data/cartoes/quitacoes.json` (cartão → dia): compras parceladas até esse dia não projetam mais parcelas (Fixas,
  Plano, Cartões, faturas do Patrimônio). Salário anunciado pelo banco substitui o previsto do mesmo dia (até 3 dias).
- Visual da reforma: sem título pequeno em maiúsculas, sem "Atualizado/Atualizar", sem subtítulo em cada bloco, um
  número grande por tela, explicação só onde precisa.

### Painel — `analise/painel` · `GET /api/painel/resumo?mes=AAAA-MM`, `POST /api/painel/metas`
- O mês contra duas metas: **sobra** (entra − sai, negócios junto) e **teto do variável** (pessoal do cartão
  + o que saiu na conta corrente; fixas não entram). Metas em `data/processado/metas.json`.
- Entradas e saídas vêm do **Mês a mês** (`view.events`). Cada evento é classificado em uma parte
  (`painel/domain.py: part_of`): `salario/13/banco_horas` → Salário, `fatura` → Cartão, `conta_fixa` → Despesas
  fixas, `mercado_livre` → Mercado Livre, `revenda` → Revenda; o resto pelo "balde" da Conta corrente
  (`account_buckets`).
- Leituras (até 5), ordenadas por peso em reais, cada uma leva à tela de origem.
- Tipo novo de evento no Mês a mês → incluir em `part_of`, senão cai em "Conta corrente".

### Mês a mês — `analise/mes` · `GET /api/mes/resumo?mes=AAAA-MM`
- Um mês por vez (de `FIRST_MONTH` até a última parcela já comprada), com calendário e saldo dia a dia.
- Passos (`service.py: build`): `account` (extrato + lançamentos futuros anunciados pelo banco) → `salary`
  (holerites/projeção do ano; em mês sem holerite, `_salary_ahead`: adiantamento no dia 15 e folha no último
  dia útil, pelo salário-base, mais a hora extra já batida) → `mercado_livre` (venda no dia em que o dinheiro
  libera) → `revenda` (venda/pedido cadastrado depois do último extrato) → `fixed` → `cards` / `cards_ahead`.
- Mês futuro: sem saldo (compras novas no cartão não se sabem); "Próximos meses" tem os destaques.
- Terapia semanal: estimada por sessões (`preferencias.json: sessoes_semanais`).
- Calendário mostra as **contas do dia** e o que cai (nomes em `PAY_NAMES` no `page.js`), não totais +/−.

### Categorias — `gastos/categorias` · `GET /resumo`, `POST /categoria`, `/classificar`, `/palavras`
- Lista única grupo → categoria para cartões e conta, com o que falta classificar. Classificar aqui grava no
  mesmo lugar que Cartões e Conta corrente (vale para todos os lançamentos daquele nome).

## Entradas

### Salário — `trabalho/salario` · `GET /api/salario/resumo`
- O que entrou (holerites) e o que deve entrar até o fim do ano: folha e adiantamento pelo salário-base,
  banco de horas, 13º (1ª parcela até 30/11, 2ª até 20/12, com média das variáveis), PLR (mesmo mês do ano
  anterior), férias (recibos).
- `build_basis`: salário, INSS e razão do adiantamento do holerite mais recente; descontos recorrentes pela
  mediana (coparticipação fora: entra quando chega o extrato dela, descontada na folha do mesmo mês).
- IR: `trabalho/salario/irrf.py` (tabela desde mai/2025 + redutor 2026). Publicado em `trabalho.api`.

### Banco de horas — `trabalho/banco_horas` · `GET /resumo`, `/dias`, `/ingestao`, `POST /ponto`
- Espelhos `.xlsx` do portal em `data/ponto` (arquivos soltos são renomeados para
  `ponto_AAAA-MM-DD_a_AAAA-MM-DD.xlsx`; o mtime decide qual versão vale). Processado em `data/processado/ponto`.
- Regras (`domain/rules.py`): jornada 8h, tolerância 10 min, períodos de apuração do dia 11 ao dia 10;
  até 50h de crédito por período no banco (o excedente vira hora extra paga no mês), débito até 40h; domingo e
  feriado valem 1,4×. Dia com número ímpar de batidas fica fora do banco. Ciclo fechado não muda (conflitos
  aparecem em "Dados processados").
- Pagamentos (`report.payments`): excedente de cada período + saldo no fechamento do ciclo, brutos com DSR.
  `projection=False` = só as horas já batidas (o padrão de quem consome).

### Férias — `trabalho/ferias` · `GET /api/ferias/resumo?inicio=AAAA-MM-DD`
- Mostra só o recibo de férias: **líquido** (o que cai, ~5 dias antes, como da última vez), **bruto** item por
  item e os descontos, para "vender 10 dias" e "tirar 30". Datas: quando pode tirar, prazo, pedido do abono
  (15 dias antes do fim do período aquisitivo).
- Período aquisitivo: o seguinte ao do último recibo de férias (sem recibo → erro pedindo o recibo).
- Cálculo (`domain.py`, confere com o recibo real por centavos): férias = salário/30 × dias; médias = média das
  variáveis do período aquisitivo (12 competências; horas × salário de hoje × fator + DSR pago; banco de horas
  já batido entra como previsto) ÷ 12 /30 × dias; 1/3 sobre os dois; abono = (salário + média)/30 × 10 + 1/3,
  **sem INSS nem IR**; INSS = o da última folha (teto); IR das férias à parte.
- Início permitido: dia útil seguido de mais 2 dias úteis (não quinta, sexta ou véspera de feriado).

### Rescisão — `trabalho/rescisao` · `GET /api/rescisao/resumo`
- Saindo **hoje**: líquido da rescisão e FGTS que dá para sacar, pedindo as contas e demitido sem justa causa.
- Admissão = início do primeiro período aquisitivo dos recibos de férias (sem recibo: o primeiro holerite, com
  aviso). Paga até 10 dias depois da saída.
- Verbas (`domain.py`): saldo de salário + banco de horas ainda não pago (pagamentos com data futura,
  `projection=False`) com INSS/IR de folha; 13º por avos (15 dias ou mais) com a média do `thirteenth_plan`,
  menos a 1ª parcela, INSS/IR à parte; férias vencidas e proporcionais + 1/3 sem desconto (médias pelas folhas
  do período, via `ferias.api`); adiantamento do mês descontado a partir do dia 15 (dia útil anterior).
- Sem justa causa: aviso indenizado 30 + 3 por ano completo (até 90), sem desconto, projeta 13º e férias.
  Pedindo as contas: desconta 30 dias de salário (mostra também o líquido se a empresa dispensar).
- FGTS = saldo de hoje da tela de FGTS + depósitos que ainda não venceram + 8% da rescisão (menos férias).
  Sem justa causa saca tudo + 40%. INSS por faixas de 2026 (`INSS_BANDS`); no teto vale o da última folha.
- Fora da conta: seguro-desemprego, saque-aniversário (só citado), outra data de saída.

### Mercado Livre — `mercado_livre/vendas` · `GET /resumo`, `/planilha`, `/modelo`; `POST /vendas`, `/recebimento`, `/estoque`, `/imposto`, `/planilha`
- Planilhas `vendas.xlsx` (vendas: custo, recebido já sem tarifas, **Recebimento** = dia em que libera no
  Mercado Pago; muda depois em "Mudar data") e `estoque.xlsx` (importações; frete e imposto divididos por unidade). Estoque = comprado −
  vendido.
- **Estoque antigo** (coluna Antigo = sim; `add_old_stock`): já pago, custo conta zero (não é investimento
  nem valor parado; a venda é lucro inteiro). O custo fica só anotado (`old_unit_paid`). Não é importação.
- Publica `sale_releases(ctx)`: cada venda no dia em que o dinheiro libera (usado pelo Mês a mês e pelo
  Patrimônio). Na conta, o dinheiro chega como "Pix seu" de vendas (`Tag.OWN_SALES`) quando você transfere.

### Revenda — `revenda/registro` · `GET /resumo`; `POST/PUT/DELETE /pedidos`, `/vendas`; `POST/DELETE /fornecedores`
- Itens prontos comprados de fornecedores e revendidos por fora, por formulário (`data/revenda/revenda.json`).
  Frete de R$ 10 por venda. Lucro = recebido − pago, sem custo médio. Sem estoque próprio: o que fica com você é
  venda ao cliente "Eu" (preço e frete zero).
- Fornecedores com regra de preço, mínimo e nomes do Pix (frete do pedido: o digitado). Cliente = nome do Pix (nome + sobrenome).
- Publica `resale_payments(ctx)`: venda recebida (entra) e pedido pago (sai), usados pela Conta corrente
  (casar Pix, até 3 dias) e pelo Mês a mês (o que ainda não está no extrato).

## Saídas

### Cartões — `gastos/cartoes` · `GET /resumo`, `POST /fatura`, `/categorias`, `/teto`
- Uma fatura por mês (todos os cartões ou um). Fechada = gasto do PDF; aberta = só o já preso (parcelas e
  assinaturas). Grupo "Negócios" à parte: gasto, teto e "onde cortar" olham só o pessoal.
- Teto em `data/cartoes/teto.json`. Publica `card_month`, `load_cards`, compromissos e parcelas.

### Conta corrente — `analise/conta` · `GET /resumo`, `POST /extrato`, `/categorias`, `/revenda`
- O seu comportamento na conta, sem o que outras telas explicam (faturas, salário, Mercado Livre, Revenda,
  cofrinho, fixas, terapia). Transferências entre contas suas, Pix devolvido e "não contar" não aparecem.
- Compara cada mês com o anterior no mesmo período (sem média). Regras de categoria em `data/conta/regras.json`.
- Publica os "baldes" de cada lançamento (`account_buckets`) para o Painel.

### Despesas fixas — `gastos/fixas` · `GET /resumo`, `POST /grupo`, `/ocultar`, `/renomear`
- O que sai todo mês, por despesa (vários "pagadores" viram uma). Origem: escolha sua
  (`data/processado/fixas.json`) > catálogo comum > repetição (conta: 3 dos últimos 4 meses; cartão:
  recorrente). Parcelas à parte até acabar. Publica `fixed_expenses`.

### Cartão de benefícios — `gastos/beneficios` · `GET /api/beneficios/resumo`
- Tela **isolada**: crédito por mês em cada categoria do vale multibenefícios e para onde o saldo pode ir.
  O usuário já gasta o saldo todo; os gastos do cartão não são acompanhados e ele não entra no Painel, Mês a mês
  nem Patrimônio. **Não fazer estratégia de uso** (pedido explícito).
- Valores em `config/settings.json → beneficio` (`name`, `monthly` por categoria). Crédito no último dia útil
  do mês; se for segunda, na sexta antes (`domain.py: credit_day`). Regras de transferência em `domain.py`:
  Refeição ↔ Alimentação só entre si; Livre manda para todas, ninguém manda para o Livre; as demais trocam entre si.
- Foco da tela: **quanto sobra em cada categoria** no mês escolhido (`month_uses`, 6 meses a partir do atual), depois
  das contas fixas. **Cada categoria separada, nunca somar categorias em potes; sem tabelas** (pedido do usuário):
  um cartão por categoria e seletor de mês. Categoria sem crédito para a conta mostra "faltam X · mova de ...".
  O crédito do fim de um mês é usado no seguinte.
- **Fixas pagas com o cartão** (`beneficio.fixed`: nome, categoria do cartão, valor, `every` meses, `day`, `first` =
  um mês com pagamento, para as de 2 em 2 meses): aparecem
  aqui e nas Despesas fixas (painel próprio, **fora dos totais**: não saem da conta). Valor/mês = valor ÷ `every`.
  Publica `benefit_fixed(ctx)` para as Despesas fixas.

### Onde economizar — `gastos/economizar` · `GET /api/economizar/resumo`
- **Visão mensal**: seletor de mês em cima e **um só gráfico de barras** com os lugares lado a lado naquele mês
  (valor, compras, valor por compra, diferença para o mês anterior). Sem tabelas e sem um gráfico por lugar
  (pedido do usuário).
- Lugares em `config/settings.json → economizar` (`name`, `words` = trechos do nome do lançamento, sem acento nem
  símbolo; ou `categories`). Fontes: cada cartão até o fechamento da última fatura e a conta até o último
  lançamento; o período termina na fonte que acaba primeiro (mês marcado com * se lido só em parte).

## Patrimônio

### Visão do patrimônio — `analise/patrimonio` · `GET /resumo`, `POST /cofrinho`, `/fatura-aberta`
- Conta (último extrato) + cofrinho (informado + aplicações − resgates depois) + FGTS (à parte do disponível).
- Caixa dos próximos 3 meses pelo calendário do salário (`cycles.py`): cada ciclo vai do adiantamento à
  véspera do próximo e paga as contas que vencem nele; o que não cabe sai do cofrinho; a sobra é o teto do dia
  a dia. **Extras** (13º, férias, PLR, hora extra do ano seguinte, vendas do Mercado Livre) não entram no
  teto: voltam para o cofrinho (`events.py: extra_income_events`).
- Salário depois dos holerites previstos = **um mês normal que de fato caiu na conta** (`conferencia:
  normal_salary`), não o salário-base (diferente do Mês a mês; ver pendências).
- Cofrinho e parcial de fatura aberta informados em `data/processado/patrimonio.json`.

### FGTS — `trabalho/fgts` · `GET /resumo`, `POST /saldo`
- Depósitos = "FGTS do Mês" de cada holerite (vence dia 20 do mês seguinte). Rendimento a partir do saldo que
  você informa (`data/processado/fgts.json`): taxa efetiva mensal, previsão até 31/12 com salário, banco de
  horas previsto e 13º. Multa de 40% como aproximação.

### Plano de economia — `analise/plano` · `GET /api/plano/resumo`
- Um mês por vez (navegação de mês), sem tabelas: guardar no mês, dia a dia fixo, guardado pelo plano acumulado;
  "Quando mandar para o cofrinho" (sobra do salário no dia do adiantamento; cada extra no dia em que cai);
  "Para gastar" (dia a dia do salário + saldo de cada categoria do cartão de benefícios, separadas);
  barra de para onde vai o salário (fixas, parcelas, dia a dia, guardar); "Para o imóvel no fim do mês" =
  cofrinho previsto + FGTS previsto, e um só gráfico com os dois empilhados mês a mês (meta: comprar imóvel).
- Cofrinho previsto: o de hoje (Patrimônio, menos o que ele prevê tirar antes do plano começar) + o que o plano
  manda depois do último extrato. FGTS: estimativa de hoje + rendimento + 8% do salário por mês.
- Regra: salário líquido - despesas fixas - parcelas que ainda correm - dia a dia = sobra a guardar. Toda entrada
  extra (13º, hora extra, férias, Mercado Livre) vai inteira. O cartão de benefícios não entra (não dá para sacar).
- Fontes: salário e extras certos pelos eventos do Patrimônio (`analise/patrimonio/api.py`); fixas e parcelas de
  Despesas fixas; o guardado = aplicações - resgates no extrato a partir de `plano.start`.
- `config/settings.json → plano`: `daily`, `start` (fixo: o plano não anda com o calendário), `until`, `estimates`
  (entradas ainda não certas, marcadas "estimativa"; se a entrada real aparecer depois, tirar a estimativa).


## Sem tela

- **Conferência do salário** (`analise/conferencia`): cada "SALÁRIO" do extrato casado com o holerite de mesmo
  líquido; dá `normal_salary` e `salary_statement`.

---

## Pendências de integração (decisões em aberto)

- **Salário de um mês normal**: o Mês a mês usa o salário-base dos holerites. O Patrimônio usa o último mês
  "limpo" que caiu na conta, com a coparticipação, então dá um valor menor. Falta decidir qual dos dois vale.
- **PLR, 13º e férias no ano seguinte**: o Mês a mês e o Painel não projetam nada disso (não é contratado). O
  Salário projeta a PLR do ano corrente pelo mesmo mês do ano anterior.
- **Férias**: o recibo previsto não entra no Mês a mês nem no Patrimônio, porque depende do dia que você
  escolher.
- **Vendas do Mercado Livre**: a previsão sai quando o extrato cobre o dia em que o dinheiro libera, mesmo que
  o Pix do Mercado Pago para a conta ainda não tenha sido feito.
