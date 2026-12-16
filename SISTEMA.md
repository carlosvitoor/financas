# Finanças: o sistema inteiro num documento

Este é o documento de referência do projeto. Ele foi escrito para que uma pessoa ou uma IA entenda **como o
sistema funciona, por que ele é assim e quais regras de negócio valem**, sem precisar varrer o código.

- Leia na ordem: princípios (1) → desenho da solução (2–4) → dados e configuração (5–7) → regras de negócio por
  assunto (8–12) → fontes únicas e datas de corte (13–14) → API, front e qualidade (15–17) → receitas (18).
- Outros documentos, mais específicos: `TELAS.md` (o que cada tela mostra, atualizado a cada mudança de tela),
  `ARCHITECTURE.md` (convenções de código e esteira), `MANUAL.md` (instalação passo a passo), `README.md`
  (começo rápido).
- Quando este documento e o código discordarem, **o código manda**, e este documento deve ser corrigido junto com
  a mudança.

---

## 0. Resumo em dez linhas

1. Aplicação **local** de finanças pessoais: FastAPI (Python) + front-end em JavaScript puro, sem build.
2. Não há banco de dados: os **dados são arquivos** que a pessoa já tem (PDFs de extrato, fatura e holerite,
   planilhas de ponto e de vendas) e JSONs pequenos com o que ela informa pela tela.
3. Tudo roda em `127.0.0.1:8765`. Nada sai do computador. O repositório é público; dados reais nunca entram nele.
4. O código é dividido em **assuntos isolados** (Trabalho, Gastos, Mercado Livre, Revenda) e uma camada de
   **Análise** que junta os assuntos. Um assunto nunca usa outro; tudo passa por portas (`api.py`).
5. Cada área tem um **conector** (`sources.py`), o único lugar que sabe de onde os dados vêm. Trocar PDF por
   outra origem mexe só nele.
6. Todo cálculo fica no backend. O front só formata e desenha.
7. **Uma fonte por dado**: o mesmo número (cofrinho, valor de uma conta fixa, quanto mandar ao cofrinho) vem da
   mesma função em todas as telas. `scripts/conferir_telas.py` confere isso com o app rodando.
8. **Caixa real**: nada é reservado para gasto futuro, valor futuro nunca é média e todo valor mostra de onde veio.
9. Respostas são calculadas uma vez por **versão dos dados** (impressão digital das pastas + o dia de hoje) e
   guardadas; mudou um arquivo, tudo é recalculado.
10. Qualidade: ~340 testes, regras de arquitetura testadas, contrato da API versionado, lint (ruff, Biome).

---

## 1. Princípios (valem para qualquer mudança)

| Princípio | O que significa na prática |
|---|---|
| **Uma fonte por dado** | Um número tem uma função dona. Telas diferentes chamam a mesma função; nunca recalculam por conta própria. Ver seção 13. |
| **O sistema segue a fonte sem reiniciar** | Arquivo novo em `data/`, decisão gravada pela tela ou `config/settings.json` editado: a próxima leitura já usa o novo valor (versão dos dados + `AppContext.fresh`). |
| **Caixa real** | Nada é reservado para gasto futuro. Fatura entra com o que está nela; dia a dia é teto, não gasto previsto. |
| **Sem média para o futuro** | Mês que ainda vai chegar mostra só o que é contratado ou certo. Conta fixa usa mediana do histórico pago; sessão semanal usa preço × sessões do mês (4 ou 5), nunca média. |
| **O extrato manda** | Depois que o extrato cobre um dia, as previsões daquele dia saem e vale o extrato. |
| **Todo valor mostra a origem e pode ser corrigido** | Cada linha calculada abre e diz de onde vem (regra, pagamentos, documento). O usuário pode informar o valor certo (ex.: "Valor de todo mês" de uma conta fixa). |
| **Líquido x bruto** | Todo valor de dinheiro diz se é líquido (o que cai na conta) ou bruto. |
| **Data de corte explícita** | Quando um saldo é informado, o que aconteceu até aquele dia já está nele (seção 14). |
| **Fica só a versão mais nova** | Documento repetido ou reenviado substitui o anterior; não se guardam cópias antigas. |
| **Contexto não é pedido** | Explicação que o usuário dá sobre a vida dele não vira funcionalidade sem pedido explícito. |
| **Português na tela** | Texto de tela, mensagens e documentação em português do Brasil, sem jargão em inglês. Código em inglês. |
| **Privacidade** | Repositório público: dados reais só em `data/` e `config/settings.json` (fora do git). Testes usam nomes e valores fictícios. |

---

## 2. Desenho da solução

### 2.1 Contexto

```mermaid
flowchart LR
    U([Pessoa]) -->|solta arquivos| D[(data/\nPDFs, planilhas)]
    U -->|usa o navegador| W[Front-end\nweb/telas]
    W -->|GET/POST /api| A[Aplicação FastAPI\nsrc/financas]
    A -->|lê| D
    A -->|grava o que a pessoa informa| J[(data/processado/*.json\ndata/*/*.json)]
    A -->|lê| C[config/settings.json]
    A -->|serve| W
```

- Entradas: extratos da conta (PDF), faturas de cartão (PDF), holerites e extratos de coparticipação (PDF),
  espelhos de ponto (XLSX), planilhas do Mercado Livre (XLSX), registro da Revenda (JSON pela tela).
- Saída: 21 telas no navegador, agrupadas em 5 áreas no menu.

### 2.2 Assuntos e camada de análise

```mermaid
flowchart TB
    subgraph Montagem
      APP[app.py / telas.py / __main__]
    end
    subgraph Analise[analise/  junta os assuntos]
      INICIO[inicio] --> PAT[patrimonio]
      PLANO[plano] --> PAT
      APTO[apartamento] --> PLANO
      FIN[financiamento] --> APTO
      MES[mes calendario]
      CONTA_A[conta corrente]
      PAINEL[painel] --> MES
      PAINEL --> CONTA_A
      PAT --> CONF[conferencia]
    end
    subgraph Trabalho
      HOL[holerites] --> SAL[salario]
      BH[banco_horas] --> SAL
      SAL --> FGTS[fgts]
      SAL --> FER[ferias] --> RESC[rescisao]
    end
    subgraph Gastos
      CART[cartoes] --> FIX[fixas]
      CONTA_G[conta] --> FIX
      BEN[beneficios] --> FIX
      CAT[categorias]
      ECO[economizar]
      RES[resumo]
    end
    ML[Mercado Livre]
    REV[Revenda]
    CORE[[core/  infraestrutura sem regra de negócio]]
    APP --> Analise
    Analise -->|só por financas.<assunto>.api| Trabalho
    Analise --> Gastos
    Analise --> ML
    Analise --> REV
    Trabalho --> CORE
    Gastos --> CORE
    ML --> CORE
    REV --> CORE
```

Regras (todas testadas em `tests/sistema/test_architecture.py`):

1. `core`, `api`, `context`, `settings` não conhecem nenhum assunto nem a análise.
2. Um assunto não usa outro nem a análise. O que cruza assuntos mora em `analise/`.
3. De fora, um assunto só é alcançado por `financas.<assunto>.api`.
4. Dentro de um assunto (e da análise), uma área só usa outra pela porta `<área>/api.py`, sem nomes privados
   (`_nome`) e sem ciclos.
