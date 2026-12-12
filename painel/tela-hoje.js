(function () {
  'use strict';
  var P = window.P;
  var h = P.h;
  var LIMITE = 120;
  var SEM_HOJE = 'Ainda não há movimentações registradas hoje.';
  var EXPLICA = 'Aqui aparecem as mudanças que o painel percebeu hoje no portal da transparência: cada novo empenho (dinheiro reservado), liquidação (serviço ou produto recebido) e pagamento.';
  var SEM_VERIFICACAO = 'A primeira verificação de hoje no portal ainda não chegou.';
  var REDUZIU = {
    empenho: 'no valor reservado (empenho)',
    liquidacao: 'no valor atestado (liquidação)',
    pagamento: 'no valor pago'
  };

  var ICONES = { pagamento: '🟢', empenho: '🔵', liquidacao: '🟠', anulacao: '↩' };

  function frase(m) {
    var sec = h('strong', null, m.secretaria || 'Prefeitura');
    var val = h('strong', { class: 'v' }, P.brl(m.valor));
    var cr = m.credor ? h('span', { class: 'credor' }, m.credor) : null;
    switch (m.tipo) {
      case 'pagamento': return [sec, ' pagou ', val, cr ? ' para ' : '', cr];
      case 'empenho': return [sec, ' reservou (empenhou) ', val, cr ? ' para ' : '', cr];
      case 'liquidacao': return [sec, ' recebeu e atestou (liquidou) ', val, cr ? ' de ' : '', cr];
      case 'anulacao':
        if (REDUZIU[m.estagio]) return [sec, ' teve redução de ', val, ' ' + REDUZIU[m.estagio], cr ? ' — ' : '', cr];
        return [sec, ' anulou ', val, cr ? ' de ' : '', cr];
      default: return [sec, ' movimentou ', val, cr ? ' — ' : '', cr];
    }
  }

  /* "referente a novembro" quando o lançamento é de um mês diferente do dia em que apareceu */
  function notaMes(m, d) {
    var mes = Number(m.mes);
    if (!(mes >= 1 && mes <= 12) || mes === d.getMonth() + 1) return null;
    return h('span', { class: 'ev-mes' }, ' (referente a ' + P.MESES[mes - 1] + ')');
  }

  function evento(m, d) {
    return h('li', { class: 'ev ' + m.tipo }, [
      h('span', { class: 'hora' }, P.hhmm(d)),
      h('span', { class: 'ev-ico', 'aria-hidden': 'true' }, ICONES[m.tipo] || '•'),
      h('span', { class: 'ev-txt' }, [frase(m), notaMes(m, d)])
    ]);
  }

  function resumo(H) {
    return h('p', { class: 'hoje-resumo' }, [
      P.rotuloHoje() + ': ', P.icone('empenhado'), ' reservou ', h('strong', null, P.extenso(H.empenhado)), ' · ',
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
    var corpo, aviso = null, defasado = P.hojeDefasado();

    if (deHoje.length) {
      corpo = deHoje;
    } else if (movs.length) {
      var ultimo = P.chaveDia(movs[0].d);
      corpo = movs.filter(function (x) { return P.chaveDia(x.d) === ultimo; });
      aviso = [
        h('p', { class: 'vazio-t' }, defasado ? SEM_VERIFICACAO : SEM_HOJE),
        h('p', null, EXPLICA),
        h('p', { class: 'vazio-ult' }, 'Abaixo, as últimas movimentações — ' + rotuloDia(corpo[0].d, agora) + '.')
      ];
    } else {
      corpo = [];
      aviso = [h('p', { class: 'vazio-t' }, defasado ? SEM_VERIFICACAO : SEM_HOJE), h('p', null, EXPLICA)];
    }
    /* o que a lista mostra é o dia de hoje.data? então os totais e a contagem valem para ela */
    var hd = P.D.hoje, dia = corpo.length ? P.chaveDia(corpo[0].d) : '';
    var daData = !!hd.data && hd.data === dia;
    var total = (deHoje.length || daData) ? Math.max(P.n(hd.n_movimentos), corpo.length) : corpo.length;
    var mostradas = Math.min(corpo.length, LIMITE);
    var rotulo = total > mostradas ? 'Mostrando as ' + mostradas + ' mais recentes de ' + total : '';
    return h('div', { class: 'tela tela-fixa' }, [
      h('h1', { class: 'titulo-tela' }, 'O que mudou hoje no portal'),
      aviso ? null : h('p', { class: 'bloco-nota' }, 'Mudanças que o painel percebeu hoje no portal da transparência.'),
      deHoje.length || daData ? resumo(hd) : null,
      aviso ? h('section', { class: 'vazio' }, aviso) : null,
      corpo.length
        ? P.paginado({
          itens: corpo.slice(0, LIMITE), tag: 'ul', classe: 'feed', minW: 36, altura: 3.7, gap: .5, aria: 'polite',
          item: function (x) { return evento(x.m, x.d); },
          rotulo: rotulo
        })
        : null
    ]);
  };
})();
