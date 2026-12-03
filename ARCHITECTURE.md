# Arquitetura

Monolito modular, local, com dados em pastas. Cada tela do sistema é um **módulo** isolado que usa uma base comum. Este documento é o contrato para que novas telas entrem sem bagunçar o que existe.

## Estrutura

```
financas/
├── config/settings.json          # configuração do usuário
├── data/                         # arquivos do usuário. Fora do git
│   ├── ponto/, holerites/        # entrada: o que você solta
│   └── processado/               # saída: dados já consolidados, empilhados por ciclo
├── src/financas/
│   ├── app.py                    # fábrica da aplicação (FastAPI)
│   ├── telas.py                  # registro das telas do sistema completo: junta as portas e define o menu
│   ├── context.py                # composition root: cria e guarda os objetos compartilhados
│   ├── settings.py               # modelo da configuração
│   ├── core/                     # infraestrutura sem regra de negócio (inclui modules.py: o contrato ModuleSpec)
│   │   ├── calendar.py           # feriados do Brasil (calculados)
│   │   ├── payroll.py            # regras de calendário de folha (dia de pagamento)
│   │   ├── sources.py            # FolderSource: lista arquivos de uma pasta
│   │   ├── filecache.py          # cache por mtime/tamanho
│   │   ├── errors.py             # erros esperados -> JSON padronizado
│   │   └── units.py              # arredondamento de dinheiro e tempo
│   ├── api/                      # rotas do sistema (/api/modules, /api/sources)
│   ├── trabalho/                 # ASSUNTO Trabalho (isolado; roda sozinho: python -m financas.trabalho)
│   │   ├── api.py                # porta de entrada: o único caminho de fora para dentro
│   │   ├── holerites/            # leitura dos recibos em PDF e perfil de folha
│   │   ├── salario/  banco_horas/  fgts/
│   │   │   ├── domain/ ou domain.py   # regras puras (sem arquivo, HTTP ou framework)
│   │   │   ├── infra/            # parser, ingestão e armazenamento dos arquivos
│   │   │   ├── service.py        # caso de uso: junta dados, perfil e regras
│   │   │   ├── presenter.py, schemas.py, router.py   # formato e rotas HTTP
│   │   │   └── api.py            # porta da área, usada pelas outras áreas do assunto
│   ├── gastos/                   # ASSUNTO Gastos (isolado; roda sozinho: python -m financas.gastos)
│   │   ├── api.py                # porta de entrada
│   │   └── conta/  cartoes/  categorias/  fixas/
│   ├── mercado_livre/            # ASSUNTO Mercado Livre (isolado; roda sozinho: python -m financas.mercado_livre)
│   │   ├── api.py                # porta de entrada
│   │   └── vendas/               # planilha de vendas e estoque
│   ├── revenda/                  # ASSUNTO Revenda (isolado; roda sozinho: python -m financas.revenda)
│   │   ├── api.py                # porta de entrada
│   │   └── registro/             # pedidos aos fornecedores e vendas aos clientes (data/revenda/revenda.json)
│   └── analise/                  # ANÁLISE: telas que juntam os assuntos (porta: analise/api.py)
│       └── fluxo/ entradas/ extrato/ pix/ economia/ patrimonio/ explorar/
├── web/                          # front-end sem build
│   ├── index.html                # casca com menu
│   ├── assets/css, assets/js/core/   # utilitários compartilhados
│   └── telas/<assunto>/<id>/page.js   # uma tela por módulo, na pasta do dono (trabalho, gastos, mercado_livre, revenda, analise)
└── tests/                        # um pacote por assunto: trabalho/ gastos/ mercado_livre/ revenda/ analise/ sistema/
    └── conftest.py               # ajudantes comuns (planilha de ponto sintética, make_client)
```

## Assuntos isolados

O sistema é dividido em **assuntos**: Trabalho, Gastos, Mercado Livre e Revenda. Cada um guarda só os próprios dados.
A camada que junta (Entradas x Saídas, Resumo mensal, Extrato explicado, Mapear Pix, Onde economizar, Patrimônio, Monte sua visão) fica em `analise/` e usa os assuntos só pelas portas deles. `telas.py` junta as portas de todos e monta o menu.
Conferências entre assuntos moram nela: salário do holerite x depósito na conta (Extrato explicado); o papel de cada pessoa dos Pix da conta, cliente, fornecedor, pessoal ou avulsa (Mapear Pix, provisória: base para refazer Negócios; papéis em data/conta/pix_papeis.json).
`tests/sistema/test_architecture.py` garante a cada execução:

1. a infraestrutura comum (`core`, `api`, `context`, `settings`) não conhece nenhum assunto nem a análise;
2. um assunto não usa outro nem a análise: o que cruza assuntos mora na análise;
3. de fora, um assunto (ou a análise) só é alcançado pela porta `financas.<pacote>.api`;
4. dentro do assunto (e da análise), uma área só usa outra pela porta dela (`<área>/api.py`), sem nomes privados e sem ciclos;
5. só a montagem (`app`, `telas`, `__main__`) e a análise usam `financas.telas`.

Cada assunto cria os próprios objetos (ex.: `trabalho/holerites/access.py`); o contexto só guarda as instâncias.
`create_app(modules=...)` monta o sistema com as telas pedidas: o sistema inteiro, ou um assunto sozinho (`python -m financas.trabalho`, porta 8766; `python -m financas.gastos`, porta 8767; `python -m financas.mercado_livre`, porta 8768; `python -m financas.revenda`, porta 8769).

## Fluxo de ingestão (ponto)

```
data/ponto/*.xlsx ──parser──> dias ──merge_day (domain/ledger.py)──> data/processado/ponto/<ciclo>.json ──> service
```

- `domain/ledger.py` define, sem I/O, o que fazer com cada dia que chega: novo, igual, atualizado, ignorado (mais antigo ou em branco) ou em conflito (ciclo fechado).
- Ciclo fechado = a data de corte já passou. Depois que o ciclo foi gravado, seus dias não mudam mais; dias que ainda não existiam podem ser gravados. Na primeira carga de um ciclo (ou ao reprocessá-lo), vale o arquivo mais recente.
- Ciclo atual: vale o arquivo mais recente, e cada alteração entra no histórico do ciclo.
- A ingestão é idempotente e roda a cada leitura (o parser usa cache por mtime). O resto do sistema só lê dados já empilhados.
- A mesma ideia vale para novas fontes empilháveis (extratos, faturas): `domain` decide o merge, `infra` grava por período.

## Regra de dependência

```
router -> service -> domain
              ↓
            infra -> core
```

- `domain` não importa nada de fora do próprio módulo (nem FastAPI, nem openpyxl, nem arquivos). É onde ficam as regras e é o que mais se testa.
- `infra` transforma arquivos em modelos do domínio. Trocar o formato de uma fonte (ou passar para um banco de dados) mexe só aqui.
- `service` orquestra e não conhece HTTP.
- `router` só traduz HTTP; `presenter` e `schemas` definem o contrato com a tela.
- Um módulo só usa outro pela **porta de entrada dele, `<módulo>/api.py`**. Nada privado (`_nome`) atravessa módulos e as dependências não fazem ciclo. `tests/sistema/test_architecture.py` confere as três regras a cada execução dos testes.
- O que for comum a vários assuntos sobe para `core/`. O que é de um assunto só fica dentro dele.
- Todo cálculo fica no backend. O front-end só formata e desenha o que a API entrega.

## Leitores de documentos (adapters)

Cada tipo de documento tem uma pasta `readers/` com um arquivo por emissor e um registro `READERS` (`core/readers.py`):

| Documento | Pasta | Leitores hoje |
|---|---|---|
| Holerite | `trabalho/holerites/readers/` | `recibo_portal_rh.py` |
| Espelho de ponto | `trabalho/banco_horas/infra/readers/` | `planilha_entradas.py` |
| Extrato da conta | `gastos/conta/readers/` | `itau.py` |
| Fatura de cartão | `gastos/cartoes/readers/` | `itau.py`, `nubank.py` |

- O arquivo declara `READER = Reader(id, name, detects, parse, meta)` e é descoberto sozinho; ninguém importa um leitor específico (o teste de arquitetura barra).
- Cada PDF é lido pelo leitor que se reconhece nele (`detects`), então arquivos antigos continuam com o leitor antigo.
- **Mudou de emprego?** Copie `trabalho/holerites/readers/recibo_portal_rh.py`, ajuste os padrões ao novo holerite, devolva o mesmo `Payslip` e adicione um teste com o texto de um holerite (sem dados pessoais). Nada mais muda.
- **Banco novo?** Um arquivo em `gastos/cartoes/readers/` (ou `conta/readers/`). Na fatura, `meta` diz como o pagamento dela aparece no extrato (`payment_in_account`, `name_in_account`); a conta usa isso para não contar a fatura duas vezes.

## O que o lançamento é: marcadores, não texto

