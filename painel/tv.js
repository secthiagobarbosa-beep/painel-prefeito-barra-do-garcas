(function () {
  'use strict';
  var P = window.P;
  var SEGUNDOS = 20;
  var SEG_PAGINA = 10;
  var RETOMADA_MS = 120000;
  var TOP_SECRETARIAS = 8;

  var rodando = false;
  var restante = SEGUNDOS;
  var total = SEGUNDOS;
  var ultimaAcao = Date.now();

  function sequencia() {
    var seq = [{ tela: 'geral' }, { tela: 'hoje' }];
    P.secs.slice(0, TOP_SECRETARIAS).forEach(function (s) { seq.push({ tela: 'sec', cod: s.codigo }); });
    return seq;
  }

  function posicaoAtual(seq) {
    for (var i = 0; i < seq.length; i++) {
      if (seq[i].tela === P.S.tela && (seq[i].cod || null) === (P.S.cod || null)) return i;
    }
    return -1;
  }

  function mostrar() {
    var btn = document.getElementById('btn-tv');
    var t = document.getElementById('tv-t'), sub = document.getElementById('tv-s');
    var prog = document.getElementById('tv-prog');
    btn.setAttribute('aria-pressed', rodando ? 'true' : 'false');
    if (rodando) {
      t.textContent = '⏸ Modo TV ligado';
      sub.textContent = 'troca de tela em ' + restante + ' s';
      prog.style.width = (restante / total * 100) + '%';
    } else if (P.S.tvPref) {
      var falta = Math.max(0, Math.ceil((RETOMADA_MS - (Date.now() - ultimaAcao)) / 1000));
      t.textContent = '▶ Modo TV em pausa';
      sub.textContent = 'volta em ' + Math.floor(falta / 60) + ':' + (falta % 60 < 10 ? '0' : '') + (falta % 60);
      prog.style.width = '0%';
    } else {
      t.textContent = '▶ Modo TV desligado';
      sub.textContent = 'toque para ligar';
      prog.style.width = '0%';
    }
  }

  /* telas com várias páginas: 10 s por página (no máximo 4 páginas do feed de hoje) */
  function paginas() {
    var n = P.pag.total || 1;
    return P.S.tela === 'hoje' ? Math.min(n, 4) : n;
  }

  function entrarNaTela() {
    var n = paginas();
    total = n > 1 ? SEG_PAGINA * n : SEGUNDOS;
    restante = total;
  }

  function paginar() {
    P.irPagina(Math.round((total - restante) / SEG_PAGINA));
  }

  function avancar() {
    var seq = sequencia();
    var i = posicaoAtual(seq);
    if (i < 0) i = Math.min(P.S.tvIdx, seq.length - 1);
    i = (i + 1) % seq.length;
    P.S.tvIdx = i;
    P.ir(seq[i].tela, seq[i].cod || null, { semFoco: true, voltar: 'geral' });
    entrarNaTela();
  }

  function tique() {
    if (P.mobile()) { rodando = false; mostrar(); return; }
    if (P.S.tvPref && !rodando && Date.now() - ultimaAcao >= RETOMADA_MS) {
      rodando = true;
      entrarNaTela();
    } else if (rodando) {
      restante -= 1;
      if (restante <= 0) avancar();
      else if (total > SEGUNDOS && (total - restante) % SEG_PAGINA === 0) paginar();
    }
    mostrar();
  }

  function interacao(e) {
    ultimaAcao = Date.now();
    if (e.target && e.target.closest && e.target.closest('#btn-tv')) return;
    if (rodando) { rodando = false; mostrar(); }
  }

  P.tv = {
    iniciar: function () {
      rodando = P.S.tvPref && !P.mobile();
      entrarNaTela();
      ['pointerdown', 'keydown', 'wheel', 'touchstart'].forEach(function (ev) {
        document.addEventListener(ev, interacao, { capture: true, passive: true });
      });
      document.getElementById('btn-tv').addEventListener('click', function () {
        ultimaAcao = Date.now();
        if (rodando) { rodando = false; P.S.tvPref = false; }
        else { rodando = true; P.S.tvPref = true; entrarNaTela(); }
        P.salvar();
        mostrar();
      });
      setInterval(tique, 1000);
      mostrar();
    }
  };
})();
