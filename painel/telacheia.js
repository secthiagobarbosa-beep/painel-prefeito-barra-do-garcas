(function () {
  'use strict';
  /* Botão pequeno de tela cheia. Só aparece se o navegador permitir (no iPhone, não aparece).
     A atualização automática (a cada 5 min) troca os dados no lugar, sem recarregar a página,
     então a tela cheia se mantém (veja atualizar.js). */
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
