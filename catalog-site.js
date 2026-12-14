(function () {
  'use strict';

  var urls = {
    snapshot: 'data/sacnilk.json',
    history: 'data/historical.json',
    overrides: 'data/film-overrides.json',
    health: 'data/feed-health.json'
  };

  function read(path) {
    return fetch(path, { cache: 'no-cache' }).then(function (response) {
      if (!response.ok) throw new Error(path);
      return response.json();
    }).catch(function () { return null; });
  }

  function drawHealth(health, catalog) {
    var target = document.getElementById('catalog-health');
    if (!target) return;
    var list = document.createElement('ul');
    (health?.feeds || []).forEach(function (feed) {
      var item = document.createElement('li');
      var checked = Date.parse(feed.updatedAt);
      var time = Number.isFinite(checked) ? new Date(checked).toLocaleString('en-IN', {
        timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'
      }) + ' IST' : 'No successful update recorded';
      var stale = Number.isFinite(checked) && Date.now() - checked > feed.maxAgeHours * 3600000;
      item.textContent = feed.label + ' · ' + time +
        (Number.isInteger(feed.rows) ? ' · ' + feed.rows + ' records' : '') +
        (stale ? ' · Stale' : '') + (feed.warnings.length ? ' · ' + feed.warnings.join('; ') : '');
      list.append(item);
    });
    var description = document.createElement('p');
    description.textContent = catalog.reports.length
      ? catalog.reports.length + ' film identity or collection checks need attention.'
      : 'No film identity or collection conflicts detected in this load.';
    target.replaceChildren(description);
    if (list.children.length) target.append(list);
    if (catalog.reports.length) {
      var details = document.createElement('details');
      var heading = document.createElement('summary');
      heading.textContent = 'Films to review';
      var issues = document.createElement('ul');
      catalog.reports.forEach(function (warning) {
        var issue = document.createElement('li');
        issue.textContent = warning;
        issues.append(issue);
      });
      details.append(heading, issues);
      target.append(details);
    }
  }

  function applyLegacyViews(catalog) {
    function apply(row, year) {
      var film = catalog.find(row.n, year);
      if (!film) return;
      if (film.worldwideGross !== null && Object.prototype.hasOwnProperty.call(row, 'bo')) row.bo = film.worldwideGross;
      if (film.indiaNet !== null && Object.prototype.hasOwnProperty.call(row, 'india')) row.india = film.indiaNet;
      if (film.worldwideGross !== null && Object.prototype.hasOwnProperty.call(row, 'ww')) row.ww = film.worldwideGross;
      if (film.openingWeekend !== null && Object.prototype.hasOwnProperty.call(row, 'ow')) row.ow = film.openingWeekend;
      if (film.footfalls !== null && Object.prototype.hasOwnProperty.call(row, 'ff')) row.ff = film.footfalls;
    }

    Object.keys(YR_DATA).forEach(function (year) {
      YR_DATA[year].forEach(function (row) { apply(row, year); });
    });
    Object.values(ACTOR_SUPP).forEach(function (rows) {
      rows.forEach(function (row) { apply(row, row.y); });
    });
  }

  function refresh() {
    _lookupPool = null;
    [
      renderYrTable, renderTG, renderTraj, renderFF, renderFFRecords, renderBORecords,
      renderFranchiseRecords, renderPeopleGrossRecords, renderOWRecords, renderDailyRecords
    ].forEach(function (render) {
      try { render(); }
      catch (error) { console.warn('Could not refresh ' + render.name + ':', error); }
    });

    if (document.getElementById('page-action')?.classList.contains('active')) {
      renderAction();
    }

       var active = document.querySelector('.page.active[id^="page-film-"]');
    var catalogPrefix = 'page-film-catalog:';

    if (active?.id.startsWith(catalogPrefix)) {
      var scroll = window.scrollY;
      showCatalogFilmPage(active.id.slice(catalogPrefix.length));
      window.scrollTo(0, scroll);
      return;
    }

    if (active) {
      var page = Object.values(FILM_PAGES).find(function (item) {
        return item && active.id === 'page-film-' + item.key;
      });
      if (page) {
        var scroll = window.scrollY;
        if (page.prediction) showFilmPageWithPredictions(page.key);
        else showFilmPage(page.key);
        window.scrollTo(0, scroll);
      }
    }
  }

  function registerHistory(archive, reference) {
    var documents = reference?.films || [];
    var totals = new Map();
    documents.forEach(function (film) {
      if (film && film.url) totals.set(film.url, totals.has(film.url) ? null : film);
    });

       var pages = Object.values(FILM_PAGES);
    var sources = archive?.films || [];
    var dateFormat = new Intl.DateTimeFormat('en-GB', {
      day: 'numeric', month: 'short', timeZone: 'UTC'
    });
    var weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    var keyCounts = new Map();
    sources.forEach(function (film) {
      if (!film || !film.title) return;
      var key = FilmCatalog.identity(film.title, film.year);
      keyCounts.set(key, (keyCounts.get(key) || 0) + 1);
    });

    sources.forEach(function (film) {
      if (!film || !film.title || !Number.isInteger(film.year) ||
          !/^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/.test(film.url || '') ||
          !/^\d{4}-\d{2}-\d{2}$/.test(film.release || '') || !Array.isArray(film.days)) return;
      var key = FilmCatalog.identity(film.title, film.year);
      var release = Date.parse(film.release + 'T00:00:00Z');
           if (keyCounts.get(key) !== 1 || !Number.isFinite(release)) return;

      var matched = FILMS.filter(function (old) {
        return old && FilmCatalog.identity(old.n, old.y) === key;
      });

      var age = Date.now() - release;
      var linked = matched.length === 1 &&
        (matched[0].sacnilkUrl || matched[0].sourceUrl) === film.url;
      if (age < 0 || (age < 60 * 86400000 && !linked)) return;
      var pageMatches = Array.from(new Set(pages.filter(function (page) {
        return page && FilmCatalog.identity(page.title, page.year) === key;
      })));
      if (matched.length > 1 || pageMatches.length > 1 ||
          matched.concat(pageMatches).some(function (item) {
            var url = item.sacnilkUrl || item.sourceUrl;
            return url && url !== film.url;
          })) return;

      var daily = [];
      var total = 0;
      var money = function (current, previous) {
        return previous > 0 ? Math.round((current / previous - 1) * 1000) / 10 : null;
      };
      for (var i = 0; i < film.days.length; i++) {
        var row = film.days[i];
        var date = new Date(release + 86400000 * i);
        if (!row || row.day !== i + 1 || row.date !== date.toISOString().slice(0, 10) ||
            !Number.isFinite(row.indiaNet) || row.indiaNet < 0) break;
        total += row.indiaNet;
        daily.push({
                    date: dateFormat.format(date),
          day: weekdays[date.getUTCDay()],
          gross: row.indiaNet, total: Math.round(total * 100) / 100,
          chgDay: money(row.indiaNet, daily[i - 1]?.gross),
          chgWeek: money(row.indiaNet, daily[i - 7]?.gross)
        });
      }
      if (!daily.length) return;

      var checked = totals.get(film.url);
      var verifiedTotal = checked && checked.year === film.year &&
        FilmCatalog.identity(checked.title, checked.year) === key &&
        Number.isFinite(checked.indiaNet) && checked.indiaNet + .01 >= total ? checked.indiaNet : null;
      var master = matched[0];
      if (!master) {
        master = { n: film.title, y: film.year, l: film.language || checked?.industry || '—', actors: [] };
        FILMS.push(master);
      }
      if (!master.sourceUrl) master.sourceUrl = film.url;
      if (master.india == null && verifiedTotal !== null) master.india = verifiedTotal;

      if (!pageMatches.length) {
        var pageKey = 'archive-' + film.url.split('/').pop().toLowerCase().replace(/[^a-z0-9_-]/g, '-');
        if (!FILM_PAGES[pageKey]) {
          FILM_PAGES[pageKey] = {
            key: pageKey, title: master.n, year: film.year, release: film.release,
            lang: master.l, india: master.india ?? null, ww: master.ww ?? null,
            daily: daily, sourceUrl: film.url, fetchedAt: film.fetchedAt,
            wwCum: film.worldwideGrossSource === film.url &&
                Number.isFinite(film.worldwideGross) &&
                Number.isInteger(film.worldwideGrossDay)
              ? [{
                  d: film.worldwideGrossDay,
                  v: film.worldwideGross,
                  source: 'sacnilk-report',
                  reportUrl: film.url
                }]
              : [],
            budget: master.budget ?? null, director: master.director,
            autoGenerated: true
          };
        }
      }
    });
  }

  window.filmCatalogReady = Promise.all([
    window.loadDailyFeeds(), read(urls.snapshot), read(urls.history), read(urls.overrides),
    read(urls.health), window.autoFilmPagesReady, window.filmDailySyncReady, window.worldwideFilmSyncReady,
    read('data/historical_totals.json')
  ]).then(function (results) {
    var live = results[0] || [];
    var snapshot = results[1];
        var archive = results[2];
    window.dailyRecordsArchive = archive?.films || [];
    var overrides = results[3];
    var health = results[4];
    var addedKeys = new Set(FILMS.filter(function (film) { return film && film.n; })
      .map(function (film) { return FilmCatalog.identity(film.n, film.y); }));

    // Restore the snapshot-only catalog entries without creating a second title when
    // a similar manual record already exists in the same year.
    var snapshotRows = snapshot && snapshot.films || [];
    var snapshotIds = new Map();
    snapshotRows.forEach(function (film) {
      if (!film || !film.title) return;
      var key = FilmCatalog.identity(film.title, film.year);
      snapshotIds.set(key, (snapshotIds.get(key) || 0) + 1);
    });
    snapshotRows.forEach(function (film) {
      if (!film || !film.title || !Number.isInteger(film.year) || film.year < 2025 ||
          !Number.isFinite(film.indiaNet) ||
          !/^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/.test(film.url || '')) return;
      var key = FilmCatalog.identity(film.title, film.year);
      if (snapshotIds.get(key) !== 1 || addedKeys.has(key)) return;
      var name = key.split(':')[1];
      if (name.length >= 5 && FILMS.some(function (old) {
        if (!old || old.y !== film.year || !old.n) return false;
        var prefix = FilmCatalog.identity(old.n, old.y).split(':')[1];
        return prefix.length >= 5 && (name.startsWith(prefix) || prefix.startsWith(name));
      })) return;
      FILMS.push({ n: film.title, y: film.year, sourceUrl: film.url, l: film.language || '—' });
      addedKeys.add(key);
    });

    FilmCatalog.reconcilePartOne(
         FILMS, Object.values(FILM_PAGES), [live[1], snapshot, live[0], archive]
    );
    FILMS = FilmCatalog.mergeMasterDuplicates(FILMS);
    registerHistory(archive, results[8]);

    if (typeof window.applyFilmSourceCredits === 'function') {
      new Set(Object.values(FILM_PAGES)).forEach(function (page) {
        if (page?.sourceUrl) window.applyFilmSourceCredits(page);
      });
    }

    if (typeof window.syncFilmWorldwide === 'function') window.syncFilmWorldwide();

    var catalog = FilmCatalog.build(FILMS, Object.values(FILM_PAGES), {
      snapshot: snapshot, tracker: live[0], discovery: live[1], history: archive,
      daily: window.resolveDailyFeeds(live[0], live[1])
    }, overrides);
    FilmCatalog.current = catalog;
    FilmCatalog.apply(catalog);
    applyLegacyViews(catalog);
    drawHealth(health, catalog);
    document.dispatchEvent(new Event('film-catalog-ready'));
    refresh();
    document.dispatchEvent(new Event('opening-weekend-data-ready'));
    return catalog;
  }).catch(function (error) {
    console.warn('Film catalog unavailable:', error);
    var target = document.getElementById('catalog-health');
    if (target) target.textContent = 'Film data could not be reconciled. Showing available saved figures.';
  });
})();
