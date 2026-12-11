(function () {
  'use strict';
  /* Entrada com usuário e senha: a senha abre a chave do painel (PBKDF2 + AES-GCM, WebCrypto) e a
     chave decifra o painel inteiro, que então substitui esta página. Formato: monitor_prefeito/cripto.py */
  var CHAVE_ACESSO = 'monitor-prefeito.chave.v2';
  var AAD_PAINEL = 'monitor-prefeito:painel:v1:';
  var TAM_IV = 12;
  var enc = new TextEncoder();
  function $(id) { return document.getElementById(id); }
  $('sem-js').hidden = true;

  function dec64(t) {
    var b = atob(t), u = new Uint8Array(b.length);
    for (var i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return u;
  }
  function enc64(u) {
    var s = '';
    for (var i = 0; i < u.length; i++) s += String.fromCharCode(u[i]);
    return btoa(s);
  }
  function hex(buf) {
    return Array.prototype.map.call(new Uint8Array(buf), function (x) { return ('0' + x.toString(16)).slice(-2); }).join('');
  }

  var subtle = window.crypto && window.crypto.subtle;
  var usuarios, cifrado;
  try {
    usuarios = JSON.parse($('usuarios').textContent);
    cifrado = JSON.parse($('cifrado').textContent);
  } catch (e) { usuarios = null; }

  function mostrarErro(msg) { var e = $('erro'); e.textContent = msg; e.hidden = !msg; }

  function mostrarForm() {
    $('abrindo').hidden = true;
    $('form').hidden = false;
    $('usuario').focus();
  }

  /* decifra o painel do perfil com a chave do perfil (bytes) e troca a página por ele */
  async function abrirPainel(perfil, bytesChave) {
    if (!cifrado[perfil]) throw new Error('perfil desconhecido');
    var chave = await subtle.importKey('raw', bytesChave, 'AES-GCM', false, ['decrypt']);
    var carga = dec64(cifrado[perfil]);
    var claro = await subtle.decrypt({ name: 'AES-GCM', iv: carga.slice(0, TAM_IV), additionalData: enc.encode(AAD_PAINEL + perfil) },
      chave, carga.slice(TAM_IV));
    var html = new TextDecoder().decode(claro);
    document.open();
    document.write(html);
    document.close();
  }

  /* a senha de derivação é "usuario\nsenha": sem o usuário certo, a senha certa não abre nada */
  async function desembrulhar(entrada, nome, senha, iteracoes) {
    var claro = nome + '\n' + senha.normalize('NFC');
    var base = await subtle.importKey('raw', enc.encode(claro), 'PBKDF2', false, ['deriveBits']);
    var bits = await subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: dec64(entrada.sal), iterations: iteracoes }, base, 256);
    var envoltorio = await subtle.importKey('raw', bits, 'AES-GCM', false, ['decrypt']);
    var k = await subtle.decrypt({ name: 'AES-GCM', iv: dec64(entrada.iv), additionalData: enc.encode(entrada.id) },
      envoltorio, dec64(entrada.chave));
    return new Uint8Array(k);
  }

  /* tenta cada entrada até uma abrir; com a lista vazia ainda gasta uma derivação (tempo parecido) */
  async function abrirUsuario(nome, senha) {
    var lista = usuarios.usuarios.length ? usuarios.usuarios
      : [{ id: 'x', sal: 'AAAAAAAAAAAAAAAAAAAAAA==', iv: 'AAAAAAAAAAAAAAAA', chave: enc64(new Uint8Array(48)) }];
    for (var i = 0; i < lista.length; i++) {
      try {
        return { perfil: lista[i].perfil, chave: await desembrulhar(lista[i], nome, senha, usuarios.iteracoes) };
      } catch (e) { /* próxima */ }
    }
    return null;
  }

  function guardar(perfil, bytesChave, manter) {
    var texto = perfil + ':' + enc64(bytesChave);
    try {
      (manter ? localStorage : sessionStorage).setItem(CHAVE_ACESSO, texto);
      (manter ? sessionStorage : localStorage).removeItem(CHAVE_ACESSO);
    } catch (e) { /* sem armazenamento: o painel abre, mas pedirá a senha na próxima vez */ }
  }
  function esquecer() {
    try { localStorage.removeItem(CHAVE_ACESSO); } catch (e) { /* ignora */ }
    try { sessionStorage.removeItem(CHAVE_ACESSO); } catch (e) { /* ignora */ }
  }

  async function tentarGuardada() {
    var texto = null;
    try { texto = localStorage.getItem(CHAVE_ACESSO) || sessionStorage.getItem(CHAVE_ACESSO); } catch (e) { texto = null; }
    if (!texto) return false;
    try {
      var i = texto.indexOf(':');
      await abrirPainel(texto.slice(0, i), dec64(texto.slice(i + 1)));
      return true;
    } catch (e) { esquecer(); return false; }
  }

  async function entrar(ev) {
    ev.preventDefault();
    mostrarErro('');
    var botao = $('entrar');
    botao.disabled = true;
    botao.textContent = 'Entrando…';
    await new Promise(function (ok) { setTimeout(ok, 40); });
    var senha = $('senha').value;
    try {
      var nome = $('usuario').value.normalize('NFC').trim().toLowerCase();
      var achado = await abrirUsuario(nome, senha);
      if (!achado) { mostrarErro('Usuário ou senha incorretos.'); return; }
      var manter = $('manter').checked;
      await abrirPainel(achado.perfil, achado.chave);
      guardar(achado.perfil, achado.chave, manter);
    } catch (e) {
      mostrarErro('Não foi possível abrir o painel. Tente de novo; se continuar, avise o administrador.');
    } finally {
      var b = document.getElementById('entrar');
      if (b) { b.disabled = false; b.textContent = 'Entrar'; }
    }
  }

  async function iniciar() {
    if (!subtle || !usuarios || !usuarios.usuarios) {
      $('abrindo').hidden = true;
      mostrarErro('Este navegador não consegue abrir o painel protegido. Use o endereço https do painel num navegador atualizado.');
      $('form').hidden = false;
      $('entrar').disabled = true;
      return;
    }
    $('abrindo').hidden = false;
    $('ver-senha').addEventListener('change', function () { $('senha').type = this.checked ? 'text' : 'password'; });
    $('form').addEventListener('submit', entrar);
    if (!(await tentarGuardada())) mostrarForm();
  }
  /* só depois do fim do carregamento: document.open() é ignorado enquanto a página ainda está sendo lida */
  if (document.readyState === 'complete') setTimeout(iniciar, 0);
  else window.addEventListener('load', function () { setTimeout(iniciar, 0); });
})();
