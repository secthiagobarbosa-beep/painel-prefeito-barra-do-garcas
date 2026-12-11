(function () {
  'use strict';
  var P = window.P;
  var CONSULTA = '(max-width: 699px), (max-height: 499px) and (orientation: landscape)';

  /* celular: tela estreita, ou celular deitado (altura baixa) */
  P.mobile = function () { return !!(window.matchMedia && matchMedia(CONSULTA).matches); };

  P.modoMovel = P.mobile();

  P.aplicarModo = function () {
    P.modoMovel = P.mobile();
    document.body.classList.toggle('movel', P.modoMovel);
    if (P.aplicarEscala) P.aplicarEscala();
  };

  /* chamado depois de redimensionar: troca de modo refaz a tela; senão só reencaixa */
  P.reajustar = function () {
    if (P.mobile() !== P.modoMovel) {
      P.aplicarModo();
      P.render({ semFoco: true });
    } else {
      P.preencher();
    }
  };
})();
