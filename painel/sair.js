(function () {
  'use strict';
  /* Botão "Sair": só aparece no painel protegido por senha (data-sair="sim"). */
  var CHAVE_ACESSO = 'monitor-prefeito.chave.v1';
  var botao = document.getElementById('btn-sair');
  if (!botao) return;
  botao.addEventListener('click', function () {
    if (!window.confirm('Deseja sair do painel neste aparelho?\nSerá preciso entrar de novo com usuário e senha.')) return;
    try { localStorage.removeItem(CHAVE_ACESSO); } catch (e) { /* sem armazenamento */ }
    try { sessionStorage.removeItem(CHAVE_ACESSO); } catch (e) { /* sem armazenamento */ }
    window.location.reload();
  });
})();
