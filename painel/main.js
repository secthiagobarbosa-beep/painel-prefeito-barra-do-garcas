(function () {
  'use strict';
  var P = window.P;

  P.telaErro = function () {
    return P.vazio('Os dados do painel não estão disponíveis.',
      'Aguarde alguns minutos. Se continuar assim, avise o setor de tecnologia.');
  };

  function construir() {
    var S = P.S;
    if (!P.D) return P.telaErro();
    if (S.tela === 'sec') {
      var s = P.porCod[S.cod];
      if (s) return P.telaSec(s);
      S.tela = 'geral'; S.cod = null;
    }
    if (S.tela === 'secretarias') return P.telaSecretarias();
    if (S.tela === 'hoje') return P.telaHoje();
    return P.telaGeral();
  }

  P.render = function (opc) {
    var el = document.getElementById('tela');
    el.textContent = '';
    P.preenchedores = [];
    P.pag.total = 1;
    P.pag.i = 0;
    el.appendChild(construir());
    P.preencher();
    el.scrollTop = 0;
    var ativa = P.S.tela === 'sec' ? P.S.voltar : P.S.tela;
    Array.prototype.forEach.call(document.querySelectorAll('.aba'), function (b) {
      if (b.getAttribute('data-tela') === ativa) b.setAttribute('aria-current', 'page');
      else b.removeAttribute('aria-current');
    });
    if (!opc || !opc.semFoco) {
      var voltar = document.getElementById('btn-voltar');
      (voltar || el).focus({ preventScroll: true });
    }
    P.rolagem.atualizar();
  };

  function teclas(e) {
    if (e.key === 'Escape' && P.S.tela === 'sec') { e.preventDefault(); P.voltar(); }
    else if (e.key === 'ArrowRight' && P.pag.total > 1) { e.preventDefault(); P.mudarPagina(1); }
    else if (e.key === 'ArrowLeft' && P.pag.total > 1) { e.preventDefault(); P.mudarPagina(-1); }
  }

  function iniciar() {
    P.carregar();
    if (P.perfil === 'tv') {
      var aba = document.querySelector('.aba[data-tela="secretarias"]');
      if (aba) aba.parentNode.removeChild(aba);
    }
    P.restaurar();
    P.aplicarModo();
    P.rolagem.iniciar();
    Array.prototype.forEach.call(document.querySelectorAll('.aba'), function (b) {
      b.addEventListener('click', function () { P.ir(b.getAttribute('data-tela')); });
    });
    document.addEventListener('keydown', teclas);
    P.montarTopo();
    P.render({ semFoco: true });
    var el = document.getElementById('tela');
    var topo = P.rolagemSalva();
    if (topo > 0) { el.scrollTop = topo; P.rolagem.atualizar(); }
    /* segunda passada depois que o navegador termina de montar a janela (tela cheia, fontes) */
    window.addEventListener('load', function () { setTimeout(P.preencher, 300); });
    P.tv.iniciar();
    P.agendarRecarga();
    window.addEventListener('hashchange', function () {
      var hs = P.lerHash();
      if (hs && (hs.tela !== P.S.tela || (hs.cod || null) !== (P.S.cod || null))) P.ir(hs.tela, hs.cod || null);
    });
    window.addEventListener('pagehide', P.salvar);
    window.addEventListener('resize', P.preencherDepois);
    window.addEventListener('orientationchange', P.preencherDepois);
  }

  iniciar();
})();
