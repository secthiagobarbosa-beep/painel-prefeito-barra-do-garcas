(function () {
  'use strict';
  /* Atualização automática SEM recarregar a página (a tela cheia continua). A cada 5 min baixa de
     novo a própria página, extrai os dados (decifrando, se for a versão com senha) e redesenha a
     tela atual no lugar. Só recarrega por inteiro quando o programa do painel mudou e não há tela
     cheia, ou quando a chave guardada deixou de servir (aí aparece o login). */
  var P = window.P;
  var CHAVE_ACESSO = 'monitor-prefeito.chave.v2';
  var AAD_PAINEL = 'monitor-prefeito:painel:v1:';
  var TAM_IV = 12;
  var enc = new TextEncoder();
  var ocupado = false;
  var recargaPendente = false;

  function $(id) { return document.getElementById(id); }
  function telaCheia() { return !!(document.fullscreenElement || document.webkitFullscreenElement); }
  function versaoAtual() {
    var m = document.querySelector('meta[name="versao-app"]');
    return m ? m.getAttribute('content') : '';
  }

  function recarregar() {
    P.salvar();
    location.reload();
  }

  function dec64(t) {
    var b = atob(t), u = new Uint8Array(b.length);
    for (var i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return u;
  }

  /* devolve o HTML do painel decifrado com a chave guardada pelo login; lança se não servir */
  async function decifrar(cifrados) {
    var texto = null;
    try { texto = localStorage.getItem(CHAVE_ACESSO) || sessionStorage.getItem(CHAVE_ACESSO); } catch (e) { texto = null; }
    var i = texto ? texto.indexOf(':') : -1;
    if (i < 0) throw new Error('sem chave');
    var perfil = texto.slice(0, i);
    if (!cifrados[perfil]) throw new Error('perfil ausente');
    var chave = await crypto.subtle.importKey('raw', dec64(texto.slice(i + 1)), 'AES-GCM', false, ['decrypt']);
    var carga = dec64(cifrados[perfil]);
    var claro = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: carga.slice(0, TAM_IV), additionalData: enc.encode(AAD_PAINEL + perfil) },
      chave, carga.slice(TAM_IV));
    return new TextDecoder().decode(claro);
  }

  function esquecerChave() {
    try { localStorage.removeItem(CHAVE_ACESSO); } catch (e) { /* ignora */ }
    try { sessionStorage.removeItem(CHAVE_ACESSO); } catch (e) { /* ignora */ }
  }

  /* extrai {dados, versao} do HTML (do painel, ou da página de login com o painel cifrado) */
  async function extrair(html) {
    var doc = new DOMParser().parseFromString(html, 'text/html');
    var cifrado = doc.getElementById('cifrado');
    var protegidoAgora = !!cifrado;
    if (protegidoAgora) {
      var interno;
      try { interno = await decifrar(JSON.parse(cifrado.textContent)); } catch (e) { e.chaveInvalida = true; throw e; }
      doc = new DOMParser().parseFromString(interno, 'text/html');
    }
    var d = doc.getElementById('dados');
    var m = doc.querySelector('meta[name="versao-app"]');
    if (!d) throw new Error('sem dados');
    return { dados: d.textContent, versao: m ? m.getAttribute('content') : '', protegido: protegidoAgora };
  }

  /* troca os dados e redesenha a tela atual mantendo tela, página, rolagem e o resto do estado */
  P.aplicarDados = function (texto) {
    var el = $('tela'), topo = el.scrollTop, pagina = P.pag.i;
    P.carregar(texto);
    P.render({ semFoco: true });
    if (pagina > 0) P.irPagina(Math.min(pagina, Math.max(0, P.pag.total - 1)));
    el.scrollTop = topo;
    $('topo-ano').textContent = P.D ? 'Orçamento ' + P.D.exercicio : '';
    P.atualizarTopo();
    P.rolagem.atualizar();
  };

  function aviso(ligado) { var a = $('topo-recarga'); if (a) a.hidden = !ligado; }

  /* devolve 'igual' | 'atualizado' | 'recarregando' | 'adiado' | 'erro-rede' */
  P.atualizarAgora = async function () {
    if (ocupado) return 'ocupado';
    ocupado = true;
    aviso(true);
    try {
      var html;
      try {
        var r = await fetch(location.pathname + '?t=' + Date.now(), { cache: 'no-store' });
        if (!r.ok) throw new Error('http ' + r.status);
        html = await r.text();
      } catch (e) {
        if (location.protocol === 'file:' && !telaCheia()) { recarregar(); return 'recarregando'; }
        return 'erro-rede';
      }
      var novo;
      try { novo = await extrair(html); } catch (e) {
        if (e.chaveInvalida) { esquecerChave(); recarregar(); return 'recarregando'; }
        return 'erro-rede';
      }
      var protegidoAqui = $('btn-sair') && $('btn-sair').getAttribute('data-sair') === 'sim';
      if (novo.versao !== versaoAtual() || novo.protegido !== !!protegidoAqui) {
        if (!telaCheia()) { recarregar(); return 'recarregando'; }
        recargaPendente = true;
      }
      if (novo.dados === P.dadosTexto) return recargaPendente ? 'adiado' : 'igual';
      try { JSON.parse(novo.dados); } catch (e) { return 'erro-rede'; }
      P.aplicarDados(novo.dados);
      return recargaPendente ? 'adiado' : 'atualizado';
    } finally {
      ocupado = false;
      aviso(false);
    }
  };

  P.agendarRecarga = function () {
    setInterval(function () {
      if (recargaPendente && !telaCheia()) { recarregar(); return; }
      P.atualizarAgora();
    }, P.recargaMs);
    function saiuDaTelaCheia() { if (recargaPendente && !telaCheia()) recarregar(); }
    document.addEventListener('fullscreenchange', saiuDaTelaCheia);
    document.addEventListener('webkitfullscreenchange', saiuDaTelaCheia);
  };
})();