5. Só a montagem (`app`, `telas`, `__main__`) e a análise usam `financas.telas`.
6. Só o contexto conhece `settings.sources`; só os conectores (`sources.py`) pedem pastas (`ctx.folder`) e montam
   repositórios.
7. Bibliotecas de documento (`pdfplumber`, `openpyxl`) só nos leitores (`readers/`, `core/readers.py`) e na
   planilha do Mercado Livre (`mercado_livre/vendas/sheet.py`).
8. Gravação de arquivo (`os.replace`, `write_text`, `json.dump`) só em `core/jsonfile.py`, `core/documents.py` e
   `core/filecache.py`. Listar PDFs (`glob("*.pdf")`) só em `core/documents.py`.
9. Leitor de documento nunca é importado um a um (descoberta automática).
10. Router fino (até 25 linhas por rota, sem classes, sem modelos de API); formatação de dinheiro só em
    `core/money.py`; conta de meses só em `core/months.py`.

Cada assunto também roda sozinho: `python -m financas.trabalho` (porta 8766), `financas.gastos` (8767),
`financas.mercado_livre` (8768), `financas.revenda` (8769).

### 2.3 Camadas de uma área

```mermaid
flowchart LR
    R[router.py\nHTTP] --> S[service.py\ncaso de uso]
    S --> DOM[domain.py\nregra pura]
    S --> SRC[sources.py\nconector]
    SRC --> REPO[repository.py / store.py\narquivos]
    REPO --> CORE[core: documents, jsonfile, readers, filecache]
    R --> P[presenter.py\nresultado → schema]
    P --> SC[schemas.py\nPydantic]
    S -.porta para outras áreas.-> API[api.py]
```

- `domain`: regra pura, sem arquivo, HTTP ou framework. É o que mais se testa.
- `service`: orquestra (busca dados pelas portas e conectores, chama o domínio). Não conhece HTTP.
- `sources.py`: conector. `repository.py`/`store.py`: leitura e gravação de arquivos.
- `router` só traduz HTTP; `presenter` + `schemas` definem o contrato com a tela.
- `api.py`: o que outras áreas podem usar. Nada além dele atravessa a área.

### 2.4 Uma requisição

```mermaid
sequenceDiagram
    participant B as Navegador
    participant M as Middleware (app.py)
    participant C as VersionedCache (respostas)
    participant R as Router/Service
    participant X as ctx.memo / remembered
    B->>M: GET /api/inicio/resumo
    M->>M: data_version(pastas de data/ + settings + hoje)
    M->>C: get(versão, URL)
    alt já calculado
        C-->>B: resposta guardada (X-Cache: hit)
    else
        M->>R: with reading(versão)
        R->>X: load_cards / load_account / fixed_expenses / cash_steps...
        X-->>R: mesmo objeto para todas as telas nesta versão
        R-->>M: JSON
        M->>C: put(versão, URL, JSON)
        M-->>B: JSON
    end
```

- `core/warmup.py` pede todas as telas ao próprio servidor ao abrir e a cada 10 s confere a versão; se mudou,
  recalcula tudo. A primeira abertura de cada tela já sai pronta.
- POST grava em `data/`, o que muda a versão e invalida tudo. **GET nunca grava.**

### 2.5 Ingestão de documentos

```mermaid
flowchart LR
    F[PDF solto ou enviado pela tela] --> DF[core/documents.DocumentFolder]
    DF -->|leitor que se reconhece no conteúdo| RD[readers/<emissor>.py]
    RD --> N[nome padrão\n<emissor>/<emissor>_<rótulo>.pdf]
    N -->|mesmo rótulo| V{qual vale?}
    V -->|emitido por último| K[fica]
    V -->|o outro| X[apagado]
    K --> FC[core/filecache\ncache por mtime/tamanho + versão do leitor]
    FC --> M[modelo do domínio\nStatement, AccountStatement, Payslip]
```

---

## 3. Estrutura de pastas

```
financas/
├── SISTEMA.md  TELAS.md  ARCHITECTURE.md  MANUAL.md  README.md
├── config/settings.json            # configuração técnica e metas (fora do git; modelo: settings.exemplo.json)
├── data/                           # dados reais (fora do git)
├── contratos/api.json              # contrato da API (gerado por scripts/atualizar_contrato.py)
├── scripts/
│   ├── atualizar_contrato.py       # regera contratos/api.json depois de mudar a API
│   ├── conferir_telas.py           # com o app rodando: confere se as telas dão o mesmo número
│   ├── fumaca_telas.py / .mjs      # abre cada tela num Chrome e procura erro
│   └── verificar_privacidade.py    # barra dado pessoal no commit
├── src/financas/
│   ├── app.py                      # fábrica FastAPI, middleware de cache, index com versão dos scripts
│   ├── telas.py                    # menu: áreas, abas e ordem (_MENU); telas fora do menu (_HIDDEN)
│   ├── context.py                  # AppContext (composition root): pastas, arquivos, memo, singletons
│   ├── settings.py                 # modelo de config/settings.json (Pydantic)
│   ├── api/                        # rotas do sistema: /api/modules, /api/sources
│   ├── core/                       # infraestrutura comum (seção 4)
│   ├── trabalho/  holerites/ salario/ banco_horas/ ferias/ rescisao/ fgts/
│   ├── gastos/    cartoes/ conta/ categorias/ fixas/ beneficios/ economizar/ resumo/
│   ├── mercado_livre/vendas/
│   ├── revenda/registro/
│   └── analise/   inicio/ patrimonio/ plano/ apartamento/ financiamento/ mes/ conta/ painel/ conferencia/
├── web/
│   ├── index.html, assets/js/shell.js       # casca e menu (carrega /api/modules)
│   ├── assets/js/core/ ui.js format.js charts.js api.js dom.js
│   ├── assets/css/base.css                  # tokens e classes do design system
│   └── telas/<assunto>/<id>/page.js         # uma tela por módulo
└── tests/  trabalho/ gastos/ mercado_livre/ revenda/ analise/ sistema/
```

---

## 4. Infraestrutura comum (`core/`, `context.py`)

