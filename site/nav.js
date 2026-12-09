// Collapsible mobile menu: the header hamburger toggles the nav dropdown.
// Shared by every page; a no-op on desktop where the nav is always visible.
(function () {
  var btn = document.querySelector('.nav-toggle');
  var nav = document.getElementById('site-nav');
  if (!btn || !nav) return;

  function setOpen(open) {
    nav.classList.toggle('open', open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  btn.addEventListener('click', function (e) {
    e.stopPropagation();
    setOpen(!nav.classList.contains('open'));
  });

  // Close after a destination is chosen.
  nav.addEventListener('click', function (e) {
    if (e.target.closest('a')) setOpen(false);
  });

  // Close on Escape, on tap outside the header, and when the viewport grows to desktop.
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setOpen(false); });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.site-header')) setOpen(false);
  });
  window.addEventListener('resize', function () { if (window.innerWidth > 760) setOpen(false); });
})();

// Section menu for three-column pages: uses the links already in .page-nav, or builds
// them from the content's H2s that carry an id, and marks the section in view. A no-op on pages without .page-nav.
(function () {
  var menu = document.querySelector('.page-nav ul');
  var main = document.querySelector('.page-main');
  if (!menu || !main) return;
  var heads = Array.prototype.slice.call(main.querySelectorAll('h2[id]'));
  if (!heads.length) return;
  var given = menu.querySelectorAll('a');
  var links = given.length ? Array.prototype.slice.call(given).map(function (a) {
    var h = document.getElementById(a.getAttribute('href').slice(1));
    return { a: a, h: h };
  }).filter(function (x) { return x.h; }) : null;
  if (links) {
    heads = links.map(function (x) { return x.h; });
    links = links.map(function (x) { return x.a; });
  } else links = heads.map(function (h) {
    var li = document.createElement('li');
    var a = document.createElement('a');
    a.href = '#' + h.id;
    a.textContent = h.textContent;
    li.appendChild(a);
    menu.appendChild(li);
    return a;
  });
  function mark() {
    var current = 0;
    heads.forEach(function (h, i) { if (h.getBoundingClientRect().top < 120) current = i; });
    links.forEach(function (a, i) { a.classList.toggle('on', i === current); });
  }
  window.addEventListener('scroll', mark, { passive: true });
  mark();

  // The menu is a disclosure: always open beside the content on desktop, closed
  // above the content on smaller screens until the reader opens it.
  var box = menu.closest('details');
  var wide = window.matchMedia('(min-width: 1024px)');
  function fit() { if (box) box.open = wide.matches; }
  if (wide.addEventListener) wide.addEventListener('change', fit);
  fit();
})();
