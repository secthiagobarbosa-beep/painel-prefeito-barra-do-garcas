(function () {
  'use strict';
  var P = window.P;
  var h = P.h;

  /* um dos três números: Empenhado / Liquidado / Pago */
  P.metrica = function (tipo, valor, hojeVal, compacta) {
    var m = P.METRICAS[tipo];
    return h('article', { class: 'metrica ' + m.classe + (compacta ? ' compacta' : '') }, [
      h('div', { class: 'm-cab' }, [
        P.icone(tipo), h('strong', null, m.rot), h('span', { class: 'm-expl' }, '— ' + m.expl)
      ]),
      P.dinheiro(valor, 'grande'),
      h('div', { class: 'exato' }, P.brl(valor)),
      h('div', { class: 'm-hoje' },
        P.n(hojeVal) > 0 ? [P.rotuloHoje() + ': + ', h('strong', null, P.extenso(hojeVal))] : P.rotuloHoje() + ': nada novo')
    ]);
  };

  /* faixa de orçamento com frase simples; "frase" = início da frase */
  P.orcamento = function (obj, frase, compacto) {
    var pct = P.pctUsado(obj);
    if (pct == null) {
      return h('section', { class: 'orc orc-nd' }, [
        h('p', { class: 'orc-frase' }, 'Orçamento ainda não disponível'),
        h('p', { class: 'orc-sub' }, 'O valor autorizado para este ano ainda não foi informado.')
      ]);
    }
    var nivel = P.nivelPct(pct);
    var saldo = obj.saldo_dotacao != null ? obj.saldo_dotacao : obj.autorizado - P.n(obj.empenhado);
    var fim = saldo >= 0
      ? 'Sobram ' + P.extenso(saldo) + ' para gastar até o fim do ano.'
      : '⚠ O orçamento autorizado foi ultrapassado em ' + P.extenso(-saldo) + '.';
    var sub = '(' + P.extenso(obj.empenhado) + ' reservados de ' + P.extenso(obj.autorizado) + ')';
    var frasePct = [nivel ? '⚠ ' : '', frase + ' ', h('strong', { class: 'orc-pct' }, P.pct(pct)), ' do orçamento autorizado'];
    if (compacto) {
      return h('section', { class: 'orc orc-compacto ' + nivel }, [
        h('div', { class: 'orc-linha' }, [
          h('p', { class: 'orc-frase' }, [frasePct, ' ', h('span', { class: 'orc-sub' }, sub)]),
          h('p', { class: 'orc-fim' }, fim)
        ]),
        P.barra(pct)
      ]);
    }
    return h('section', { class: 'orc ' + nivel }, [
      h('p', { class: 'orc-frase' }, frasePct),
      h('p', { class: 'orc-sub' }, sub),
      P.barra(pct),
      h('p', { class: 'orc-fim' }, fim)
    ]);
  };

  /* selo "⚠ Atenção" quando a secretaria tem alerta */
  P.selo = function (cod) {
    var a = P.alertasPor[cod];
    if (!a) return null;
    var rot = a.nivel === 'critico' ? '⚠ Crítico' : (a.nivel === 'atencao' ? '⚠ Atenção' : 'ℹ Aviso');
    return h('span', { class: 'selo selo-' + a.nivel }, rot);
  };

  P.vazio = function (titulo, texto) {
    return h('section', { class: 'vazio' }, [h('p', { class: 'vazio-t' }, titulo), texto ? h('p', null, texto) : null]);
  };
})();
