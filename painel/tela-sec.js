(function () {
  'use strict';
  var P = window.P;
  var h = P.h;
  var LINHA_CREDOR = 2.9;
  var LINHA_ACAO = 3.9;

  function colunaUnica() {
    return !(window.matchMedia && matchMedia('(min-width: 1200px) and (min-height: 740px) and (orientation: landscape)').matches);
  }

  function bloco(titulo, nota, classe) {
    var area = h('div', { class: 'lista-area' });
    return { area: area, el: h('section', { class: 'bloco ' + (classe || '') }, [h('h2', null, titulo), nota ? h('p', { class: 'bloco-nota' }, nota) : null, area]) };
  }

  function linhaCredor(c) {
    return h('li', null, [
      h('span', { class: 'nome' }, c.nome),
      h('span', { class: 'val' }, [P.icone('pago'), ' ', h('strong', null, P.extenso(c.pago))])
    ]);
  }

  function linhaAcao(maximo) {
    return function (a) {
      var w = Math.max(0, Math.min(100, P.n(a.empenhado) / maximo * 100));
      return h('li', null, [
        h('div', { class: 'acao-topo' }, [
          h('span', { class: 'nome' }, P.legivel(a.nome)),
          h('span', { class: 'val' }, [P.icone('empenhado'), ' ', h('strong', null, P.extenso(a.empenhado))])
        ]),
        h('div', { class: 'mini-trilho' }, h('div', { class: 'mini', style: 'width:' + w + '%' })),
        h('div', { class: 'acao-pago' }, [P.icone('pago'), ' Pago: ' + P.extenso(a.pago)])
      ]);
    };
  }

  P.telaSec = function (s) {
    var D = P.D, alerta = P.alertasPor[s.codigo];
    var creds = s.maiores_credores.slice(0, 10), acoes = s.acoes.slice(0, 10);
    var maxAcao = acoes.reduce(function (m, a) { return Math.max(m, P.n(a.empenhado)); }, 0) || 1;

    var graf = h('div', { class: 'graf-area' });
    var blocoGraf = h('section', { class: 'bloco bloco-graf' }, [
      h('h2', null, 'Mês a mês em ' + D.exercicio + ' (valores em reais)'),
      graf, P.legendaGrafico()
    ]);
    var bc = bloco('Para quem mais pagou', null, 'bloco-lista');
    var ba = bloco('Em que gastou', 'As ações com mais dinheiro reservado (empenhado).', 'bloco-lista');

    P.preenchedores.push(function () {
      var fs = Math.max(14, P.rem() * .85);
      graf.textContent = '';
      if (graf.clientWidth > 50 && graf.clientHeight > 50) {
        graf.appendChild(P.grafico(s.meses, D.mes_atual, graf.clientWidth, graf.clientHeight, fs));
      }
      var solta = colunaUnica();
      if (creds.length) P.listaAjustada(bc.area, creds, LINHA_CREDOR, linhaCredor, solta);
      else { bc.area.textContent = ''; bc.area.appendChild(P.vazio('Nenhum pagamento registrado ainda.')); }
      if (acoes.length) P.listaAjustada(ba.area, acoes, LINHA_ACAO, linhaAcao(maxAcao), solta);
      else { ba.area.textContent = ''; ba.area.appendChild(P.vazio('Nenhuma ação registrada ainda.')); }
    });

    return h('div', { class: 'tela tela-fixa tela-sec' }, [
      h('div', { class: 'sec-topo' }, [
        h('button', { type: 'button', class: 'btn-voltar', id: 'btn-voltar', onclick: P.voltar }, '← Voltar'),
        h('h1', null, s.nome)
      ]),
      alerta ? h('div', { class: 'alerta-sec alerta-' + alerta.nivel }, [P.selo(s.codigo), ' ', alerta.textos.join(' • ')]) : null,
      h('div', { class: 'sec-corpo' }, [
        h('div', { class: 'sec-col sec-esq' }, [
          h('section', { class: 'bloco bloco-num' }, [
            h('div', { class: 'metricas' }, [
              P.metrica('empenhado', s.empenhado, s.hoje.empenhado, true),
              P.metrica('liquidado', s.liquidado, s.hoje.liquidado, true),
              P.metrica('pago', s.pago, s.hoje.pago, true)
            ]),
            P.orcamento(s, 'Já usou', true)
          ]),
          blocoGraf
        ]),
        h('div', { class: 'sec-col sec-dir' }, [bc.el, ba.el])
      ])
    ]);
  };
})();