| Peça | Para que serve |
|---|---|
| `context.AppContext` | Criado uma vez. `folder(nome)` = pasta de uma fonte; `data_file(nome)` = `data/processado/<nome>.json`; `data_dir(nome)`; `memo(chave, fábrica)` = calcula uma vez por versão dos dados; `taxonomy()`, `preferences()`; `file_cache(nome)`; `singleton()`. `fresh()` relê `settings.json` se ele mudou. |
| `core/snapshot.py` | `data_version` (impressão digital: caminho + modificação + tamanho de tudo em `data/`, menos `processado/cache`, + `settings.json` + hoje). `reading(versão)` marca a requisição; `remembered(nome)` decora `f(ctx, today)` para ser calculada uma vez por versão; `VersionedCache`. |
| `core/documents.py` | `DocumentFolder` + `Kind`: a regra única para pastas de documentos (nome padrão, repetido apagado, fica o emitido por último, envio pela tela). `put_in_place` troca um arquivo de uma vez. |
| `core/jsonfile.py` | `JsonFile(path)`: `read(default)`, `write` atômico com trava, `update(change)`. Todo JSON que a pessoa informa passa por aqui. |
| `core/filecache.py` | Cache de documento já lido, em memória e em `data/processado/cache/`. Invalida por mtime/tamanho e quando muda o código de leitura (`readers/`, `models.py`, `core/readers.py`, `money.py`, `errors.py`). |
| `core/readers.py` | Registro `READERS`: cada `readers/<emissor>.py` declara `READER = Reader(id, name, detects, parse, meta)`. O leitor é escolhido pelo conteúdo (`detects`). `pdf_text` centraliza o pdfplumber. |
| `core/categorias.py` | `Taxonomy`: categorias em dois níveis (grupo → categoria), iguais para conta e cartões, com palavras-chave; as da pessoa em `data/categorias.json`. |
| `core/preferences.py` | `data/processado/preferencias.json`: `sessoes_semanais` (despesa → preço da sessão) e `dia_das_sessoes` (despesa → dia da semana). |
| `core/months.py` | Competência `"AAAA-MM"`: `shift`, `gap`, `span`, `clamp`, `add`, `month_start`. `START = "2026-12"` (primeiro mês do sistema). |
| `core/money.py` | `parse_money` (aceita "1.234,56", "R$ 89,90"...), `brl`, `brl_number`, `to_float`. |
| `core/calendar.py` | Feriados nacionais calculados (Páscoa, Carnaval, Sexta-feira Santa); Corpus Christi e feriados locais por configuração. |
| `core/payroll.py` | `payday`: último dia útil do mês (dezembro: no máximo `december_payday`). |
| `core/errors.py` | `AppError` (código estável + status HTTP) → `{"error": {"code", "message"}}`. `SourceUnavailableError`, `InvalidFileError`, `MissingDataError`. |
| `core/modules.py` | `ModuleSpec(id, title, router, subject, group, menu)` e `GROUPS` (as 5 áreas do menu). |
| `core/warmup.py` | Pré-aquecimento em segundo plano (seção 2.4). |

Convenções: dinheiro e fração em `Decimal`; tempo em minutos inteiros; `float` só na fronteira da API, já
arredondado. Datas em ISO na API, formatadas só no front.

---

## 5. Conectores e portas: trocar a origem dos dados

```mermaid
flowchart LR
    T[Telas e outras áreas] -->|load_cards / load_account| SRC[sources.py]
    SRC -->|monta| IMPL[StatementRepository\nPDFs numa pasta]
    IMPL -.cumpre.-> PORT[ports.CardSource\nload, add, cards]
    ALT[Open Finance / OFX / planilha] -.cumpriria.-> PORT
```

| Área | Conector | Contrato | O que entrega |
|---|---|---|---|
| Cartões | `gastos/cartoes/sources.py` | `ports.CardSource` (`load`, `add`, `cards`) | `load_cards(ctx)` (memo), `card_file`, `paid_off` |
| Conta | `gastos/conta/sources.py` | `ports.AccountSource` (`load`, `add`) | `load_account(ctx, full=False)` (memo), `rules` |
| Holerites | `trabalho/holerites/sources.py` | — | `payslip_repository`, `payslip_copays`, `payroll_profiles` |
| Banco de horas | `trabalho/banco_horas/sources.py` | — | `build_service` (ponto consolidado + holerites) |
| Salário | `trabalho/salario/sources.py` | — | `build_service`, `bank_payments` |
| Mercado Livre | `mercado_livre/vendas/sources.py` | — | `sales_service` |
| Revenda | `revenda/registro/sources.py` | — | `resale_store` |

**Trocar a origem** (ex.: faturas por Open Finance): escrever uma classe com os métodos do contrato e trocá-la em
`card_source`. Nenhuma tela, serviço ou regra muda.

**Novo banco** (mesma origem, outro layout): um arquivo em `readers/` com `READER = Reader(...)`. Na fatura, `meta`
diz como o pagamento aparece no extrato (`payment_in_account`, `name_in_account`), para a conta não contar a
fatura duas vezes. **Novo emprego**: copiar `trabalho/holerites/readers/recibo_portal_rh.py` e ajustar os padrões.

---

## 6. Dados: o que fica em cada arquivo

### 6.1 Documentos de entrada (a pessoa solta ou envia pela tela)

| Pasta | Conteúdo | Nome padrão | Regra de repetidos |
|---|---|---|---|
| `data/conta/<banco>/` | extratos da conta (PDF) | `<banco>_AAAA-MM.pdf` ou `<banco>_AAAA-MM-DD_a_AAAA-MM-DD.pdf` | fica o emitido por último; períodos sobrepostos: cada dia vem do extrato mais recente que o cobre |
| `data/cartoes/<cartão>/` | faturas (PDF) | `<cartão>_AAAA-MM.pdf` (mês do vencimento) | fica a emitida por último |
| `data/holerites/` (subpastas ok) | recibos do RH (folha, adiantamento, 13º, PLR, férias) e extratos de coparticipação | qualquer nome (o tipo vem do título do PDF) | mesmo recibo em dois arquivos conta uma vez; folha do mesmo mês: vale a mais recente |
| `data/ponto/` | espelhos de ponto (XLSX) | `ponto_AAAA-MM-DD_a_AAAA-MM-DD.xlsx` | empilhado por dia em `data/processado/ponto/<ciclo>.json` (seção 8.3) |
| `data/mercado-livre/` | `vendas.xlsx`, `estoque.xlsx` | fixo | envio pela tela substitui (fica só a mais nova) |

### 6.2 O que a pessoa informa ou decide (JSON, sempre via `core/jsonfile`)

| Arquivo | Conteúdo | Quem grava |
|---|---|---|
| `data/processado/patrimonio.json` | `cofrinho` (saldo + dia), `faturas_abertas` (último parcial por cartão), `leituras` (histórico por cartão, últimas 90) | Cofrinho e caixa, Início |
| `data/processado/fixas.json` | `grupos` (pagador → despesa), `nao_fixas`, `valores` (despesa → mês → valor), `mensal` (despesa → valor de todo mês) | Fixas, Início |
| `data/processado/preferencias.json` | `sessoes_semanais`, `dia_das_sessoes` | à mão |
| `data/processado/fgts.json` | saldos de FGTS informados, um por data | FGTS |
| `data/processado/financiamento.json` | contrato e amortizações registradas | Financiamento |
| `data/processado/metas.json` | metas do Painel (`sobra`, `teto`) | Painel |
| `data/processado/conta_corrente.json` | `revenda`: ids de Pix marcados como da Revenda | Conta corrente |
| `data/processado/ponto/<ciclo>.json` | ponto consolidado por ciclo, com histórico de alterações | Banco de horas (ingestão) |
| `data/processado/cache/` | cache de documentos lidos (derivado; pode apagar) | sistema |
| `data/categorias.json` | categorias criadas e palavras-chave | Classificar |
| `data/cartoes/categorias.json` | estabelecimento → categoria | Cartões, Classificar |
| `data/cartoes/teto.json` | teto do cartão (total e por categoria) | Cartões |
| `data/cartoes/quitacoes.json` | cartão → dia em que todas as parcelas foram antecipadas | à mão |
| `data/conta/regras.json` | `{"saida": {contraparte: categoria}, "entrada": {...}}` | Conta corrente, Classificar |
| `data/revenda/revenda.json` | pedidos, vendas e fornecedores | Revenda |
| `data/termos-privados.txt` | termos que o gancho de privacidade barra | à mão |

