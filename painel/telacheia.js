(function () {
  'use strict';
  /* Botão pequeno de tela cheia. Só aparece se o navegador permitir (no iPhone, não aparece).
     Observação: o recarregamento automático (a cada 5 min) faz o navegador sair da tela cheia;
     para TV use o atalho em modo quiosque ou a tecla F11, que se mantêm. */
  var botao = document.getElementById('btn-tela-cheia');
  var raiz = document.documentElement;
  var pedir = raiz.requestFullscreen || raiz.webkitRequestFullscreen;
  var sair = document.exitFullscreen || document.webkitExitFullscreen;
  if (!botao || !pedir || !(document.fullscreenEnabled || document.webkitFullscreenEnabled)) return;

  function emTelaCheia() { return !!(document.fullscreenElement || document.webkitFullscreenElement); }

  function atualizar() {
    var ativo = emTelaCheia();
    botao.textContent = ativo ? '✕' : '⛶';
    botao.title = ativo ? 'Sair da tela cheia' : 'Tela cheia';
    botao.setAttribute('aria-label', botao.title);
  }

  botao.hidden = false;
  atualizar();
  botao.addEventListener('click', function () {
    var acao = emTelaCheia() ? sair.call(document) : pedir.call(raiz);
    if (acao && acao.catch) acao.catch(function () { /* navegador recusou; nada a fazer */ });
  });
  document.addEventListener('fullscreenchange', atualizar);
  document.addEventListener('webkitfullscreenchange', atualizar);
})();
