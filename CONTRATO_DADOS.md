# Contrato de dados — Painel do Prefeito

Interface (painel/) e coleta (Python) se comunicam SOMENTE por este objeto JSON,
embutido no HTML gerado em `<script id="dados" type="application/json">`
(o gerador troca o marcador `/*__DADOS__*/` do template; todo `<` vira `<`).

Valores monetários: número em reais (float, 2 casas). Datas: ISO 8601 local
("2026-12-10T13:05:00"). Meses: 1..12. Textos em pt-BR, já com acentos corretos.

```json
{
  "versao": 1,
  "gerado_em": "2026-12-10T13:05:00",
  "dados_do_portal_em": "2026-12-10T13:03:00",
  "exercicio": 2026,
  "mes_atual": 12,
  "status": { "ok": true, "mensagem": "", "meses_pendentes": [], "info": "" },

  "totais": {
    "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0,
    "autorizado": 0.0, "saldo_dotacao": 0.0,
    "pct_pago_sobre_empenhado": 0.0,
    "qdd_posicao": "dezembro/2026"
  },

  "hoje": { "data": "2026-12-10", "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0, "n_movimentos": 0 },

  "meses": [ { "mes": 1, "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0 } ],

  "secretarias": [
    {
      "codigo": "07",
      "nome": "SECRETARIA MUNICIPAL DE SAÚDE",
      "nome_curto": "Saúde",
      "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0,
      "autorizado": 0.0, "saldo_dotacao": 0.0,
      "pct_dotacao_usada": 0.0,
      "hoje": { "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0 },
      "meses": [ { "mes": 1, "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0 } ],
      "maiores_credores": [ { "nome": "", "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0 } ],
      "acoes": [ { "nome": "2451 - MANUTENÇÃO ...", "empenhado": 0.0, "liquidado": 0.0, "pago": 0.0, "autorizado": 0.0, "saldo_dotacao": 0.0 } ]
    }
  ],

  "movimentacoes": [
    {
      "quando": "2026-12-10T13:03:00",
      "secretaria_codigo": "07",
      "secretaria": "Saúde",
      "credor": "ENERGISA MATO GROSSO",
      "tipo": "pagamento",
      "estagio": "pagamento",
      "valor": 0.0,
      "mes": 12
    }
  ],

  "alertas": [ { "secretaria_codigo": "13", "secretaria": "Desenvolvimento Urbano", "nivel": "atencao", "texto": "Já usou 95% do orçamento" } ]
}
```

Regras:
- `secretarias`: ordenadas por `empenhado` desc; `maiores_credores` top 10 por pago; `acoes` top 10 por empenhado.
- `autorizado`/`saldo_dotacao`/`pct_dotacao_usada`: do QDD (Anexo 11); `null` quando indisponível.
  Percentuais (`pct_*`) sempre na escala 0–100.
- `movimentacoes`: últimas 100, mais recentes primeiro. `tipo` ∈ `empenho | liquidacao | pagamento | anulacao`.
  Derivadas da diferença entre coletas consecutivas do mesmo mês (delta > 0 de empenhado → empenho,
  liquidado → liquidacao, pago → pagamento; delta < 0 → anulacao com valor positivo).
  A primeira coleta de um mês é linha de base e não gera movimentação.
- `estagio`: empenho, liquidacao ou pagamento, inclusive nas anulações.
- `status.meses_pendentes`: meses sem conferência bem-sucedida ou cuja última tentativa falhou.
- `status.info`: mensagem informativa independente das pendências, vazia por padrão.
- `hoje.data`: data de referência do resumo (AAAA-MM-DD).
- `hoje`: soma das movimentações cujo `quando` é a data de hoje.
- `alertas`: `nivel` ∈ `info | atencao | critico`. Ex.: dotação usada ≥ 90% → atencao, ≥ 98% → critico; coleta com falha → status.
- `nome_curto`: sem "SECRETARIA MUNICIPAL DE/DA/DO", capitalizado ("Educação, Esporte e Lazer"); fundos e órgãos sem "SECRETARIA" ficam com o nome capitalizado.
