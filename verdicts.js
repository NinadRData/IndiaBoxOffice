(function () {
  'use strict';

  var feed = fetch('data/verdicts.json', {
    cache: 'no-cache'
  })
    .then(function (response) {
      if (!response.ok) {
        throw new Error('Verdict feed unavailable');
      }

      return response.json();
    })
    .then(function (data) {
      return Array.isArray(data.films)
        ? data.films
        : [];
    })
    .catch(function () {
      return null;
    });

  /*
   * Styling for the verdict card and About dialog.
   */
  var style = document.createElement('style');

  style.textContent =
    '.verdict-card{' +
      'margin:1rem auto;' +
      'padding:1rem 1.25rem;' +
      'max-width:1100px;' +
      'background:#1a252b;' +
      'border:1px solid #425760;' +
      'border-radius:8px;' +
      'color:#edf3f5' +
    '}' +

    '.verdict-card strong{' +
      'color:#ffca62' +
    '}' +

    '.verdict-card p{' +
      'margin:.4rem 0;' +
      'color:#d0dce0;' +
      'line-height:1.5' +
    '}' +

    '.verdict-card a,.verdict-dialog a{' +
      'color:#ffca62' +
    '}' +

    '.verdict-dialog{' +
      'width:min(740px,90vw);' +
      'max-height:80vh;' +
      'overflow:auto;' +
      'background:#142027;' +
      'color:#edf3f5;' +
      'border:1px solid #5a747e;' +
      'border-radius:10px;' +
      'padding:1.5rem' +
    '}' +

    '.verdict-dialog::backdrop{' +
      'background:rgba(0,0,0,.7)' +
    '}' +

    '.verdict-dialog p,.verdict-dialog li{' +
      'line-height:1.55' +
    '}' +

    '.verdict-dialog button{' +
      'float:right;' +
      'padding:.45rem .8rem;' +
      'cursor:pointer' +
    '}' +

    'body.light .verdict-card,' +
    'body.light .verdict-dialog{' +
      'background:#f5f8f9;' +
      'color:#1a3038' +
    '}' +

    'body.light .verdict-card p{' +
      'color:#304c56' +
    '}' +

    'body.light .verdict-card strong,' +
    'body.light .verdict-card a,' +
    'body.light .verdict-dialog a{' +
      'color:#8a4b00' +
    '}';

  document.head.appendChild(style);

  /*
   * About section.
   */
  var dialog = document.createElement('dialog');

  dialog.className = 'verdict-dialog';

  dialog.setAttribute(
    'aria-labelledby',
    'verdict-about-title'
  );

  dialog.innerHTML =
    '<button type="button" aria-label="Close About">Close</button>' +

    '<h2 id="verdict-about-title">' +
      'About box-office verdicts' +
    '</h2>' +

    '<p>' +
      'Trade labels such as Hit or Flop assess a film’s commercial ' +
      'outcome. Different sources may use different methods. A ' +
      'distributor’s result can differ from a producer’s result.' +
    '</p>' +

    '<p>' +
      '<strong>Gross</strong> is ticket revenue before applicable ' +
      'taxes; <strong>India net</strong> is revenue after those ' +
      'taxes. The exhibitor keeps a share of net, and the remaining ' +
      'distributor share depends on the deal, territory, cinema ' +
      'and week.' +
    '</p>' +

    '<ul>' +
      '<li><strong>Outright sale:</strong> the distributor buys ' +
        'territorial rights and bears the result of that purchase.</li>' +

      '<li><strong>Minimum guarantee:</strong> the distributor ' +
        'commits a sum and generally recovers it first; surplus ' +
        'is divided according to the agreement.</li>' +

      '<li><strong>Commission:</strong> the distributor receives ' +
        'a fee or share, with more collection risk remaining ' +
        'with the producer.</li>' +

      '<li><strong>Advances and rentals:</strong> risk depends ' +
        'on the specific agreement.</li>' +
    '</ul>' +

    '<p>' +
      'Digital, satellite and music rights may help a producer ' +
      'recover costs, but are not theatrical box office. Costs ' +
      'and deal terms are not always public. The 2× worldwide-' +
      'gross-to-budget rule used on this site is a rough comparison, ' +
      'not proof of breakeven or profit.' +
    '</p>' +

    '<p>' +
      'This site displays a Sacnilk verdict only when explicitly ' +
      'reported; unavailable information is left unavailable. ' +
      '<a href="https://www.sacnilk.com/news/film-distribution-in-india-mg-commission-and-distributor-share-explained" ' +
         'target="_blank" rel="noopener noreferrer">' +
        'Read Sacnilk’s distribution explanation' +
      '</a>.' +
    '</p>';

  document.body.appendChild(dialog);

  dialog.querySelector('button').addEventListener(
    'click',
    function () {
      if (typeof dialog.close === 'function') {
        dialog.close();
      } else {
        dialog.removeAttribute('open');
      }
    }
  );

  function openAbout(event) {
    if (event) event.preventDefault();

    if (dialog.open) return;

    if (typeof dialog.showModal === 'function') {
      dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }

  /*
   * Add About to the existing navigation.
   */
  var lookup = document.getElementById('nav-lookup');
  var item = lookup && lookup.closest('li');

  if (item) {
    var navItem = document.createElement('li');
    var about = document.createElement('a');

    about.href = '#about-verdicts';
    about.textContent = 'About';
    about.addEventListener('click', openAbout);

    navItem.appendChild(about);
    item.after(navItem);
  }

  function urlAllowed(url) {
    return /^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/
      .test(url || '');
  }

  /*
   * Prefer an exact source URL. If the film has no source URL,
   * allow a title-and-year match only when it is unique.
   */
  function selectRecord(rows, page) {
    if (
      !Array.isArray(rows) ||
      !page ||
      !page.title ||
      !Number.isInteger(Number(page.year))
    ) {
      return null;
    }

    var year = Number(page.year);
    var url = page.sourceUrl || page.sacnilkUrl || '';
    var matches;

    if (url) {
      if (!urlAllowed(url)) return null;

      matches = rows.filter(function (row) {
        return (
          row &&
          row.url === url &&
          row.year === year
        );
      });
    } else {
      if (
        typeof FilmCatalog === 'undefined' ||
        typeof FilmCatalog.identity !== 'function'
      ) {
        return null;
      }

      var id = FilmCatalog.identity(
        page.title,
        year
      );

      matches = rows.filter(function (row) {
        return (
          row &&
          row.year === year &&
          urlAllowed(row.url) &&
          FilmCatalog.identity(row.title, row.year) === id
        );
      });
    }

    return matches.length === 1
      ? matches[0]
      : null;
  }

  function makeCard(root, page) {
    if (
      !root ||
      !root.isConnected ||
      root.querySelector('.verdict-card')
    ) {
      return;
    }

    var box = document.createElement('aside');
    box.className = 'verdict-card';

    var title = document.createElement('strong');
    title.textContent = 'Box-office verdict';

    var detail = document.createElement('p');
    detail.textContent = 'Checking reported verdict…';

    var more = document.createElement('a');
    more.href = '#about-verdicts';
    more.textContent = 'How verdicts work';
    more.addEventListener('click', openAbout);

    box.append(title, detail, more);

    root.insertBefore(
      box,
      root.children[1] || null
    );

    feed.then(function (rows) {
      if (!box.isConnected) return;

      if (!rows) {
        detail.textContent = 'Verdict feed unavailable.';
        return;
      }

      var record = selectRecord(rows, page);

      if (!record) {
        detail.textContent =
          'Verdict unavailable: no unambiguous source match.';
        return;
      }

      if (
        typeof record.verdict !== 'string' ||
        !record.verdict.trim()
      ) {
        detail.textContent =
          'Verdict not reported in the latest source check.';
        return;
      }

      detail.textContent =
        'Sacnilk: ' + record.verdict.trim() + ' · ';

      var link = document.createElement('a');

      link.href = record.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'View source';

      detail.appendChild(link);

      if (
        record.checkedAt &&
        Number.isFinite(Date.parse(record.checkedAt))
      ) {
        detail.appendChild(
          document.createTextNode(
            ' · Checked ' +
            new Date(record.checkedAt).toLocaleDateString('en-IN')
          )
        );
      }
    });
  }

  function pageFor(key, supplied) {
    if (supplied && typeof supplied.title === 'string') {
      return supplied;
    }

    if (
      typeof FILM_PAGES !== 'undefined' &&
      FILM_PAGES
    ) {
      var found = Object.values(FILM_PAGES).find(
        function (entry) {
          return entry && entry.key === key;
        }
      );

      if (found) return found;
    }

    if (
      typeof key === 'string' &&
      key.indexOf('catalog:') === 0 &&
      typeof getCatalogFilm === 'function'
    ) {
      var film = getCatalogFilm(
        key.slice('catalog:'.length)
      );

      if (film && film.n && film.y) {
        return {
          title: film.n,
          year: Number(film.y),
          sourceUrl: film.sourceUrl || film.sacnilkUrl || ''
        };
      }
    }

    return null;
  }

  /*
   * Wrap both existing film-page renderers.
   * The original functions continue to render the page.
   */
  [
    'showFilmPage',
    'showFilmPageWithPredictions'
  ].forEach(function (name) {
    var original = window[name];

    if (typeof original !== 'function') return;

    window[name] = function (key, supplied) {
      var page = pageFor(key, supplied);

      var result = original.apply(
        this,
        arguments
      );

      var root = document.getElementById(
        'page-film-' + key
      );

      makeCard(root, page);

      return result;
    };
  });

  /*
   * A direct film URL can already have been opened by an earlier
   * deferred script before this script runs.
   */
  var active = document.querySelector(
    '.page.active[id^="page-film-"]'
  );

  if (active) {
    var key = active.id.slice(
      'page-film-'.length
    );

    makeCard(active, pageFor(key));
  }
})();