- Lançamentos da conta têm `tag` (`Tag.SALARY`, `Tag.CARD_BILL`, `Tag.INVESTMENT`...); pagamentos de salário na projeção têm `pay` (`Pay.ADVANCE`, `Pay.PAYROLL`, `Pay.EXTRA`). A lógica decide pelo marcador; o texto (`reason`, `label`) é só para exibir e pode mudar à vontade.

## Dados exploráveis (Monte sua visão)

- `core/datasets.py` define o contrato: um módulo declara `datasets` no `ModuleSpec` (tupla de `DatasetSpec`), cada um devolvendo uma tabela plana com campos tipados (data, mês, texto, sim/não, dinheiro, horas, número).
- O módulo `explorar` não conhece nenhum módulo: o motor (`explorar/domain.py`, puro) filtra, agrupa (com faixas de data) e mede qualquer fonte. As visões salvas ficam em `data/processado/visoes.json`.
- Fonte nova: crie `<módulo>/datasets.py` com `DATASETS = (DatasetSpec(...),)` e ligue-a ao `SPEC` na porta do assunto (`<assunto>/api.py`), como em `flows`. A tela passa a oferecer a fonte sozinha.
- A fonte "Entradas e saídas" usa `FluxoService.counted`, a mesma regra (`_role`) dos totais da tela Entradas x Saídas, e um teste confere que os números batem.

## Desempenho: cache por versão dos dados

- `core/snapshot.py`: a versão dos dados é a impressão digital (caminho, modificação, tamanho) de todas as pastas de `data/` (menos `processado/cache`) mais o dia de hoje. Calcular leva ~3 ms.
- `app.py`: um GET em `/api/...` com a mesma versão devolve a resposta já calculada (`X-Cache: hit`). Arquivo novo, alterado ou apagado, ou virada do dia, invalida tudo. Não existe prazo de validade arbitrário.
- `core/warmup.py`: ao abrir, uma linha de execução em segundo plano pede todas as telas e fontes ao próprio servidor. A cada 10 s ela confere a versão e, se mudou, recalcula. Assim a primeira abertura de cada tela já sai pronta.
- `core/filecache.py`: o cache em disco dos PDFs só é refeito quando muda o código que lê arquivos (`readers/`, `models.py`, `core/readers.py`, `money.py`, `errors.py`). Mudar uma tela ou um cálculo não obriga a reler os PDFs.
- `/assets` e `/telas` saem com `Cache-Control: no-cache`: o navegador sempre confere (via 304) se o JS mudou, então um script novo nunca convive com um velho.
- Regra para telas novas: GET só lê. Tudo que muda dados grava em `data/`, e é isso que invalida o cache.

## Fluxo de trabalho e esteira (repositório público)

- **Git Flow**: `feature/<assunto>` → PR para `develop` → `release/x.y.z` → PR para `main`. Correção urgente: `hotfix/x.y.z` → PR para `main`. Ninguém envia direto para `develop` ou `main`.
- **Versão automática** (`.github/workflows/versao.yml`): quando `release/x.y.z` ou `hotfix/x.y.z` entra em `main`, a esteira cria a tag `vx.y.z`, publica a Release com as mudanças e abre o PR `main → develop`.
- **Esteira em estágios** (`.github/workflows/esteira.yml`); cada estágio só começa se o anterior passou:
  1. *rápidas*: `fluxo` (a origem do PR combina com o destino) e `qualidade` (privacidade, `ruff check`, `ruff format --check`, `pip-audit`, `mypy` informativo);
  2. *testes*: `testes` no Windows e no Linux, com cobertura mínima (`fail_under`, que só sobe), regras de arquitetura e contrato da API (`contratos/api.json`); `front` (Biome e fumaça: cada tela abre num Chrome sem erro);
  3. *análise e pacote*: `sonar` (SonarCloud, lê a cobertura do estágio 2; ativa com o segredo `SONAR_TOKEN`) e `pacote` (gera o pacote Python e as telas, instala o pacote num ambiente limpo e roda a fumaça contra o próprio artefato).
  Em Python se testa o código-fonte e depois se empacota; o `pacote` garante que o que sai é o que foi testado.
