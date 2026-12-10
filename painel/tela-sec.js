(function () {
  'use strict';
  var P = window.P;
  var h = P.h;

  function blocoCredores(s) {
    var lista = s.maiores_credores.slice(0, 10);
    return h('section', { class: 'bloco' }, [
      h('h2', null, 'Para quem mais pagou'),
      lista.length ? h('ol', { class: 'rol' }, lista.map(function (c) {
        return h('li', null, [
          h('span', { class: 'nome' }, c.nome),
          h('span', { class: 'val' }, [P.icone('pago'), ' ', h('strong', null, P.extenso(c.pago)),
            h('small', null, P.brl(c.pago))])
        ]);
      })) : P.vazio('Nenhum pagamento registrado ainda.')
    ]);
  }

  function blocoAcoes(s) {
    var lista = s.acoes.slice(0, 10);
    var max = lista.reduce(function (m, a) { return Math.max(m, P.n(a.empenhado)); }, 0) || 1;
    return h('section', { class: 'bloco span2' }, [
      h('h2', null, 'Em que gastou'),
      h('p', { class: 'bloco-nota' }, 'As dez ações com mais dinheiro reservado (empenhado).'),
      lista.length ? h('ol', { class: 'rol acoes' }, lista.map(function (a) {
        var w = Math.max(0, Math.min(100, P.n(a.empenhado) / max * 100));
        return h('li', null, [
          h('div', { class: 'acao-topo' }, [
            h('span', { class: 'nome' }, P.legivel(a.nome)),
            h('span', { class: 'val' }, [P.icone('empenhado'), ' ', h('strong', null, P.extenso(a.empenhado))])
          ]),
          h('div', { class: 'mini-trilho' }, h('div', { class: 'mini', style: 'width:' + w + '%' })),
          h('div', { class: 'acao-pago' }, [P.icone('pago'), ' Pago: ' + P.extenso(a.pago)])
        ]);
      })) : P.vazio('Nenhuma ação registrada ainda.')
    ]);
  }

  P.telaSec = function (s) {
    var alerta = P.alertasPor[s.codigo];
    var D = P.D;
    return h('div', { class: 'tela' }, [
      h('div', { class: 'sec-topo' }, [
        h('button', { type: 'button', class: 'btn-voltar', id: 'btn-voltar', onclick: P.voltar }, '← Voltar'),
        h('h1', null, s.nome)
      ]),
      alerta ? h('div', { class: 'alerta-sec alerta-' + alerta.nivel }, [P.selo(s.codigo), ' ', alerta.textos.join(' • ')]) : null,
      h('section', { class: 'bloco' }, [
        h('div', { class: 'metricas' }, [
          P.metrica('empenhado', s.empenhado, s.hoje.empenhado, true),
          P.metrica('liquidado', s.liquidado, s.hoje.liquidado, true),
          P.metrica('pago', s.pago, s.hoje.pago, true)
        ]),
        P.orcamento(s, 'Já usou')
      ]),
      h('div', { class: 'sec-grade' }, [
        h('section', { class: 'bloco' }, [h('h2', null, 'Mês a mês em ' + D.exercicio), P.grafico(s.meses, D.mes_atual)]),
        blocoCredores(s),
        blocoAcoes(s)
      ])
    ]);
  };
})();
