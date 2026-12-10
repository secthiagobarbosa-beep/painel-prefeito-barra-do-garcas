(function () {
  'use strict';
  var P = window.P;
  var reduzido = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  function tela() { return document.getElementById('tela'); }

  function rolar(sentido) {
    var el = tela();
    el.scrollBy({ top: sentido * el.clientHeight * 0.75, behavior: reduzido ? 'auto' : 'smooth' });
  }

  P.rolagem = {
    atualizar: function () {
      var el = tela(), caixa = document.getElementById('rolagem');
      var sobra = el.scrollHeight - el.clientHeight > 6;
      caixa.classList.toggle('oculta', !sobra);
      var cima = document.getElementById('rol-cima'), baixo = document.getElementById('rol-baixo');
      cima.classList.toggle('off', el.scrollTop <= 2);
      baixo.classList.toggle('off', el.scrollTop + el.clientHeight >= el.scrollHeight - 2);
    },
    iniciar: function () {
      document.getElementById('rol-cima').addEventListener('click', function () { rolar(-1); });
      document.getElementById('rol-baixo').addEventListener('click', function () { rolar(1); });
      tela().addEventListener('scroll', P.rolagem.atualizar, { passive: true });
      window.addEventListener('resize', P.rolagem.atualizar);
      /* setas e PageUp/PageDown rolam a tela mesmo sem foco nela */
      document.addEventListener('keydown', function (e) {
        var passo = { ArrowDown: 80, ArrowUp: -80 }[e.key];
        var el = tela();
        if (e.target !== document.body) return;
        if (passo) el.scrollBy(0, passo);
        else if (e.key === 'PageDown') rolar(1);
        else if (e.key === 'PageUp') rolar(-1);
        else if (e.key === 'Home') el.scrollTo(0, 0);
        else if (e.key === 'End') el.scrollTo(0, el.scrollHeight);
        else return;
        e.preventDefault();
      });
    }
  };
})();
