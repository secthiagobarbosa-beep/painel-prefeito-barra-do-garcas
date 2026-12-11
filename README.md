# Monitor Prefeito — Execução Geral

Painel de acompanhamento da execução orçamentária de **todas as secretarias** da Prefeitura de
Barra do Garças, para o gabinete do prefeito. Ele coleta os dados abertos do Portal da
Transparência (empenhado, liquidado e pago, por secretaria, credor e ação) e as dotações do
orçamento (QDD, Anexo 11 da Lei 4.320), guarda tudo em um banco local e gera **um único arquivo
HTML**, o `Painel do Prefeito.html`, que se atualiza sozinho.

Este projeto é independente do monitor específico da SMDUS — não compartilha código nem banco.

**Painel na web:** https://\<usuario\>.github.io/\<repo\>/ (substitua pelos dados reais do
repositório e anote o endereço em `config.json`, chave `url_publica`).

## Como funciona na nuvem (GitHub)

- O repositório é público e gratuito. O **GitHub Actions** roda o coletor
  (`.github/workflows/coleta.yml`) e o **GitHub Pages** publica o painel como `index.html`.
- **Agenda (horário de Brasília):** coleta rápida a cada 30 min das 06:00 às 19:00 e coleta
  completa diária às 05:30. Também dá para disparar à mão em *Actions > Coleta e publicação do
  painel > Run workflow*, escolhendo `rapido`, `completo` ou `teste_acesso` (só confere se o
  portal aceita acessos dos servidores do GitHub).
- **O banco não fica no `main`.** Ele vive na branch `dados` (commit único, sem histórico) (só `monitor.db` e
  `dados_painel.json`), com um único commit que é recriado e enviado com *force push* a cada
  execução em que o banco mudou. Assim o histórico não cresce.
- **Primeira vez (carga inicial):** crie o repositório no GitHub, adicione o remoto
  (`git remote add origin https://github.com/<usuario>/<repo>.git`), envie o `main` e rode
  `powershell -ExecutionPolicy Bypass -File publicar_dados_iniciais.ps1` **uma vez** para criar a
  branch `dados` com o banco local. Em seguida ative *Settings > Pages > Source: GitHub Actions*
  e rode o workflow.
- Coleta rápida com falha parcial (código 1) ainda publica. Falha total (código 2) publica o
  último painel e marca a execução como falha.
- O painel publicado leva `noindex` (não aparece em buscadores), mas **o endereço é público**.
- Atenção: o GitHub **desativa agendamentos após 60 dias sem atividade** no repositório. O
  *force push* na branch `dados` a cada coleta costuma contar como atividade; se os
  agendamentos pararem, basta reativar em *Actions* ou fazer qualquer commit.
- Os horários agendados do GitHub podem atrasar alguns minutos.

## O que tem na pasta