---

## 7. Configuração (`config/settings.json`)

Relido sozinho quando muda (sem reiniciar). Campos (modelo completo em `src/financas/settings.py`):

| Campo | Significado |
|---|---|
| `start` | **Começo dos dados**: lançamentos anteriores ficam nas pastas, mas não contam. Holerites anteriores ainda servem de base (médias, 13º). |
| `host`, `port`, `open_browser` | servidor local |
| `sources.*` | pastas: `timesheets`, `payslips`, `processed`, `mercado_livre`, `cartoes`, `conta`, `revenda` |
| `payroll.salary`, `dsr_pct`, `ir_pct` | `null` = ler dos holerites; número = fixa o valor |
| `payroll.hours_divisor` | horas do mês do contrato (200) |
| `payroll.december_payday` | dia limite de pagamento em dezembro (30) |
| `calendar.extra_holidays`, `corpus_christi` | feriados extras / se a empresa dá Corpus Christi |
| `banco_horas.projection` | `false`: valores só com as horas já batidas |
| `beneficio.name`, `monthly`, `fixed[]` | cartão de benefícios: crédito por categoria e contas fixas pagas com ele (`name`, `category`, `amount`, `every`, `day`, `first`) |
| `economizar[]` | lugares acompanhados (`name`, `words` ou `categories`) |
| `plano.daily` | quanto fica para o dia a dia por mês |
| `plano.card` | cartão do dia a dia (ex.: `"nubank"`); `null` = cartões e conta juntos |
| `plano.start`, `plano.until` | início fixo do plano e último mês (`null` = 12 meses) |
| `plano.estimates[]` | entradas ainda não certas (`month`, `label`, `amount`, `day`), marcadas "estimativa" |
| `apartamento.*` | meta do imóvel: `price`, `down_min` (0,20), `costs` (0,05), `rate_year`, `months` (420), `income_share` (0,30), `insurance`, `condo`, `yearly_extra`, `fgts_every` (24), `housing` (nomes das fixas de moradia de hoje) |

Configuração técnica fica em `settings.json`; decisões pessoais de detalhe ficam em `data/processado/*.json`.

---

## 8. Regras de negócio: Trabalho

### 8.1 Holerites (`trabalho/holerites`)
- O tipo (folha, adiantamento, 13º, PLR, férias) vem do **título do PDF**, não do nome do arquivo.
- Leitor atual: `readers/recibo_portal_rh.py`. Mesmo recibo salvo duas vezes conta uma.
- **Perfil de folha** (`profile.py`): salário, valor da hora (salário ÷ `hours_divisor`), DSR e IR vêm da
  configuração se informados; senão, dos holerites mais recentes.
- **Coparticipação médica** (`copays.py`): PDF com "coparticipa" no nome, na pasta dos holerites. Traz o mês de uso
  e o total; o desconto sai na folha do mês seguinte.

### 8.2 Salário (`trabalho/salario`)
- O que entrou (holerites) e o que ainda entra até 31/12: adiantamento (dia 15 ou dia útil anterior), folha
  (último dia útil; dezembro até o dia 30), banco de horas, 13º (1ª parcela até 30/11, 2ª até 20/12, com média das
  variáveis), PLR (mesmo mês do ano anterior, se ainda não caiu), férias (recibos).
- `build_basis`: salário, INSS e razão do adiantamento do holerite mais recente; descontos recorrentes pela
  mediana. A coparticipação fica fora da base e é descontada na folha prevista da mesma competência.
- `require_basis`: sem holerite de folha, erro claro (`MissingDataError`) para Férias e Rescisão.
- **IRRF** (`irrf.py`): tabela progressiva desde mai/2025, desconto simplificado mensal, redutor de 2026 (Lei
  15.270/2025: isenção até R$ 5.000 e redução parcial até R$ 7.350). Conferido contra holerites reais.

### 8.3 Banco de horas (`trabalho/banco_horas`)
- Regras em `domain/rules.py` (`BankRules`; trocar ali se o acordo mudar):
  - jornada de 8h; variação de até 10 min ignorada em dia útil;
  - sábado conta 1:1; domingo e feriado valem 1,4× (+40%);
  - ciclo quadrimestral com cortes em 10/02, 10/06 e 10/10; meses de apuração do dia 11 ao dia 10;
  - por mês de apuração, até 50h positivas no banco (o excedente é pago no mês, a 75%) e até 40h negativas;
  - no fechamento, o saldo é pago a 75% até 120h e a 100% acima, mais DSR;
  - dia com batida ímpar (sem saída) fica fora até o espelho trazer a saída.
- **Empilhamento** (`domain/ledger.py: merge_day`): cada dia que chega é novo, igual, atualizado, ignorado ou em
  conflito. Ciclo **fechado** (corte passou) não muda; ciclo atual aceita a versão do arquivo mais recente e
  registra a alteração. Reprocessar um ciclo = apagar o `.json` dele.
- `projection=False` (padrão para quem consome): valores só com as horas já batidas.

### 8.4 Férias (`trabalho/ferias`)
- Período aquisitivo: o seguinte ao do último recibo de férias (sem recibo, erro pedindo o recibo).
- Férias = salário/30 × dias; médias = média das variáveis do período aquisitivo ÷ 12 /30 × dias; 1/3 sobre os
  dois; abono (vender 10 dias) = (salário + média)/30 × 10 + 1/3, sem INSS nem IR. INSS = o da última folha.
- Início permitido: dia útil seguido de mais 2 dias úteis. Pedido do abono até 15 dias antes do fim do período.

### 8.5 Rescisão (`trabalho/rescisao`)
- Saindo hoje, dois cenários: pedindo as contas e sem justa causa. Pagamento até 10 dias depois.
- Saldo de salário + banco de horas ainda não pago (com INSS/IR de folha); 13º por avos (15 dias ou mais) menos a
  1ª parcela; férias vencidas e proporcionais + 1/3; adiantamento descontado a partir do dia 15.
- Sem justa causa: aviso indenizado 30 + 3 dias por ano (até 90), FGTS inteiro + 40%. Pedindo as contas: desconta
  30 dias de aviso.

### 8.6 FGTS (`trabalho/fgts`)
- Depósito = "FGTS do Mês" de cada holerite (8%), vence dia 20 do mês seguinte.
- O saldo real vem do que a pessoa informa (`fgts.json`); a partir dele: rendimento observado e taxa efetiva
  mensal; sem saldo informado, JAM de 3% a.a. Rendimento todo dia 10. Previsão até 31/12 com salário, banco de
  horas e 13º.

---

## 9. Regras de negócio: Gastos

