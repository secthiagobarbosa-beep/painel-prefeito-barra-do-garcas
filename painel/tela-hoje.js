(function () {
  'use strict';
  var P = window.P;
  var h = P.h;
  var LIMITE = 120;
  var SEM_HOJE = 'Ainda não há movimentações registradas hoje.';
  var EXPLICA = 'O painel mostra aqui cada novo empenho, liquidação e pagamento assim que o portal da transparência for atualizado.';

  var ICONES = { pagamento: '🟢', empenho: '🔵', liquidacao: '🟠', anulacao: '↩' };

  function frase(m) {
    var sec = h('strong', null, m.secretaria || 'Prefeitura');
    var val = h('strong', { class: 'v' }, P.brl(m.valor));
    var cr = m.credor ? h('span', { class: 'credor' }, m.credor) : null;
    switch (m.tipo) {
      case 'pagamento': return [sec, ' pagou ', val, cr ? ' para ' : '', cr];
      case 'empenho': return [sec, ' reservou (empenhou) ', val, cr ? ' para ' : '', cr];
      case 'liquidacao': return [sec, ' recebeu e atestou (liquidou) ', val, cr ? ' de ' : '', cr];
      case 'anulacao': return [sec, ' anulou ', val, cr ? ' de ' : '', cr];
      default: return [sec, ' movimentou ', val, cr ? ' — ' : '', cr];
    }
  }

  function evento(m, d) {
    return h('li', { class: 'ev ' + m.tipo }, [
      h('span', { class: 'hora' }, P.hhmm(d)),
      h('span', { class: 'ev-ico', 'aria-hidden': 'true' }, ICONES[m.tipo] || '•'),
      h('span', { class: 'ev-txt' }, frase(m))
    ]);
  }

  function resumo(H) {
    return h('p', { class: 'hoje-resumo' }, [
      'Hoje: ', P.icone('empenhado'), ' reservou ', h('strong', null, P.extenso(H.empenhado)), ' · ',
      P.icone('liquidado'), ' recebeu ', h('strong', null, P.extenso(H.liquidado)), ' · ',
      P.icone('pago'), ' pagou ', h('strong', null, P.extenso(H.pago))
    ]);
  }

  function rotuloDia(d, agora) {
    var ontem = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate() - 1);
    return (P.chaveDia(d) === P.chaveDia(ontem) ? 'ontem, ' : '') + P.diaExtenso(d);
  }

  P.telaHoje = function () {
    var agora = new Date();
    var chaveHoje = P.chaveDia(agora);
    var movs = P.D.movimentacoes.map(function (m) { return { m: m, d: P.parse(m.quando) }; })
      .filter(function (x) { return x.d; })
      .sort(function (a, b) { return b.d - a.d; });
    var deHoje = movs.filter(function (x) { return P.chaveDia(x.d) === chaveHoje; });
    var corpo, aviso = null;

    if (deHoje.length) {
      corpo = deHoje;
    } else if (movs.length) {
      var ultimo = P.chaveDia(movs[0].d);
      corpo = movs.filter(function (x) { return P.chaveDia(x.d) === ultimo; });
      aviso = [
        h('p', { class: 'vazio-t' }, SEM_HOJE),
        h('p', null, EXPLICA),
        h('p', { class: 'vazio-ult' }, 'Abaixo, as últimas movimentações — ' + rotuloDia(corpo[0].d, agora) + '.')
      ];
    } else {
      corpo = [];
      aviso = [h('p', { class: 'vazio-t' }, SEM_HOJE), h('p', null, EXPLICA)];
    }
    return h('div', { class: 'tela tela-fixa' }, [
      h('h1', { class: 'titulo-tela' }, 'O que aconteceu hoje'),
      deHoje.length ? resumo(P.D.hoje) : null,
      aviso ? h('section', { class: 'vazio' }, aviso) : null,
      corpo.length
        ? P.paginado({
          itens: corpo.slice(0, LIMITE), tag: 'ul', classe: 'feed', minW: 36, altura: 3.7, gap: .5, aria: 'polite',
          item: function (x) { return evento(x.m, x.d); },
          rotulo: corpo.length > LIMITE ? 'Mostrando as ' + LIMITE + ' movimentações mais recentes' : ''
        })
        : null
    ]);
  };
})();