- **CodeQL** (segurança) e **Dependabot** (atualizações semanais para `develop`) rodam sozinhos.
- **Dívida técnica**: o bloco "dívida técnica registrada" no `pyproject.toml` lista os arquivos que ainda violam alguma regra. Código novo segue todas as regras; ao corrigir um arquivo, tire a linha dele. A lista só diminui.
- **Privacidade**: o repositório é público. Dados ficam em `data/` e a configuração real em `config/settings.json` (os dois fora do git; o modelo é `config/settings.exemplo.json`). Testes usam só valores fictícios. Na sua máquina, ative o gancho uma vez com `git config core.hooksPath .githooks`: antes de cada commit ele roda a checagem de privacidade, que também procura os termos de `data/termos-privados.txt` (a sua lista pessoal, que nunca vai para o git), e o padrão de código.

## Suas decisões pessoais

- Ficam em `data/processado/preferencias.json` (`core/preferences.py`): o que é necessidade, frações do orçamento, despesas pagas por sessão semanal, custos do Mercado Livre, meses recentes. O código só tem padrões neutros.

## Front por assunto

- Cada tela mora em `web/telas/<assunto>/<id>/page.js` e a API diz onde (`/api/modules` devolve `page`); o menu só carrega esse endereço.
- Componentes usados por mais de uma tela ficam em `web/assets/js/core/` (ex.: `groupedSelect` em `ui.js`). Uma tela não importa outra.

## Convenções

- Código em inglês; texto de tela, mensagens e documentação em português. URLs de módulos em português (`/api/banco-horas`).
- Dinheiro e fração de tempo em `Decimal`; tempo em minutos inteiros; `float` só na fronteira da API, já arredondado.
- Datas em ISO (`2026-11-30`) na API; formatadas só no front-end.
- Erros esperados herdam de `AppError` (código estável + status HTTP) e saem como `{"error": {"code", "message"}}`.
- Configuração técnica em `config/settings.json`; decisões pessoais em `data/processado/preferencias.json`. Ambas validadas por Pydantic.
- Regras de negócio com valores (50h, 120h, +40%...) vivem num objeto de regras (`BankRules`), nunca espalhadas no código.
- Todo cálculo novo entra com teste. Dados pessoais não entram no repositório nem nos testes: usar planilhas sintéticas.

## Como adicionar uma tela

1. Backend: copie a forma de `trabalho/banco_horas/` para `<assunto>/<novo>/` (ou `analise/<novo>/`, se a tela junta assuntos) (`domain/`, `infra/`, `service.py`, `report.py`, `presenter.py`, `schemas.py`, `router.py` e um `api.py` com o que outros módulos podem usar) e declare `SPEC = ModuleSpec(id="...", title="...", router=router, subject="<assunto>")` no `__init__.py`.
2. Publique o `SPEC` na porta do assunto (`<assunto>/api.py`, em `SPECS`) e inclua-o em `telas.py` (lista `_ORDER`). O menu aparece sozinho.
3. Fontes novas: adicione a pasta em `settings.py` e crie o `FolderSource` em `context.py`.
4. Front-end: crie `web/telas/<assunto>/<id>/page.js` (o `subject` do `SPEC` diz a pasta; `tests/sistema/test_telas.py` confere) exportando `mount(root, { get })`, usando `core/ui.js`, `core/format.js` e `core/charts.js`.
5. Testes em `tests/`: domínio (puro), parser (planilha sintética) e API (`TestClient`).

## Decisões

- **FastAPI**: rotas, validação e documentação (`/docs`) prontas, o que compensa conforme as telas crescerem.
- **Pastas como fonte de dados**: hoje tudo vem de arquivos que você já tem, então não há banco de dados. Quando uma tela precisar guardar dados digitados (por exemplo, gastos lançados à mão), entra um SQLite em `core/` com um repositório por módulo; o `domain` não muda.
- **Cálculo no backend**: um único lugar testado, reaproveitável por outras telas (o módulo de salário usa o mesmo perfil de folha).
- **Front-end sem framework e sem build**: módulos ES nativos, componentes pequenos em `assets/js/core`. Se uma tela ficar complexa demais, dá para adotar um framework sem mexer na API.
- **Holerites dentro de Trabalho** (`trabalho/holerites/`): alimentam banco de horas, salário e FGTS; o resto do sistema os vê só por `financas.trabalho.api`.

- **Visual sem camadas extras da placa de vídeo**: sem `box-shadow`, gradientes e menu `position: sticky` com rolagem própria. Depois da atualização do Windows de 30/11/2026 (KB5137003), com placa AMD, o cursor congelava e sumia em cima dessas camadas, em qualquer navegador Chromium. Evite reintroduzir esses efeitos sem testar o movimento do mouse.

## Próximos módulos naturais

- Leitores de extrato/fatura de outros bancos (um arquivo cada).
- Telas para editar `preferencias.json` (hoje edita-se o arquivo).
