(function () {
  'use strict';
  var P = window.P;
  var h = P.h;
  var LIMITE_NOME = 26;

  function abrir(s, origem) {
    return function () { P.ir('sec', s.codigo, { voltar: origem }); };
  }

  function nomes(s, classe) {
    var longo = s.nome_curto.length > LIMITE_NOME && s.nome && s.nome !== s.nome_curto;
    return [
      h('span', { class: classe }, s.nome_curto),
      longo ? h('span', { class: 'card-completo' }, P.legivel(s.nome)) : null
    ];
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
    return h('button', { type: 'button', class: 'card', onclick: abrir(s, 'geral') }, [
      nomes(s, 'card-nome'),
      h('span', { class: 'card-pago' }, [P.icone('pago'), ' Pago']),
      P.dinheiro(s.pago, 'medio'),
      usoSecretaria(s),
      P.selo(s.codigo)
    ]);
  }

  P.telaGeral = function () {
    var D = P.D, T = D.totais, H = D.hoje;
    return h('div', { class: 'tela' }, [
      h('h2', { class: 'oculto' }, 'Visão geral do ano ' + D.exercicio),
      h('div', { class: 'metricas' }, [
        P.metrica('empenhado', T.empenhado, H.empenhado),
        P.metrica('liquidado', T.liquidado, H.liquidado),
        P.metrica('pago', T.pago, H.pago)
      ]),
      P.orcamento(T, 'A Prefeitura já usou', true),
      h('h2', { class: 'subtitulo' }, 'Secretarias e órgãos — toque em um quadro para ver os detalhes'),
      P.secs.length
        ? h('div', { class: 'grade' }, P.secs.map(cartao))
        : P.vazio('Nenhuma secretaria com dados ainda.')
    ]);
  };

  function linha(s) {
    var pct = P.pctUsado(s);
    return h('button', { type: 'button', class: 'linha', onclick: abrir(s, 'secretarias') }, [
      h('span', { class: 'linha-nome' }, nomes(s, 'linha-curto')),
      h('span', { class: 'linha-pago' }, [P.icone('pago'), ' Pago ', P.dinheiro(s.pago, 'pequeno')]),
      h('span', { class: 'linha-uso' }, pct == null ? 'Orçamento ainda não disponível' : ['Usado ', h('strong', null, P.pct(pct))]),
      h('span', { class: 'linha-selo' }, P.selo(s.codigo))
    ]);
  }

  /* lista A-Z */
  P.telaSecretarias = function () {
    var lista = P.secs.slice().sort(function (a, b) {
      return a.nome_curto.localeCompare(b.nome_curto, 'pt-BR');
    });
    return h('div', { class: 'tela' }, [
      h('h1', { class: 'titulo-tela' }, 'Secretarias e órgãos, em ordem alfabética'),
      lista.length ? h('div', { class: 'lista' }, lista.map(linha)) : P.vazio('Nenhuma secretaria com dados ainda.')
    ]);
  };
})();
