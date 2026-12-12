(function () {
  'use strict';
  var P = window.P;
  var h = P.h;
  var LIMITE_LONGO = 26;

  function abrir(s, origem) {
    return function () { P.ir('sec', s.codigo, { voltar: origem }); };
  }

  function usoSecretaria(s) {
    var pct = P.pctUsado(s);
    if (pct == null) return h('span', { class: 'card-uso mudo' }, 'Orçamento ainda não disponível');
    return [
      h('span', { class: 'card-uso' }, [P.nivelPct(pct) ? '⚠ ' : '', 'Orçamento usado ', h('strong', null, P.pct(pct))]),
      P.barra(pct)
    ];
  }

  function cartao(s) {
    var tv = P.perfil === 'tv';
    return h(tv ? 'div' : 'button', tv ? { class: 'card fixo' } : { type: 'button', class: 'card', 'data-cod': s.codigo, onclick: abrir(s, 'geral') }, [
      h('span', { class: 'card-nome' + (s.nome_curto.length > LIMITE_LONGO ? ' longo' : '') }, s.nome_curto),
      h('span', { class: 'card-pago' }, [h('span', null, [P.icone('pago'), ' Pago']), P.selo(s.codigo)]),
      P.dinheiro(s.pago, 'medio'),
      usoSecretaria(s)
    ]);
  }

  P.telaGeral = function () {
    var D = P.D, T = D.totais, H = D.hoje;
    return h('div', { class: 'tela tela-fixa' }, [
      h('h2', { class: 'oculto' }, 'Visão geral do ano ' + D.exercicio),
      h('div', { class: 'metricas' }, [
        P.metrica('empenhado', T.empenhado, H.empenhado),
        P.metrica('liquidado', T.liquidado, H.liquidado),
        P.metrica('pago', T.pago, H.pago)
      ]),
      P.orcamento(T, 'A Prefeitura já usou', true),
      P.secs.length
        ? P.paginado({
          itens: P.secs, item: cartao, minW: 15, altura: 10, gap: .8, classe: 'grade',
          rotulo: P.perfil === 'tv' ? 'Secretarias e órgãos' : 'Secretarias e órgãos — toque em um quadro para ver os detalhes'
        })
        : P.vazio('Nenhuma secretaria com dados ainda.')
    ]);
  };

  function linha(s) {
    var pct = P.pctUsado(s);
    return h('button', { type: 'button', class: 'linha', 'data-cod': s.codigo, onclick: abrir(s, 'secretarias') }, [
      h('span', { class: 'linha-curto' + (s.nome_curto.length > 34 ? ' longo' : '') }, s.nome_curto),
      h('span', { class: 'linha-info' }, [
        P.icone('pago'), ' Pago ', h('strong', null, P.extenso(s.pago)), ' · ',
        pct == null ? 'Orçamento ainda não disponível' : ['Usado ', h('strong', null, P.pct(pct))],
        ' ', P.selo(s.codigo)
      ])
    ]);
  }

  /* lista A-Z */
  P.telaSecretarias = function () {
    var lista = P.secs.slice().sort(function (a, b) {
      return a.nome_curto.localeCompare(b.nome_curto, 'pt-BR');
    });
    return h('div', { class: 'tela tela-fixa' }, [
      h('h1', { class: 'titulo-tela' }, 'Secretarias e órgãos, em ordem alfabética'),
      lista.length
        ? P.paginado({ itens: lista, item: linha, minW: 26, altura: 4.6, gap: .55, classe: 'lista', rotulo: 'Toque em uma secretaria para ver os detalhes' })
        : P.vazio('Nenhuma secretaria com dados ainda.')
    ]);
  };
})();