### 9.1 Cartões (`gastos/cartoes`)
- Uma fatura por cartão e mês (`<cartão>_AAAA-MM.pdf`, mês do vencimento), conferida com os totais impressos.
  Leitores: Itaú, Nubank.
- **Fatura fechada** = gasto do PDF. **Fatura aberta** = só o que já está preso (parcelas e assinaturas); o gasto
  novo só é conhecido pelo PDF ou pela leitura informada (seção 10.1).
- **Categoria** de cada compra: regra da pessoa por estabelecimento > palavras-chave das categorias > categoria do
  banco > assinatura conhecida. IOF de compra internacional é dividido entre as compras internacionais da fatura,
  na proporção do valor.
- **Assinaturas**: mesmo estabelecimento, valor estável, em 3+ faturas (2+ se for serviço conhecido).
- **Parcelas**: compras com parcelas pela frente; `commitments` = parcelas contratadas + assinaturas por mês.
- **Quitação** (`data/cartoes/quitacoes.json`): compras parceladas até o dia informado não projetam mais parcelas
  (vale para Fixas, Plano, Cartões e faturas do Patrimônio).
- Grupo **Negócios** (estoque, fornecedores) fica à parte: gasto, teto e "onde cortar" olham só o pessoal.

### 9.2 Conta (`gastos/conta`)
- Extratos lidos dia a dia; cada dia vem do extrato mais recente que o cobre. Extrato que começa antes de
  `settings.start` é cortado no começo, com o saldo daquele dia.
- **Classificação** (`classify.py`), com marcador `Tag` (a lógica decide pelo marcador, nunca pelo texto):
  `SALARY` (confere com holerites), `OWN_SALES` (Pix seu das vendas), `OWN_TRANSFER` (ida e volta entre contas
  suas em até 3 dias), `INVESTMENT` (aplicação/resgate = cofrinho), `CARD_BILL` (fatura de cartão com aba:
  boleto/QR com o nome do banco e o valor exato perto do vencimento, janela de 10 dias), `OTHER_CARD`,
  `CONSORTIUM`, `LOAN`, `MARKETPLACE`, `RETURNED` (Pix devolvido anula o enviado), `MARKED` ("não contar").
- Objetivo central: **não contar nada duas vezes** (salário vem dos holerites, compras vêm das faturas).
- Regras da pessoa por contraparte e direção (`regras.json`); `amount_key` permite regra só para um valor.
- `load_account(ctx, full=True)`: sem o corte do começo, **só para histórico de valores** (ex.: valor de conta
  fixa), nunca para saldos e totais.

### 9.3 Categorias / Classificar (`gastos/categorias`)
- Lista única grupo → categoria para cartões e conta, com o que falta classificar. Classificar grava no mesmo lugar
  que Cartões e Conta corrente e vale para todos os lançamentos daquele nome.

### 9.4 Despesas fixas (`gastos/fixas`) — dona do valor de toda conta fixa
- Uma despesa junta um ou mais **pagadores** (destinatário na conta ou estabelecimento no cartão).
- Origem, por prioridade: escolha da pessoa (`fixas.json`) > catálogo de fixas comuns (`FIXED_BY_NATURE`: Aluguel,
  Condomínio, Luz, Água e gás, Internet, Celular, Terapia, Academia, streaming...) > repetição (conta: 3 dos
  últimos 4 meses; cartão: recorrente). Só entra o que cobrou recentemente (62 dias); parou de cobrar, sai.
- **Valor de todo mês**, por prioridade:
  1. o valor informado (`fixas.json → mensal`), ou o de um mês específico (`valores`);
  2. **sessões semanais** (`preferencias.json`): preço da sessão × sessões que caem no dia da semana configurado
     desde o Pix anterior até o dia do pagamento (4 ou 5, **nunca média**) — `session_bills`;
  3. **mediana** dos últimos 6 meses pagos em **todos** os extratos (`full=True`), com 3 meses ou mais; um
     pagamento atrasado (dois meses juntos) não puxa o valor.
  - Mês já pago no extrato vale o extrato.
- Parcelas ficam à parte (fixas até acabar). Fixas pagas com o cartão de benefícios aparecem em painel próprio,
  **fora dos totais** (não saem da conta).
- Publica `fixed_expenses(ctx, today)` (calculado uma vez por versão) e `session_bills`.

### 9.5 Cartão de benefícios (`gastos/beneficios`) — tela isolada
- Crédito por categoria no último dia útil do mês (se segunda, na sexta antes); usado no mês seguinte.
- Transferências: Refeição ↔ Alimentação só entre si; Livre manda para todas e ninguém manda para o Livre; as
  demais trocam entre si.
- Não entra no Painel, Calendário, Patrimônio nem Plano (não dá para sacar). **Não sugerir estratégia de uso.**
  Cada categoria separada; nunca somar categorias.

### 9.6 Onde economizar (`gastos/economizar`) — tela isolada
- Lugares de `settings.economizar` (palavras do nome, sem acento/símbolo, ou categorias). Gasto por mês em cada
  lugar. O período termina na fonte que acaba primeiro (mês lido em parte marcado com *).

### 9.7 Gastos do mês (`gastos/resumo`)
- Consumo pela data da compra, cartões + conta, por grupo e categoria. Fora: negócios, pagamento de fatura,
  cofrinho e parcelas. Um mês é "lido até" o último dia que **todas** as fontes cobrem.

---

## 10. Regras de negócio: Mercado Livre e Revenda

### 10.1 Mercado Livre (`mercado_livre/vendas`)
- `vendas.xlsx`: Data, Produto, Quantidade, Custo, Recebido (já sem tarifas), Lucro (fórmula), Observação,
  **Recebimento** (dia em que o dinheiro libera no Mercado Pago; a tela muda depois em "Mudar data").
- `estoque.xlsx`: cada linha é um produto de uma importação; frete dividido por unidade, imposto proporcional ao
  valor pago. Estoque = comprado − vendido. **Estoque antigo** (já pago) entra com custo zero.
- Custo de uma venda = o que as unidades custaram na importação delas, da mais antiga para a mais nova. **Nunca
  custo médio.**
- Publica `sale_releases(ctx)`: cada venda no dia em que o dinheiro libera (Calendário e Patrimônio). Na conta, o
  dinheiro aparece como "Pix seu" (`Tag.OWN_SALES`).

### 10.2 Revenda (`revenda/registro`)
- Pedido = itens + um frete. Venda: recebido = preço × quantidade + frete (padrão R$ 10).
- **Lucro = recebido dos clientes − pago aos fornecedores** (no total e por mês). Sem custo médio.
- Pedido e venda podem ter data futura (marcados): a pagar e a receber; só entram no lucro no dia.
- Cada venda sai de um pedido: o escolhido na venda ou, sem escolha, o mais antigo com sobra. Lucro do pedido =
  o que as vendas dele renderam − o que ele custou.
- Cliente "Eu" = ficou com a pessoa (preço e frete zero). Fornecedores com regra de preço,
  mínimo e nomes do Pix; o frete do pedido é sempre o digitado.
- Publica `resale_payments(ctx)`: venda recebida (entra) e pedido pago (sai), usados pela Conta corrente (casar Pix:
  mesma pessoa, mesmo valor, até 3 dias) e pelo Calendário.

