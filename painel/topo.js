(function () {
  'use strict';
  var P = window.P;
  var RECARGA_MS = 5 * 60 * 1000;
  var AVISO_ANTES_MS = 5000;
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
    return partes.length ? partes.join(' ') : null;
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
    var aviso = $('aviso'), msg = textoAviso(agora);
    if (msg !== (aviso.hidden ? null : aviso.textContent)) {
      aviso.textContent = msg || '';
      aviso.hidden = !msg;
      P.rolagem.atualizar();
    }
  };

  P.montarTopo = function () {
    if (P.D) {
      $('topo-titulo').textContent = 'Prefeitura de Barra do Garças — Execução do Orçamento ' + P.D.exercicio;
      $('topo-titulo-mini').textContent = 'Barra do Garças — ' + P.D.exercicio;
      $('topo-titulo-curto').textContent = 'Barra do Garças — Orçamento ' + P.D.exercicio;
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
    P.atualizarTopo();
    setInterval(P.atualizarTopo, 1000);
  };

  /* o servidor reescreve o arquivo; a página só precisa recarregar */
  P.agendarRecarga = function () {
    setTimeout(function () { $('topo-recarga').hidden = false; }, RECARGA_MS - AVISO_ANTES_MS);
    setTimeout(function () { P.salvar(); location.reload(); }, RECARGA_MS);
  };
})();
