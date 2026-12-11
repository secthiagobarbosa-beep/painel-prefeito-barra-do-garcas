(function () {
  'use strict';
  var P = window.P;
  var SEGUNDOS = 20;
  var SEG_PAGINA = 10;
  var RETOMADA_MS = 180000;

  var rodando = false;
  var restante = SEGUNDOS;
  var total = SEGUNDOS;
  var ultimaAcao = Date.now();

  /* o rodízio alterna SÓ entre Visão geral e Hoje; secretarias só abrem por toque */
  function sequencia() {
    return [{ tela: 'geral' }, { tela: 'hoje' }];
  }

  function posicaoAtual(seq) {
    for (var i = 0; i < seq.length; i++) {
      if (seq[i].tela === P.S.tela) return i;
    }
    return -1;
  }

  function naRotacao() { return posicaoAtual(sequencia()) >= 0; }

  function mostrar() {
    var btn = document.getElementById('btn-tv');
    var t = document.getElementById('tv-t'), sub = document.getElementById('tv-s');
    var prog = document.getElementById('tv-prog');
    btn.setAttribute('aria-pressed', rodando ? 'true' : 'false');
    if (rodando) {
      t.textContent = '⏸ Modo TV ligado';
      sub.textContent = 'Visão geral ⇄ Hoje em ' + restante + ' s';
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
    i = (i + 1) % seq.length;
    P.S.tvIdx = i;
    P.ir(seq[i].tela, seq[i].cod || null, { semFoco: true, voltar: 'geral' });
    entrarNaTela();
  }

  function tique() {
    if (P.mobile()) { rodando = false; mostrar(); return; }
    var ocioso = Date.now() - ultimaAcao >= RETOMADA_MS;
    /* numa secretaria (ou na lista A–Z) o rodízio fica parado; depois de um tempo sem uso volta à Visão geral */
    if (rodando && !naRotacao()) rodando = false;
    if (P.S.tvPref && !rodando && ocioso) {
      if (!naRotacao()) P.ir('geral', null, { semFoco: true });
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
        else {
          rodando = true; P.S.tvPref = true;
          if (!naRotacao()) P.ir('geral', null, { semFoco: true });
          entrarNaTela();
        }
        P.salvar();
        mostrar();
      });
      setInterval(tique, 1000);
      mostrar();
    }
  };
})();