---

## 11. Regras de negócio: Análise (o coração do sistema)

### 11.1 Patrimônio / Cofrinho e caixa (`analise/patrimonio`) — dono do dinheiro de hoje e do que fazer com ele
- **Conta**: saldo do último extrato. **Cofrinho**: saldo informado + aplicações − resgates do extrato **depois do
  dia informado** (`savings_moves`). **FGTS**: estimativa da tela FGTS, à parte do disponível.
- `cash_now(ctx, today)` → `CashNow` (conta, cofrinho, FGTS, eventos). **Única fonte** de cofrinho e FGTS de hoje.
- **Eventos certos** (`events.py`):
  - salário: o anunciado pelo banco substitui o previsto do mesmo dia (até 3 dias de diferença); holerites
    previstos; depois deles, o **salário de um mês normal que de fato caiu na conta** (`conferencia.normal_salary`);
  - faturas: fechadas no vencimento; abertas com o parcial informado + cobranças fixas que ainda caem antes de
    fechar (`charges_between`); das próximas, só parcelas contratadas e assinaturas;
  - contas fixas da conta no dia em que a pessoa costuma pagar (mediana dos dias); sessões semanais pelo
    `schedule` de Fixas, com o nome do dia ("às sextas");
  - extras (`extra_income_events`): hora extra já batida que cai no ano seguinte e vendas do Mercado Livre.
- **O que fazer com cada dinheiro** (`cash.py: plan_cash`) — a única regra do sistema para isso:
  - horizonte: de hoje até a véspera do primeiro adiantamento depois de 3 semanas;
  - de cada adiantamento/folha fica na conta só o **maior buraco** que as contas certas abrem até a próxima
    folha; o resto vai para o cofrinho;
  - 13º, banco de horas e vendas vão **inteiros** para o cofrinho;
  - conta que não cabe sai do cofrinho no dia dela;
  - nada é reservado para gasto futuro (o dia a dia é coberto pelo teto do Plano).
  - `cash_steps(ctx, today)`: a lista de passos; a mesma para Início e Plano (mês de hoje).
- **Caixa por ciclos** (`cycles.py`, 3 meses): cada ciclo vai do adiantamento à véspera do próximo; teto = salário
  do ciclo − contas do ciclo − o que precisa guardar para o próximo.
- `POST /api/patrimonio/cofrinho` (saldo + dia) e `POST /api/patrimonio/fatura-aberta` (parcial da fatura aberta;
  única gravação, guarda o histórico de leituras usado pelo Início).

### 11.2 Início (`analise/inicio`) — o número que manda no app
- **Quanto ainda dá para gastar no dia a dia** até a véspera do próximo adiantamento: dia a dia do Plano − gasto
  do dia a dia lido no período. Nenhuma outra tela dá outro número para isso.
- Gasto do dia a dia = cartões e conta, **sem** fixas, parcelas, negócios, cofrinho e pagamento de fatura. Com
  `plano.card`, só o que passou naquele cartão. O benefício nunca entra.
- Fatura aberta: gasto do período = PDFs + (leitura mais recente − última leitura antes do período). Leituras até
  o fechamento do último PDF não contam (o PDF já tem aquelas compras).
- **Bloco do cofrinho**: um só, no mesmo período da lista de passos ("Vai para o cofrinho até <fim da lista>"),
  separado por mês: o resto do mês de hoje = meta do Plano; o último mês aparece como pedaço (de 01 até o fim da
  lista). Em cima: entra, sai e vai para o cofrinho (entra − sai = cofrinho).
- "Para o imóvel": cofrinho + FGTS **de hoje** (de `cash_now`), com a projeção do fim do plano.
- "Falta fazer": extrato com mais de 7 dias, fatura não enviada (31 dias), lançamentos sem categoria, problemas do
  plano.
- Cada linha de conta fixa abre e mostra de onde vem o valor; "Valor de todo mês" (`POST /api/fixas/valor`) e "Não
  é conta fixa".

### 11.3 Plano de economia (`analise/plano`)
- Regra: salário líquido − despesas fixas − parcelas que ainda correm − dia a dia (`plano.daily`) = sobra a
  guardar, no dia do adiantamento. Toda entrada extra (13º, hora extra, férias, vendas) vai inteira para o
  cofrinho no dia em que cai. Benefício não entra.
- Fixas **por mês** (`_fixed_by_month`): contas que mudam de mês para mês (sessões semanais) com o valor daquele mês.
- **Mês de hoje**: as idas ao cofrinho são as de `cash_steps` (as mesmas do Início). Meses seguintes: estimativa
  pela regra do plano.
- **Já guardado** = `patrimonio.api.savings_moves` desde `plano.start` (a mesma lista do Patrimônio, depois da data
  de corte do cofrinho).
- Cofrinho previsto no fim do mês = o de hoje + tudo que o plano manda depois do extrato lido. FGTS previsto =
  hoje + rendimento + depósito de 8% do salário por mês.
- `estimates`: entradas não certas, marcadas "estimativa"; quando a real aparecer, tira-se a estimativa.

### 11.4 Apartamento (`analise/apartamento`)
- Financia o máximo em que a parcela Price + seguros cabe em `income_share` (30%) do **salário-base bruto**,
  limitado a `1 − down_min` (80%) do preço. Entrada com cofrinho + FGTS; custos (`costs`, 5%: ITBI, cartório,
  registro) **só com cofrinho**.
- Mês previsto da compra = primeiro mês do Plano em que cofrinho + FGTS previstos cobrem entrada + custos.
- "Você tem hoje" = cofrinho + FGTS de `cash_now`. Compara a moradia de hoje (fixas de `housing`) com parcela +
  seguros + condomínio novo.

### 11.5 Financiamento (`analise/financiamento`)
- Price amortizando para **reduzir prazo** (a parcela fica igual). Simula `yearly_extra` no mês 12 de cada ano do
  contrato + FGTS a cada `fgts_every` meses. Com contrato registrado, acompanha saldo devedor, parcelas cortadas e
  juros poupados das amortizações registradas.

### 11.6 Calendário / Mês a mês (`analise/mes`)
- Um mês por vez, de `START` (dez/2026) até a última parcela comprada, e sempre pelo menos 5 meses à frente.
- **Situação** de cada lançamento: *confirmado* (no extrato), *estimado* (data passou, extrato não chegou),
  *previsto* (data futura), *pelo menos* (fatura aberta: só o já preso).
- Mês passado/atual: extrato + o que se sabe. Mês futuro: só o contratado (salário pelo salário-base, fixas,
  parcelas e assinaturas), sem saldo.
- Valor da fixa: o informado, as sessões do mês (`schedule`) ou o de sempre. Um lançamento da conta é da fixa se o
  nome bate ou o valor bate (até 2%).

### 11.7 Conta corrente (`analise/conta`)
- O comportamento na conta **sem** o que outras telas explicam: faturas, salário, Mercado Livre, Revenda (Pix que
  casa com venda/pedido em até 3 dias ou marcado), cofrinho, fixas, ajuda da terapia. Compara com o mês anterior
  no mesmo período (sem média). Publica `account_buckets` (para o Painel).

