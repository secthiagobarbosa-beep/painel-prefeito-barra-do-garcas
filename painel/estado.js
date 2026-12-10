(function () {
  'use strict';
  var P = window.P;
  var CHAVE = 'painel.prefeito.v1';

  P.S = { tela: 'geral', cod: null, voltar: 'geral', escala: 1, tvPref: true, tvIdx: 0, scroll: 0 };
  P.D = null;
  P.secs = [];
  P.porCod = {};
  P.alertasPor = {};

  var ORDEM_NIVEL = { info: 1, atencao: 2, critico: 3 };

  /* ---------- dados ---------- */
  P.carregar = function () {
    var d = null;
    try {
      d = JSON.parse(document.getElementById('dados').textContent);
    } catch (e) {
      d = null;
    }
    if (!d || typeof d !== 'object' || !d.totais) { P.D = null; return; }
    d.status = d.status || { ok: true, mensagem: '' };
    d.hoje = d.hoje || { empenhado: 0, liquidado: 0, pago: 0, n_movimentos: 0 };
    d.meses = d.meses || [];
    d.movimentacoes = d.movimentacoes || [];
    d.alertas = d.alertas || [];
    P.secs = (d.secretarias || []).map(function (s) {
      s.hoje = s.hoje || { empenhado: 0, liquidado: 0, pago: 0 };
      s.meses = s.meses || [];
      s.maiores_credores = s.maiores_credores || [];
      s.acoes = s.acoes || [];
      s.nome_curto = s.nome_curto || s.nome || '';
      s.nome = s.nome || s.nome_curto;
      return s;
    }).sort(function (a, b) { return P.n(b.empenhado) - P.n(a.empenhado); });
    P.porCod = {};
    P.secs.forEach(function (s) { P.porCod[s.codigo] = s; });
    P.alertasPor = {};
    d.alertas.forEach(function (a) {
      var c = a.secretaria_codigo;
      if (c == null) return;
      var atual = P.alertasPor[c] || { nivel: 'info', textos: [] };
      if ((ORDEM_NIVEL[a.nivel] || 1) > ORDEM_NIVEL[atual.nivel]) atual.nivel = a.nivel;
      atual.textos.push(a.texto);
      P.alertasPor[c] = atual;
    });
    P.D = d;
  };

  /* percentual do orçamento autorizado já reservado (empenhado) */
  P.pctUsado = function (o) {
    if (!o || o.autorizado == null || !(o.autorizado > 0)) return null;
    return P.n(o.empenhado) / o.autorizado * 100;
  };

  /* ---------- estado salvo ---------- */
  P.salvar = function () {
    try {
      var el = document.getElementById('tela');
      P.S.scroll = el ? el.scrollTop : 0;
      localStorage.setItem(CHAVE, JSON.stringify(P.S));
    } catch (e) { /* armazenamento indisponível: segue sem salvar */ }
  };

  P.lerHash = lerHash;
  function lerHash() {
    var h = (location.hash || '').replace('#', '');
    if (h === 'geral' || h === 'secretarias' || h === 'hoje') return { tela: h };
    var m = /^sec-(.+)$/.exec(h);
    return m ? { tela: 'sec', cod: decodeURIComponent(m[1]) } : null;
  }

  P.restaurar = function () {
    var salvo = null;
    try { salvo = JSON.parse(localStorage.getItem(CHAVE) || 'null'); } catch (e) { salvo = null; }
    if (salvo && typeof salvo === 'object') {
      ['tela', 'cod', 'voltar', 'escala', 'tvPref', 'tvIdx', 'scroll'].forEach(function (k) {
        if (salvo[k] !== undefined) P.S[k] = salvo[k];
      });
    }
    var hash = lerHash();
    if (hash) { P.S.tela = hash.tela; P.S.cod = hash.cod || null; P.S.scroll = 0; }
    var e = Number(P.S.escala);
    P.S.escala = (e >= 1 && e <= 1.6) ? e : 1;
    P.S.tvPref = P.S.tvPref !== false;
  };

  P.aplicarEscala = function () {
    document.documentElement.style.fontSize = (22 * P.S.escala) + 'px';
    document.body.classList.toggle('letra-grande', P.S.escala > 1.15);
  };

  /* ---------- navegação ---------- */
  P.ir = function (tela, cod, opc) {
    opc = opc || {};
    var S = P.S;
    if (tela === 'sec') {
      if (opc.voltar) S.voltar = opc.voltar;
      else if (S.tela === 'geral' || S.tela === 'secretarias') S.voltar = S.tela;
      else if (S.tela !== 'sec') S.voltar = 'geral';
    }
    S.tela = tela;
    S.cod = tela === 'sec' ? cod : null;
    S.scroll = 0;
    try {
      history.replaceState(null, '', '#' + (tela === 'sec' ? 'sec-' + encodeURIComponent(cod) : tela));
    } catch (e) { /* file:// restrito em alguns navegadores */ }
    P.render(opc);
    P.salvar();
  };

  P.voltar = function () { P.ir(P.S.voltar === 'secretarias' ? 'secretarias' : 'geral'); };
})();
