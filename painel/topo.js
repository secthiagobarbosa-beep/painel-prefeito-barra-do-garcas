(function () {
  'use strict';
  var P = window.P;
  var RECARGA_MS = 5 * 60 * 1000;
  var VELHO_MS = 24 * 3600 * 1000;

  function $(id) { return document.getElementById(id); }

  function textoAviso(agora) {
    var D = P.D;
    if (!D) return null;
    var partes = [];
    var portal = P.parse(D.dados_do_portal_em);
    if (D.status && D.status.ok === false) {
      partes.push('⚠ ' + (D.status.mensagem || 'Houve um problema na última atualização dos dados.'));
    }
    if (!portal) {
      partes.push('⚠ Não foi possível saber quando os dados foram atualizados.');
    } else if (agora - portal > VELHO_MS) {
      partes.push('⚠ Os dados não são atualizados desde ' + P.diaExtenso(portal) + ', às ' + P.hhmm(portal) + '.');
    }
    var info = D.status && typeof D.status.info === 'string' ? D.status.info.trim() : '';
    if (!partes.length && !info) return null;
    return { texto: partes.length ? partes.join(' ') + (info ? ' ℹ ' + info : '') : 'ℹ ' + info, info: !partes.length };
  }

  P.atualizarTopo = function () {
    var agora = new Date(), D = P.D;
    $('topo-data').textContent = P.dataExtensa(agora);
    $('topo-data-curta').textContent = P.diaSemanaCurto(agora) + ', ' + P.diaMes(agora) + '/' + agora.getFullYear();
    $('topo-relogio').textContent = P.hhmm(agora);
    var portal = D ? P.parse(D.dados_do_portal_em) : null;
    $('topo-atual').textContent = portal
      ? (P.chaveDia(portal) === P.chaveDia(agora)
        ? 'Atualizado às ' + P.hhmm(portal)
        : 'Atualizado em ' + P.diaMes(portal) + ' às ' + P.hhmm(portal))
      : '';
    var aviso = $('aviso'), r = textoAviso(agora), msg = r ? r.texto : null;
    if (msg !== (aviso.hidden ? null : aviso.textContent)) {
      aviso.textContent = msg || '';
      aviso.hidden = !msg;
      aviso.className = r && r.info ? 'aviso aviso-info' : 'aviso';
      aviso.setAttribute('role', r && r.info ? 'status' : 'alert');
      P.rolagem.atualizar();
    }
    /* virou o dia em Brasília (TV aberta a noite toda): refaz a tela para trocar "Hoje" por "Em dd/mm" etc. */
    var dia = P.diaBrasilia(agora);
    var mudou = !!P.diaRef && dia !== P.diaRef;
    P.diaRef = dia; /* antes de redesenhar, que chama esta função de novo */
    if (mudou && P.redesenhar) P.redesenhar();
  };

  P.montarTopo = function () {
    if (P.D) {
      $('topo-ano').textContent = 'Orçamento ' + P.D.exercicio;
    }
    function mudar(delta) {
      return function () {
        var e = Math.round((P.S.escala + delta) * 10) / 10;
        P.S.escala = Math.max(1, Math.min(1.6, e));
        P.aplicarEscala();
        P.salvar();
        P.preencherDepois();
      };
    }
    $('letra-menos').addEventListener('click', mudar(-0.1));
    $('letra-mais').addEventListener('click', mudar(0.1));
    var logo = $('logo-topo');
    if (logo && !logo.complete) logo.addEventListener('load', P.preencherDepois);
    P.atualizarTopo();
    setInterval(P.atualizarTopo, 1000);
  };

  P.recargaMs = RECARGA_MS;
})();