### 11.8 Painel (`analise/painel`) — fora do menu
- Sobra (entra − sai) e teto do variável contra metas (`metas.json`). Fica fora do menu porque a "sobra prevista"
  dele conflitava com o Início; a rota continua.

### 11.9 Conferência (`analise/conferencia`) — sem tela
- Cada "SALÁRIO" do extrato casado com o holerite de mesmo líquido (janela de 45 dias). Dá `normal_salary` (mês
  mais recente com adiantamento + folha e sem extras) e `salary_statement`.

---

## 12. Menu e telas

Definido só em `src/financas/telas.py → _MENU` (área → abas):

| Área | Abas (id da tela) |
|---|---|
| Início | Início (`inicio`) |
| Gastos | Mês (`gastos`), Cartões (`cartoes`), Conta corrente (`conta`), Onde economizar (`economizar`), Classificar (`categorias`) |
| Contas e assinaturas | Fixas e assinaturas (`fixas`), Calendário (`mes`), Cartão de benefícios (`beneficios`) |
| Meta do imóvel | Apartamento (`apartamento`), Financiamento (`financiamento`), Plano (`plano`), Cofrinho e caixa (`patrimonio`), FGTS (`fgts`) |
| Trabalho e negócios | Salário (`salario`), Banco de horas (`banco-horas`), Férias (`ferias`), Rescisão (`rescisao`), Mercado Livre (`mercado-livre`), Revenda (`revenda`) |
| fora do menu | Painel (`painel`) |

Detalhe de cada tela (o que mostra, de onde lê, onde grava): `TELAS.md`.

---

## 13. Fontes únicas (quem é dono de cada número)

| Dado | Função dona | Quem usa |
|---|---|---|
| Faturas lidas | `gastos.api.load_cards(ctx)` | Cartões, Fixas, Patrimônio, Início, Calendário, Gastos, Economizar, Categorias |
| Conta classificada | `gastos.api.load_account(ctx)` | Conta corrente, Patrimônio, Fixas, Início, Calendário, Gastos, Plano |
| Valor de cada conta fixa (e sessões) | `gastos.api.fixed_expenses(ctx, today)` / `session_bills` | Fixas, Início, Plano, Patrimônio, Calendário, Apartamento |
| Cofrinho e FGTS de hoje | `patrimonio.api.cash_now(ctx, today)` | Cofrinho e caixa, Início, Apartamento |
| O que mandar ao cofrinho | `patrimonio.api.cash_steps(ctx, today)` | Início; Plano no mês de hoje |
| O que foi para o cofrinho | `patrimonio.api.savings_moves(ctx, today)` | Cofrinho e caixa, Plano, Início |
| Leituras da fatura aberta | `patrimonio.api.open_bill_readings(ctx, card)` | Início |
| Plano mês a mês | `plano.build_plan_report(ctx, today)` | Plano, Início, Apartamento |
| Salário de um mês normal | `conferencia.normal_salary` | Patrimônio |
| Vendas do Mercado Livre | `mercado_livre.api.sale_releases` | Calendário, Patrimônio |
| Dinheiro da Revenda | `revenda.api.resale_payments` | Conta corrente, Calendário |

Tudo isso é calculado **uma vez por versão dos dados** (`ctx.memo` / `remembered`): todas as telas da mesma versão
recebem o mesmo objeto.

**Conferência automática**: com o app rodando, `python scripts/conferir_telas.py` compara cofrinho, FGTS, meta do
mês, fixas, parcelas, dia a dia, salário e cada conta fixa entre as telas. Sai com código 1 se algo não bater.
Rode depois de qualquer mudança que mexa em números.

---

## 14. Datas de corte

| Corte | Regra |
|---|---|
| `settings.start` (começo dos dados) | Lançamentos anteriores não contam (extrato cortado nesse dia, com o saldo do dia; fatura vencida antes nem é aberta). Holerites anteriores ainda servem de base. Histórico de valores de fixas usa todos os extratos (`full=True`). |
| Saldo do cofrinho informado | O que aconteceu até o dia informado já está no saldo. Aplicações e resgates contam só **depois** desse dia (`savings_moves`), no Patrimônio, no Plano ("já guardado") e no Início. |
| Fatura aberta | Leituras até o fechamento do último PDF não contam (o PDF já tem as compras). |
| Quitação de parcelas | Compras parceladas até o dia em `quitacoes.json` não projetam parcelas. |
| Ciclo do banco de horas | Depois do corte (10/02, 10/06, 10/10), o ciclo fica fechado e não muda. |
| Extrato x previsão | Depois que o extrato cobre um dia, a previsão daquele dia sai. |
| Plano | `plano.start` é fixo: o plano não anda com o calendário. |

---

## 15. API

Todas as rotas em `/api/...`, documentação interativa em `/docs`, contrato em `contratos/api.json`.

| Área | Rotas |
|---|---|
| Sistema | `GET /api/modules`, `GET /api/sources` |
| Início | `GET /api/inicio/resumo` |
| Patrimônio | `GET /api/patrimonio/resumo`, `POST /api/patrimonio/cofrinho`, `POST /api/patrimonio/fatura-aberta` |
| Plano | `GET /api/plano/resumo` |
| Apartamento | `GET /api/apartamento/resumo` |
| Financiamento | `GET /api/financiamento/resumo?yearly=`, `POST /contrato`, `POST /amortizacao`, `DELETE /amortizacao/{index}` |
| Calendário | `GET /api/mes/resumo?mes=AAAA-MM` |
| Conta corrente | `GET /api/conta/resumo`, `POST /extrato`, `/categorias`, `/revenda` |
| Painel | `GET /api/painel/resumo?mes=`, `POST /metas` |
| Gastos do mês | `GET /api/gastos/resumo` |
| Cartões | `GET /api/cartoes/resumo`, `POST /fatura`, `/categorias`, `/teto` |
| Classificar | `GET /api/categorias/resumo`, `POST /categoria`, `/classificar`, `/palavras` |
| Fixas | `GET /api/fixas/resumo`, `POST /grupo`, `/ocultar`, `/renomear`, `/valor` |
| Benefícios, Economizar | `GET /api/beneficios/resumo`, `GET /api/economizar/resumo` |
| Salário, Férias, Rescisão | `GET /api/salario/resumo`, `GET /api/ferias/resumo?inicio=`, `GET /api/rescisao/resumo` |
| Banco de horas | `GET /resumo`, `/dias`, `/ingestao`; `POST /ponto` |
| FGTS | `GET /api/fgts/resumo`, `POST /saldo` |
| Mercado Livre | `GET /resumo`, `/planilha`, `/modelo`; `POST /vendas`, `/recebimento`, `/estoque`, `/imposto`, `/planilha` |
| Revenda | `GET /resumo`; `POST/PUT/DELETE /pedidos`, `/vendas`; `POST/DELETE /fornecedores` |

Erros esperados: `{"error": {"code", "message"}}` com o status HTTP do `AppError`.

---

## 16. Front-end