| Arquivo / pasta | Para que serve |
|---|---|
| `Painel do Prefeito.html` | O painel pronto (um arquivo só, com tudo embutido). |
| `Abrir Painel do Prefeito.bat` | Abre o painel em tela cheia no Microsoft Edge (modo quiosque). |
| `.github\workflows\coleta.yml` | Coleta agendada e publicação no GitHub Pages. |
| `publicar_dados_iniciais.ps1` | Cria a branch `dados` no GitHub (uma vez). |
| `testar_acesso.py`, `modo_do_evento.py`, `verificar_db.py` | Auxiliares do workflow. |
| `executar_coleta.bat` | Faz uma coleta agora (`--rapido` ou `--completo`). |
| `registrar_tarefa.ps1` / `remover_tarefa.ps1` | Agendam / removem as coletas automáticas no Windows. |
| `gerar_painel.py` | Refaz o HTML a partir do banco, sem coletar. |
| `dados\monitor.db` | Banco de dados (SQLite) local (ignorado pelo git; na nuvem fica na branch `dados`). |
| `dados\dados_painel.json` | Os mesmos dados do painel em JSON (para conferência). |
| `logs\coletor.log` | Histórico de execuções e erros. |
| `painel\` | Modelo visual do painel (HTML/CSS/JS). Só mexe quem for alterar o visual. |
| `CONTRATO_DADOS.md` | Formato dos dados entre a coleta e o painel. |
| `tests\` | Testes automáticos (`python -m unittest discover -s tests`). |

## Como abrir no computador do prefeito

1. Com a coleta na nuvem, preencha `"url_publica"` no `config.json` com o endereço do GitHub
   Pages (ex.: `"https://usuario.github.io/repo/"`).
2. Dê dois cliques em **`Abrir Painel do Prefeito.bat`**. Ele abre essa URL no Microsoft Edge em
   tela cheia (modo quiosque), sem barra de endereço. Para sair: **Alt + F4**. O computador só
   precisa de internet e do Edge.
3. O painel **recarrega sozinho a cada 5 minutos**. Não precisa apertar F5.

**Uso local (sem a nuvem):** se `url_publica` for `null`, o `.bat` abre o arquivo local
`Painel do Prefeito.html`, gerado pela coleta feita no próprio computador (`executar_coleta.bat`
e, se quiser, o agendamento abaixo). Copie a pasta para onde for usar.

## Como funciona a coleta

- **Coleta rápida** (`--rapido`, padrão): mês atual e mês anterior. Leva cerca de 3 minutos
  (o portal demora ~1 minuto por mês quando se pedem todas as secretarias).
- **Coleta completa** (`--completo`): todos os meses do ano (cerca de 15 a 20 minutos).
  Roda uma vez por dia, de madrugada.
- **QDD / dotações** (quanto cada secretaria pode gastar e quanto já usou): baixa o Anexo 11 de
  todos os órgãos. Entra na coleta completa e, na rápida, só se a última leitura tiver mais de
  3 horas.
- Se nada mudou no portal, o banco não grava de novo (só registra que conferiu). Se algo mudou,
  guarda uma nova "foto" do mês, e as diferenças viram as **movimentações** do painel.
- Se o portal estiver fora do ar, o painel continua mostrando o último dado bom e exibe um aviso
  de status. A coleta tenta de novo na execução seguinte.
- O painel é regenerado ao final de **toda** execução.

Execução manual (na pasta do projeto):

```
executar_coleta.bat --rapido
executar_coleta.bat --completo
python coletar.py --completo --exercicio 2026
python gerar_painel.py
```

Códigos de saída do coletor: `0` tudo certo; `1` falha em algum mês; `2` falha total.

## Agendamento automático (Windows)

Em um PowerShell, dentro desta pasta:

```
powershell -ExecutionPolicy Bypass -File registrar_tarefa.ps1
```

Cria duas tarefas para o usuário conectado (sem senha guardada):

- **Monitor Prefeito - Coleta rápida**: a cada 30 minutos, das 06:30 às 19:00, todos os dias.
- **Monitor Prefeito - Coleta completa**: todos os dias às 05:30.

Se uma execução ainda estiver rodando quando chegar a próxima, a nova é ignorada; cada execução
tem limite de 3 horas. O computador precisa estar **ligado e com o usuário conectado** nesses
horários. Para remover: `powershell -ExecutionPolicy Bypass -File remover_tarefa.ps1`.

## Limites (leia antes de apresentar)

- O Portal da Transparência atualiza seus dados **em geral uma vez por dia**. "Tempo real" aqui
  significa **coleta a cada 30 minutos**: se o portal mudar durante o dia, o painel mostra em
  até ~30 minutos, mas não antecipa o que o portal ainda não publicou.
- A API aberta **não informa o número do empenho** nem o histórico de cada lançamento. As
  "movimentações" do painel são calculadas pela **diferença entre duas coletas** no nível de
  credor (o que subiu ou desceu de empenhado, liquidado e pago). Vários lançamentos entre duas
  coletas aparecem somados, e o horário é o da coleta, não o do lançamento.
- A primeira coleta de cada mês é só linha de base: não gera movimentações.
- Os totais do painel são a **soma dos meses coletados**. Meses ainda não coletados aparecem
  zerados; rode `--completo` ao menos uma vez.
- Dotação autorizada, saldo e % usado vêm do Anexo 11 e valem para o **mês do QDD** indicado no
  painel (`qdd_posicao`). O realizado do QDD é o empenhado líquido acumulado no ano.
- Os nomes das secretarias vêm do portal; o nome curto é gerado automaticamente.
- Valores negativos de empenhado em um mês podem ocorrer (anulações de empenhos de meses
  anteriores). É o que o portal informa.

## Em caso de problema

| Sintoma | O que fazer |
|---|---|
| Painel com faixa de aviso / "dados desatualizados" | Veja `logs\coletor.log`. Se o portal estava fora do ar, resolve sozinho. Rode `executar_coleta.bat --rapido`. |
| `Painel do Prefeito.html` não existe | Rode `executar_coleta.bat` uma vez. |
| Tela não recarrega no gabinete | Confira a internet e o `url_publica`; reabra com o `.bat`. Veja a aba *Actions* do repositório. |
| Workflow falha com "Branch 'dados' não existe" | Rode `publicar_dados_iniciais.ps1` uma vez. |
| Workflow `teste_acesso` falha | O portal pode estar bloqueando servidores fora do Brasil; a coleta precisará rodar localmente. |
| Quer refazer o visual | Edite os arquivos de `painel\` e rode `python gerar_painel.py`. |

## Logo, ícone do app e miniatura

- A logo do topo (`painel\img\logo_topo_recortado.webp`) é embutida no HTML em base64 (arquivo único).
- Ícones do app/atalho e miniatura do WhatsApp ficam em `painel\img\icones\` (PNG já prontos) e o
  `painel\manifest.webmanifest` descreve o app; o workflow copia tudo para o site (`icones\`).
  O endereço absoluto da miniatura vem de `url_publica` no `config.json`.
- O modo TV alterna sozinho apenas entre *Visão geral* e *Hoje*; secretarias só abrem por toque.

## Para quem mantém o código

Python 3.13+. Dependências: `pypdf` (só para ler o PDF do QDD), `openpyxl` (reservado) e
`tzdata` (fuso de Brasília no Windows). Datas "de hoje" vêm de `monitor_prefeito/relogio.py`
(`agora()`, sempre horário de Brasília).
Módulos em `monitor_prefeito\`: `api` (API de despesas), `parser` (hierarquia achatada),
`storage` (SQLite e deduplicação por hash), `diff`, `movimentacoes`, `dados_painel`
(`build_dados`, contrato JSON), `painel` (HTML único), `coleta`, `qdd_rede` (replay do
formulário GeneXus do portal), `qdd_pdf` (leitura do Anexo 11 por posição do texto), `qdd_db`,
`qdd_coleta`, `nomes`. O intervalo de órgãos do QDD usa o par `vORGAO_CODIGO_FINAL_1` /
`vORGAO_CODIGO_INICIAL_1` (nessa ordem) do formulário do portal.
