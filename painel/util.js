(function () {
  'use strict';
  var P = window.P = window.P || {};

  var MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho',
    'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  var DIAS = ['domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira',
    'sexta-feira', 'sábado'];
  P.MESES = MESES;

  P.METRICAS = {
    empenhado: { rot: 'Empenhado', expl: 'dinheiro reservado', curta: 'reservado', classe: 'emp', ico: '■' },
    liquidado: { rot: 'Liquidado', expl: 'serviço ou produto entregue', curta: 'entregue', classe: 'liq', ico: '▲' },
    pago: { rot: 'Pago', expl: 'dinheiro que já saiu', curta: 'já saiu', classe: 'pag', ico: '●' }
  };

  /* ---------- DOM ---------- */
  P.anexar = function (el, kids) {
    if (kids == null || kids === false) return el;
    if (!Array.isArray(kids)) kids = [kids];
    kids.forEach(function (c) {
      if (c == null || c === false) return;
      if (Array.isArray(c)) P.anexar(el, c);
      else el.appendChild(c.nodeType ? c : document.createTextNode(String(c)));
    });
    return el;
  };

  P.h = function (tag, attrs, kids) {
    var el = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v == null || v === false) return;
        if (k === 'class') el.className = v;
        else if (k === 'text') el.textContent = v;
        else if (k.indexOf('on') === 0 && typeof v === 'function') el.addEventListener(k.slice(2), v);
        else el.setAttribute(k, v === true ? '' : v);
      });
    }
    return P.anexar(el, kids);
  };

  P.rem = function () { return parseFloat(getComputedStyle(document.documentElement).fontSize) || 22; };

  /* ---------- números e dinheiro ---------- */
  P.n = function (v) { return (typeof v === 'number' && isFinite(v)) ? v : 0; };

  P.num = function (v, dec) {
    var partes = Math.abs(v).toFixed(dec).split('.');
    partes[0] = partes[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return (v < 0 && Number(Math.abs(v).toFixed(dec)) !== 0 ? '-' : '') + partes.join(',');
  };

  P.brl = function (v) { return 'R$ ' + P.num(P.n(v), 2); };

  function umaCasa(x) {
    var s = P.num(x, 1);
    return s.replace(/,0$/, '');
  }

  /* devolve { num, unit } para escrever valores grandes por extenso */
  P.partes = function (v) {
    v = P.n(v);
    var a = Math.abs(v), sinal = v < 0 ? '-' : '';
    if (a >= 999500) {
      var tipo = a >= 999.95e6 ? 'b' : 'm';
      var q = tipo === 'b' ? a / 1e9 : a / 1e6;
      var t = umaCasa(q);
      var um = t === '1';
      return { num: sinal + t, unit: tipo === 'b' ? (um ? 'bilhão' : 'bilhões') : (um ? 'milhão' : 'milhões') };
    }
    if (a >= 1000) {
      var k = a / 1000;
      return { num: sinal + (k < 10 ? umaCasa(k) : P.num(k, 0)), unit: 'mil' };
    }
    return { num: sinal + P.num(a, 2), unit: '' };
  };

  P.extenso = function (v) {
    var p = P.partes(v);
    return 'R$ ' + p.num + (p.unit ? ' ' + p.unit : '');
  };

  P.dinheiro = function (v, tam) {
    var p = P.partes(v);
    return P.h('span', { class: 'din din-' + (tam || 'medio') }, [
      P.h('span', { class: 'din-rs' }, 'R$'),
      P.h('span', { class: 'din-num' }, p.num),
      p.unit ? P.h('span', { class: 'din-un' }, p.unit) : null
    ]);
  };

  P.pct = function (v) { return Math.round(v) + '%'; };

  P.nivelPct = function (pct) { return pct >= 98 ? 'critico' : (pct >= 90 ? 'atencao' : ''); };

  P.barra = function (pct) {
    var w = Math.max(0, Math.min(100, pct));
    return P.h('div', {
      class: 'trilho ' + P.nivelPct(pct), role: 'progressbar',
      'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': Math.round(pct)
    }, P.h('div', { class: 'preench', style: 'width:' + w + '%' }));
  };

  P.icone = function (tipo) {
    var m = P.METRICAS[tipo];
    return P.h('span', { class: 'ico ico-' + m.classe, 'aria-hidden': 'true' }, m.ico);
  };

  /* ---------- datas ---------- */
  P.parse = function (iso) {
    if (!iso) return null;
    var d = new Date(iso);
    return isNaN(d.getTime()) ? null : d;
  };

  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function dois(n) { return (n < 10 ? '0' : '') + n; }

  P.diaExtenso = function (d) {
    return DIAS[d.getDay()] + ', ' + d.getDate() + ' de ' + MESES[d.getMonth()];
  };
  P.dataExtensa = function (d) {
    return cap(P.diaExtenso(d)) + ' de ' + d.getFullYear();
  };
  P.diaSemanaCurto = function (d) { return cap(DIAS[d.getDay()].slice(0, 3)); };
  P.hhmm = function (d) { return dois(d.getHours()) + ':' + dois(d.getMinutes()); };
  P.diaMes = function (d) { return dois(d.getDate()) + '/' + dois(d.getMonth() + 1); };
  P.chaveDia = function (d) { return d.getFullYear() + '-' + dois(d.getMonth() + 1) + '-' + dois(d.getDate()); };

  /* dia de hoje em Brasília (AAAA-MM-DD), mesmo que o aparelho esteja em outro fuso */
  P.diaBrasilia = function (d) {
    try {
      var f = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit' });
      var t = f.format(d);
      if (/^\d{4}-\d{2}-\d{2}$/.test(t)) return t;
    } catch (e) { /* cai no cálculo abaixo */ }
    var b = new Date(d.getTime() - 3 * 3600 * 1000);
    return b.getUTCFullYear() + '-' + dois(b.getUTCMonth() + 1) + '-' + dois(b.getUTCDate());
  };

  /* "hoje.data" dos dados é de outro dia que não o de hoje em Brasília? (dados antigos sem a data: não) */
  P.hojeDefasado = function () {
    var dt = P.D && P.D.hoje && P.D.hoje.data;
    return !!dt && dt !== P.diaBrasilia(new Date());
  };

  /* "Hoje" ou, se os números são de outro dia, "Em 11/12" */
  P.rotuloHoje = function () {
    if (!P.hojeDefasado()) return 'Hoje';
    var dt = P.D.hoje.data;
    return 'Em ' + dt.slice(8, 10) + '/' + dt.slice(5, 7);
  };

  /* ---------- texto ---------- */
  var MINUSCULAS = { de: 1, da: 1, do: 1, das: 1, dos: 1, e: 1, em: 1, a: 1, o: 1, para: 1, com: 1, na: 1, no: 1, nas: 1, nos: 1, ao: 1, aos: 1, por: 1 };
  var SIGLAS = { SUS: 1, PSF: 1, ESF: 1, FUNDEB: 1, IPTU: 1, ISS: 1, CRAS: 1, CREAS: 1, UBS: 1, UPA: 1, MDE: 1, PAB: 1,
    SAMU: 1, FMS: 1, ONG: 1, CMEI: 1, EMEI: 1, PNAE: 1, PNATE: 1, CAPS: 1, ASPS: 1, INSS: 1, FGTS: 1, COSIP: 1, CEO: 1,
    TFD: 1, BPC: 1, IGD: 1, ACS: 1, ACE: 1, EJA: 1, II: 1, III: 1, IV: 1, MT: 1, SAAE: 1, PASEP: 1, PIS: 1, TI: 1, ME: 1 };

  /* "2451 - MANUTENÇÃO DA SAÚDE" -> "Manutenção da Saúde" (mais fácil de ler) */
  P.legivel = function (txt) {
    var s = String(txt || '').replace(/^\s*\d+\s*-\s*/, '');
    if (s !== s.toUpperCase()) return s;
    return s.toLowerCase().split(/(\s+)/).map(function (w, i) {
      if (/^\s+$/.test(w) || !w) return w;
      if (SIGLAS[w.toUpperCase()]) return w.toUpperCase();
      if (i > 0 && MINUSCULAS[w]) return w;
      return w.charAt(0).toUpperCase() + w.slice(1);
    }).join('');
  };
})();