- Sem framework e sem build: módulos ES nativos. `index.html` + `shell.js` montam o menu a partir de
  `/api/modules` (área → abas) e carregam `web/telas/<assunto>/<id>/page.js`, que exporta `mount(root, { get })`.
- `app.py` injeta um importmap com a versão de cada JS/CSS (`?v=`): script novo nunca convive com um velho.
- Componentes em `web/assets/js/core/ui.js` (`tile`, `panel`, `list`, `monthNav`, `cached`, `moneyInput`,
  `confirmButton`, `inlinePrompt`, `disclosure`, `groupedSelect`...), formatação em `format.js` (`cleanName`),
  gráficos em `charts.js`. Uma tela não importa outra.
- Nada pisca: `screen()` mantém a tela à vista até a nova estar pronta. `refresh()` busca no servidor; `redraw()`
  redesenha com os dados que já tem (abrir formulário, trocar de aba, filtrar). Ajuste de um campo só abre na
  própria linha, sem redesenhar.
- Design: tokens em `base.css`. Proibido `style=` (exceto a cor de categoria `--c`), `window.prompt/confirm/alert`,
  `box-shadow`, gradientes e menu `position: sticky` com rolagem própria (congelavam o cursor com placa AMD após uma
  atualização do Windows).
- Diretrizes de tela: um número grande por tela; sem tabelas (listas); mês = seletor + um gráfico comparando;
  sem "Atualizado/Atualizar" (a tela recarrega sozinha); explicação só onde precisa.

---

## 17. Qualidade, esteira e fluxo de trabalho

| Comando | Para que |
|---|---|
| `.venv/Scripts/python.exe -m pytest -q` | testes (domínio, leitores com dados sintéticos, API, arquitetura, contrato, privacidade) |
| `.venv/Scripts/ruff.exe format src tests scripts` e `ruff check --fix` | padrão Python (inclui C901, PLR0913, PLR0915, TRY300...) |
| `npx --no-install biome check --write web` | padrão JS (complexidade cognitiva ≤ 15) |
| `.venv/Scripts/python.exe scripts/atualizar_contrato.py` | depois de mudar a API (o teste `test_contrato_api` compara) |
| `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe scripts/conferir_telas.py` | com o app rodando: as telas batem entre si |
| `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m financas` | sobe o app em `http://localhost:8765` |

- Testes importantes: `tests/sistema/test_architecture.py` (regras da seção 2.2), `test_documentos.py` (regra
  das pastas de documentos), `test_contrato_api.py`, `test_privacidade.py`, `test_telas.py` (cada tela na pasta do
  dono).
- Esteira (`.github/workflows/esteira.yml`): rápidas (fluxo, privacidade, ruff, pip-audit, mypy informativo) →
  testes (Windows e Linux, cobertura mínima, contrato) + front (Biome e fumaça no Chrome) → Sonar e pacote.
  CodeQL e Dependabot rodam sozinhos. Versão automática ao entrar `release/x.y.z` em `main`.
- Git Flow: `feature/<assunto>` → PR para `develop` → `release/x.y.z` → `main`. Ninguém envia direto para
  `develop` ou `main`. Gancho local: `git config core.hooksPath .githooks` (privacidade + padrão antes do commit).

---

## 18. Receitas

**Nova tela**
1. Backend em `<assunto>/<nova>/` (ou `analise/<nova>/` se junta assuntos): `domain.py`, `service.py`,
   `presenter.py`, `schemas.py`, `router.py`, `api.py` e `SPEC = ModuleSpec(...)` no `__init__.py`.
2. Publicar o `SPEC` na porta do assunto e incluí-lo em `telas.py → _MENU`.
3. Front em `web/telas/<assunto>/<id>/page.js` usando `core/ui.js`.
4. Testes; `scripts/atualizar_contrato.py`; atualizar `TELAS.md` e este documento.

**Novo dado que outra tela também mostra**: não recalcular. Achar a função dona (seção 13) ou criar uma na área
dona, publicá-la no `api.py`, decorá-la com `remembered`/`ctx.memo`, e acrescentar a comparação em
`scripts/conferir_telas.py`.

**Nova fonte/pasta**: campo em `settings.SourcesSettings` + `watched_paths` (para a versão dos dados) + conector
`sources.py` da área. Nunca abrir pasta fora do conector.

**Nova decisão da pessoa**: um JSON em `data/` lido e gravado por `core/jsonfile.JsonFile`, caminho dado por
`ctx.data_file(nome)` (ou pelo conector), gravado por POST.

**Mudar uma regra**: mudar no `domain` da área dona, com teste. Regras com números (50h, 30%, 1,4×) ficam em
objetos de regra ou constantes nomeadas, nunca espalhadas.

---

## 19. Decisões em aberto e limites conhecidos

- **Salário de um mês normal**: o Calendário usa o salário-base dos holerites; o Patrimônio usa o último mês
  "limpo" que caiu na conta (com coparticipação), que dá um valor menor.
- **Plano x Início em janeiro**: o Plano mostra a meta do mês inteiro pela regra do plano; o Início mostra só o
  pedaço até o fim da lista de passos (rotulado como pedaço).
- **PLR, 13º e férias do ano seguinte**: Calendário e Painel não projetam (não é contratado).
- **Férias previstas** não entram no Calendário nem no Patrimônio (dependem do dia escolhido).
- **Vendas do Mercado Livre**: a previsão sai quando o extrato cobre o dia em que o dinheiro libera, mesmo que o Pix
  para a conta ainda não tenha sido feito.
- Valores de banco de horas são estimativas (bateram com o extrato oficial na maioria dos meses; diferença de até
  1h30 nos demais).

---

## 20. Glossário

| Termo | Significado |
|---|---|
| Competência | mês de referência `"AAAA-MM"` (da fatura = mês do vencimento; do holerite = mês trabalhado) |
| Adiantamento / folha | as duas partes do salário (dia 15 e último dia útil) |
| Cofrinho | dinheiro guardado (aplicações no banco); `Tag.INVESTMENT` no extrato |
| Dia a dia | gasto variável (mercado, restaurante, transporte); teto mensal em `plano.daily` |
| Fixa | conta que se repete todo mês (aluguel, luz, assinaturas, sessões semanais) |
| Parcela | compra parcelada no cartão, fixa até acabar |
| Extra | entrada fora do salário normal: 13º, banco de horas, férias, PLR, vendas |
| Fatura aberta | fatura que ainda não fechou; só o já preso é certo, o resto vem da leitura informada |
| Versão dos dados | impressão digital de `data/` + config + hoje; muda = tudo recalculado |
| Conector | `sources.py` de uma área: único lugar que sabe de onde os dados vêm |
| Porta | `api.py`: o único jeito de uma área ou assunto usar outro |

## Mesmo número em todas as telas (salário, fatura aberta e conta)
- Salário de um mês normal: `patrimonio.api.normal_month` (salário-base). Desconto de um mês só (coparticipação
  médica) não se repete nos seguintes.
- Fatura aberta agora: `cash_now().open_bills`, usada por Mês a mês, O que fazer com o dinheiro e Plano. Assinatura já
  paga adiantado não sai de novo.
- Conta hoje: saldo do extrato + o que já passou da data depois dele (`cash_now().unread`).
