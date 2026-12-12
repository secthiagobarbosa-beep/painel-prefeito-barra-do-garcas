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
  var TEMPO_MAX_MS = 45000;
  var FALHAS_PARA_AVISAR = 3;
  var ocupado = false;
  var falhasSeguidas = 0;
  var semConexaoDesde = null;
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

  /* baixa a página com limite de tempo (inclusive o download do corpo); devolve o texto */
  function baixar(url) {
    var ctl = typeof AbortController === 'function' ? new AbortController() : null;
    var timer, estourou = new Promise(function (_, rej) {
      timer = setTimeout(function () {
        if (ctl) ctl.abort();
        rej(new Error('tempo esgotado'));
      }, TEMPO_MAX_MS);
    });
    var pedido = fetch(url, ctl ? { cache: 'no-store', signal: ctl.signal } : { cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('http ' + r.status);
        return r.text();
      });
    pedido.catch(function () { /* o erro é tratado por quem espera a corrida */ });
    estourou.catch(function () { /* idem */ });
    /* a corrida garante o limite mesmo sem AbortController */
    return Promise.race([pedido, estourou]).then(
      function (t) { clearTimeout(timer); return t; },
      function (e) { clearTimeout(timer); throw e; }
    );
  }

  /* como achar o mesmo controle depois de redesenhar: por id ou por atributo de dados */
  var ATRIBUTOS_FOCO = ['data-cod', 'data-tela', 'data-foco'];
  function chaveFoco(el) {
    if (!el || el === document.body || el === document.documentElement) return null;
    if (el.id) return { id: el.id };
    for (var i = 0; i < ATRIBUTOS_FOCO.length; i++) {
      var v = el.getAttribute && el.getAttribute(ATRIBUTOS_FOCO[i]);
      if (v != null) return { attr: ATRIBUTOS_FOCO[i], valor: v };
    }
    return null;
  }
  function acharFoco(c) {
    if (c.id) return document.getElementById(c.id);
    var lista = document.querySelectorAll('[' + c.attr + ']');
    for (var i = 0; i < lista.length; i++) if (lista[i].getAttribute(c.attr) === c.valor) return lista[i];
    return null;
  }

  /* redesenha a tela atual mantendo tela, página, rolagem e o foco do controle (nunca cria foco novo) */
  P.redesenhar = function () {
    var el = $('tela'), topo = el.scrollTop, pagina = P.pag.i;
    var chave = chaveFoco(document.activeElement);
    P.render({ semFoco: true });
    if (pagina > 0) P.irPagina(Math.min(pagina, Math.max(0, P.pag.total - 1)));
    el.scrollTop = topo;
    if (chave) {
      var novo = acharFoco(chave);
      if (novo && novo !== document.activeElement && novo.focus) novo.focus({ preventScroll: true });
    }
    P.atualizarTopo();
    P.rolagem.atualizar();
  };

  /* troca os dados e redesenha */
  P.aplicarDados = function (texto) {
    P.carregar(texto);
    $('topo-ano').textContent = P.D ? 'Orçamento ' + P.D.exercicio : '';
    P.redesenhar();
  };

  /* depois de 3 falhas seguidas mostra, discretamente, desde quando está sem conexão */
  function registrarResultado(ok) {
    var el = $('topo-offline');
    if (ok) {
      falhasSeguidas = 0; semConexaoDesde = null;
      if (el) { el.hidden = true; el.textContent = ''; }
      return;
    }
    falhasSeguidas++;
    if (!semConexaoDesde) semConexaoDesde = new Date();
    if (el && falhasSeguidas >= FALHAS_PARA_AVISAR) {
      el.textContent = 'Sem conexão desde ' + P.hhmm(semConexaoDesde) + '; tentando de novo';
      el.hidden = false;
    }
  }

  function aviso(ligado) { var a = $('topo-recarga'); if (a) a.hidden = !ligado; }

  /* devolve 'igual' | 'atualizado' | 'recarregando' | 'adiado' | 'erro-rede' */
  P.atualizarAgora = async function () {
    if (ocupado) return 'ocupado';
    ocupado = true;
    aviso(true);
    try {
      var html;
      try {
        html = await baixar(location.pathname + '?t=' + Date.now());
      } catch (e) {
        if (location.protocol === 'file:' && !telaCheia()) { recarregar(); return 'recarregando'; }
        registrarResultado(false);
        return 'erro-rede';
      }
      registrarResultado(true);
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
