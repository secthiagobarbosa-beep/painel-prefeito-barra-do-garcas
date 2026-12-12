(function () {
  'use strict';
  var P = window.P;
  var h = P.h;

  P.pag = { i: 0, total: 1 };
  P.preenchedores = [];
  var timer = null;

  P.preencher = function () {
    P.preenchedores.forEach(function (f) { f(); });
    if (P.rolagem) P.rolagem.atualizar();
  };

  /* reagenda o preenchimento depois de mudar de tamanho (evita recalcular a cada pixel) */
  P.preencherDepois = function () {
    clearTimeout(timer);
    timer = setTimeout(function () { (P.reajustar || P.preencher)(); }, 150);
  };

  P.irPagina = function (k) {
    var total = Math.max(1, P.pag.total);
    P.pag.i = ((k % total) + total) % total;
    P.preencher();
  };
  P.mudarPagina = function (d) { P.irPagina(P.pag.i + d); };

  function rodape(rotulo) {
    var info = h('span', { class: 'pag-info', 'aria-live': 'polite' });
    var ant = h('button', { type: 'button', class: 'pag-btn', 'data-foco': 'ant', onclick: function () { P.mudarPagina(-1); } }, '◀ Anterior');
    var prox = h('button', { type: 'button', class: 'pag-btn', 'data-foco': 'prox', onclick: function () { P.mudarPagina(1); } }, 'Próxima ▶');
    var nav = h('div', { class: 'pag-nav' }, [ant, info, prox]);
    return { el: h('div', { class: 'pag-rodape' }, [h('span', { class: 'pag-rotulo' }, rotulo || ''), nav]), nav: nav, info: info };
  }

  /* itens em grade; quantas colunas/linhas cabem é calculado pelo tamanho real da área */
  function preencher(cfg, area, rod) {
    if (P.mobile()) {
      /* celular: lista única com rolagem natural, sem páginas */
      P.pag.total = 1; P.pag.i = 0;
      var lista = h(cfg.tag || 'div', { class: 'pag-grade movel ' + (cfg.classe || '') }, cfg.itens.map(cfg.item));
      if (cfg.aria) lista.setAttribute('aria-live', cfg.aria);
      area.textContent = '';
      area.appendChild(lista);
      rod.info.textContent = '';
      rod.nav.style.visibility = 'hidden';
      return;
    }
    var rem = P.rem(), gap = cfg.gap * rem;
    var W = area.clientWidth, H = area.clientHeight - 4;
    var cols = Math.max(1, Math.floor((W + gap) / (cfg.minW * rem + gap)));
    var linhas = Math.max(1, Math.floor((H + gap) / (cfg.altura * rem + gap)));
    var porPagina = cols * linhas;
    var total = Math.max(1, Math.ceil(cfg.itens.length / porPagina));
    P.pag.total = total;
    if (P.pag.i >= total) P.pag.i = total - 1;
    var fatia = cfg.itens.slice(P.pag.i * porPagina, (P.pag.i + 1) * porPagina);
    var alt = cfg.altura * rem;
    var real = (H - (linhas - 1) * gap) / linhas;
    alt = Math.min(Math.max(alt, real), alt * 1.35);
    var grade = h(cfg.tag || 'div', {
      class: 'pag-grade ' + (cfg.classe || ''),
      style: 'grid-template-columns:repeat(' + cols + ',minmax(0,1fr));grid-auto-rows:' + Math.floor(alt) + 'px;gap:' + cfg.gap + 'rem'
    }, fatia.map(cfg.item));
    if (cfg.aria) grade.setAttribute('aria-live', cfg.aria);
    area.textContent = '';
    area.appendChild(grade);
    rod.info.textContent = 'Página ' + (P.pag.i + 1) + ' de ' + total;
    rod.nav.style.visibility = total > 1 ? 'visible' : 'hidden';
  }

  /* cfg: { itens, item(fn), minW (rem), altura (rem), gap (rem), classe, tag, rotulo } */
  P.paginado = function (cfg) {
    var area = h('div', { class: 'pag-area' });
    var rod = rodape(cfg.rotulo);
    P.preenchedores.push(function () { preencher(cfg, area, rod); });
    return h('div', { class: 'pag-bloco' }, [area, rod.el]);
  };

  /* lista simples que mostra só as linhas que cabem, com "+ N outros" */
  P.listaAjustada = function (area, itens, alturaRem, fazer, vertical) {
    var rem = P.rem(), H = area.clientHeight, n = itens.length;
    var cabem = vertical ? n : Math.max(1, Math.floor(H / (alturaRem * rem)));
    if (cabem < n) cabem = Math.max(1, Math.floor((H - 1.8 * rem) / (alturaRem * rem)));
    var ul = h('ol', { class: 'rol' }, itens.slice(0, cabem).map(fazer));
    area.textContent = '';
    area.appendChild(ul);
    if (cabem < n) area.appendChild(h('p', { class: 'mais' }, '+ ' + (n - cabem) + ' outros'));
  };
})();
