(function () {
  'use strict';
  var P = window.P;
  var h = P.h;
  var NS = 'http://www.w3.org/2000/svg';
  var SERIES = [['empenhado', 'emp'], ['liquidado', 'liq'], ['pago', 'pag']];
  var CURTOS = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];

  function s(tag, attrs, kids) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (kids != null) e.appendChild(typeof kids === 'string' ? document.createTextNode(kids) : kids);
    return e;
  }

  function passo(faixa) {
    var bruto = faixa / 4;
    var mag = Math.pow(10, Math.floor(Math.log(bruto) / Math.LN10));
    var f = bruto / mag;
    var n = f <= 1 ? 1 : (f <= 2 ? 2 : (f <= 2.5 ? 2.5 : (f <= 5 ? 5 : 10)));
    return n * mag;
  }

  function dec(x) { return Math.abs(x * 10 - Math.round(x * 10)) < 1e-6 && Math.round(x * 10) % 10 === 0 ? 0 : 1; }

  function rotulo(v) {
    var a = Math.abs(v), sg = v < 0 ? '-' : '';
    if (a < 1e-9) return '0';
    if (a >= 1e6) return sg + P.num(a / 1e6, dec(a / 1e6)) + ' mi';
    if (a >= 1e3) return sg + P.num(a / 1e3, dec(a / 1e3)) + ' mil';
    return sg + P.num(a, 0);
  }

  function ordenar(meses) {
    var por = {};
    (meses || []).forEach(function (m) { por[m.mes] = m; });
    var out = [];
    for (var i = 1; i <= 12; i++) out.push(por[i] || { mes: i, empenhado: 0, liquidado: 0, pago: 0 });
    return out;
  }

  /* gráfico de barras: 12 meses x 3 barras, aceita valores negativos (anulações) */
  P.grafico = function (mesesBrutos, mesAtual) {
    var meses = ordenar(mesesBrutos);
    var W = 900, H = 400, ml = 104, mr = 8, mt = 16, mb = 52;
    var pw = W - ml - mr, ph = H - mt - mb;
    var max = 0, min = 0;
    meses.forEach(function (m) {
      SERIES.forEach(function (sr) { var v = P.n(m[sr[0]]); if (v > max) max = v; if (v < min) min = v; });
    });
    if (max === 0 && min === 0) max = 1;
    var st = passo(max - min);
    var topo = Math.ceil(max / st - 1e-9) * st, base = Math.floor(min / st + 1e-9) * st;
    function y(v) { return mt + ph * (topo - v) / (topo - base); }

    var svg = s('svg', {
      viewBox: '0 0 ' + W + ' ' + H, role: 'img',
      'aria-label': 'Gráfico de barras mês a mês, com valores empenhados, liquidados e pagos em reais'
    });
    for (var k = 0, n = Math.round((topo - base) / st); k <= n; k++) {
      var v = base + k * st;
      svg.appendChild(s('line', { x1: ml, x2: W - mr, y1: y(v), y2: y(v), class: Math.abs(v) < 1e-9 ? 'g-zero' : 'g-grade' }));
      svg.appendChild(s('text', { x: ml - 10, y: y(v) + 8, 'text-anchor': 'end' }, rotulo(v)));
    }
    var gw = pw / 12, bw = Math.min(20, (gw - 8) / 3), gap = 2, tot = 3 * bw + 2 * gap;
    meses.forEach(function (m, i) {
      var x0 = ml + i * gw + (gw - tot) / 2;
      var atual = m.mes === mesAtual;
      if (atual) svg.appendChild(s('rect', { x: ml + i * gw + 1, y: mt, width: gw - 2, height: ph, class: 'g-atual' }));
      SERIES.forEach(function (sr, j) {
        var val = P.n(m[sr[0]]);
        var yv = y(val), y0 = y(0);
        var r = s('rect', {
          x: x0 + j * (bw + gap), y: Math.min(yv, y0), width: bw,
          height: val === 0 ? 0 : Math.max(1.5, Math.abs(yv - y0)), class: 'b-' + sr[1]
        });
        r.appendChild(s('title', {}, P.MESES[m.mes - 1] + ' — ' + P.METRICAS[sr[0]].rot + ': ' + P.brl(val)));
        svg.appendChild(r);
      });
      svg.appendChild(s('text', {
        x: ml + i * gw + gw / 2, y: H - mb + 32, 'text-anchor': 'middle', class: atual ? 'g-mes-atual' : ''
      }, CURTOS[i]));
    });

    var legenda = h('div', { class: 'legenda' }, SERIES.map(function (sr) {
      var m = P.METRICAS[sr[0]];
      return h('span', { class: 'leg-item' }, [P.icone(sr[0]), h('strong', null, m.rot), ' (' + m.expl + ')']);
    }));
    return h('figure', { class: 'grafico' }, [
      h('p', { class: 'graf-nota' }, 'Valores em reais, mês a mês. Barras abaixo da linha zero são anulações.'),
      svg, legenda
    ]);
  };
})();
