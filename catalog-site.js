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
    var target = document.getElementById(
      'catalog-health'
    );

    if (!target) return;

    var feeds =
      health && Array.isArray(health.feeds)
        ? health.feeds
        : null;

    var reports =
      catalog && Array.isArray(catalog.reports)
        ? catalog.reports
        : [];

    var intro = document.createElement('p');

    if (!feeds) {
      intro.textContent =
        'Feed health report unavailable.';
    } else if (reports.length) {
      intro.textContent =
        reports.length +
        ' film identity or collection checks need attention.';
    } else {
      intro.textContent =
        'No film identity or collection conflicts ' +
        'detected in this load.';
    }

    target.replaceChildren(intro);

    if (feeds) {
      var list = document.createElement('ul');

      feeds.forEach(function (feed) {
        if (!feed || typeof feed !== 'object') {
          return;
        }

        var item = document.createElement('li');
        var checked = Date.parse(feed.updatedAt);

        var time = Number.isFinite(checked)
          ? new Date(checked).toLocaleString(
              'en-IN',
              {
                timeZone: 'Asia/Kolkata',
                dateStyle: 'medium',
                timeStyle: 'short'
              }
            ) + ' IST'
          : 'No successful update recorded';

        var maxAge = Number(feed.maxAgeHours);

        var stale =
          Number.isFinite(checked) &&
          Number.isFinite(maxAge) &&
          Date.now() - checked > maxAge * 3600000;

        var warnings = Array.isArray(feed.warnings)
          ? feed.warnings
          : [];

        item.textContent =
          (feed.label || feed.file || 'Feed') +
          ' · ' +
          time +
          (
            Number.isInteger(feed.rows)
              ? ' · ' + feed.rows + ' records'
              : ''
          ) +
          (stale ? ' · Stale' : '') +
          (
            warnings.length
              ? ' · ' + warnings.join('; ')
              : ''
          );

        list.appendChild(item);
      });

      target.appendChild(list);
    }

    if (reports.length) {
      var detail = document.createElement('details');
      var summary = document.createElement('summary');
      var issues = document.createElement('ul');

      summary.textContent = 'Films to review';

      reports.forEach(function (message) {
        var item = document.createElement('li');
        item.textContent = message;
        issues.appendChild(item);
      });

      detail.append(summary, issues);
      target.appendChild(detail);
    }

    /*
     * Keep credit review inside the status renderer,
     * so it remains present when this area refreshes.
     */
    var review = document.createElement('details');
    var heading = document.createElement('summary');

    heading.textContent =
      'Credit identity review · loading';

    review.appendChild(heading);
    target.appendChild(review);

    fetch('data/reception.json', {
      cache: 'no-cache'
    })
      .then(function (response) {
        if (!response.ok) {
          throw new Error(
            'HTTP ' + response.status
          );
        }

        return response.json();
      })
      .then(function (data) {
        if (!data || data.source !== 'TMDB') {
          throw new Error(
            'Unexpected credit feed'
          );
        }

        var people = new Map();

        function addPerson(role, name, id) {
          if (
            !name ||
            !Number.isInteger(id) ||
            id <= 0
          ) {
            return;
          }

          var normalized = String(name)
            .normalize('NFKD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .replace(/[^a-z0-9]/g, '');

          if (!normalized) return;

          var key = role + ':' + normalized;

          if (!people.has(key)) {
            people.set(key, {
              name: name,
              role: role,
              ids: new Set()
            });
          }

          people.get(key).ids.add(id);
        }

        var profiles = Array.isArray(
          data.filmographies
        )
          ? data.filmographies
          : [];

        var films = Array.isArray(data.films)
          ? data.films
          : [];

        profiles.forEach(function (profile) {
          if (
            profile &&
            (
              profile.role === 'actor' ||
              profile.role === 'director'
            )
          ) {
            addPerson(
              profile.role,
              profile.name,
              profile.id
            );
          }
        });

        films.forEach(function (film) {
          if (
            !film ||
            !Array.isArray(film.actors)
          ) {
            return;
          }

          film.actors.forEach(function (person) {
            if (!person) return;

            addPerson(
              'actor',
              person.name,
              person.id
            );
          });
        });

        var conflicts = Array.from(
          people.values()
        )
          .filter(function (person) {
            return person.ids.size > 1;
          })
          .sort(function (a, b) {
            return a.name.localeCompare(b.name);
          });

        heading.textContent =
          'Credit identity review · ' +
          conflicts.length +
          ' ambiguous names';

        var info = document.createElement('p');

        info.textContent =
          profiles.length +
          ' saved profiles · ' +
          films.length +
          ' film credit records. Matching names with ' +
          'multiple IDs need review; a missing role ' +
          'label is not proof of a lead or cameo.';

        review.appendChild(info);

        if (conflicts.length) {
          var conflictList =
            document.createElement('ul');

          conflicts.forEach(function (person) {
            var item =
              document.createElement('li');

            var ids = Array.from(person.ids)
              .sort(function (a, b) {
                return a - b;
              });

            item.textContent =
              person.name +
              ' (' +
              person.role +
              ') · TMDB IDs: ' +
              ids.join(', ');

            conflictList.appendChild(item);
          });

          review.appendChild(conflictList);
        }
      })
      .catch(function () {
        heading.textContent =
          'Credit identity review · feed unavailable';
      });
  }

   function applyLegacyViews(catalog) {
    function apply(row, year, includeIndia) {
      if (!row || !row.n || !year) return;

      var film = catalog.find(row.n, year);

      /*
       * Leave manual data alone when the catalog
       * has no unambiguous match.
       */
      if (!film) return;

      if (
        Number.isFinite(film.worldwideGross) &&
        Object.prototype.hasOwnProperty.call(row, 'bo')
      ) {
        row.bo = film.worldwideGross;
      }

      if (
        Number.isFinite(film.indiaNet) &&
        (
          includeIndia ||
          Object.prototype.hasOwnProperty.call(
            row,
            'india'
          )
        )
      ) {
        row.india = film.indiaNet;
      }

      if (
        Number.isFinite(film.worldwideGross) &&
        Object.prototype.hasOwnProperty.call(row, 'ww')
      ) {
        row.ww = film.worldwideGross;
      }

      if (
        Number.isFinite(film.openingWeekend) &&
        Object.prototype.hasOwnProperty.call(row, 'ow')
      ) {
        row.ow = film.openingWeekend;
      }

      if (
        Number.isFinite(film.footfalls) &&
        Object.prototype.hasOwnProperty.call(row, 'ff')
      ) {
        row.ff = film.footfalls;
      }
    }

    /*
     * Yearly box-office rows.
     */
    Object.keys(YR_DATA).forEach(function (year) {
      (YR_DATA[year] || []).forEach(function (row) {
        apply(row, year, false);
      });
    });

    /*
     * Existing supplementary actor filmographies.
     */
    Object.values(ACTOR_SUPP).forEach(function (rows) {
      if (!Array.isArray(rows)) return;

      rows.forEach(function (row) {
        apply(
          row,
          row && row.y,
          false
        );
      });
    });

    /*
     * Director filmographies. Add India net when the
     * shared catalog has a matched value, even if the
     * older director entry did not have that field.
     */
    if (
      typeof DIRECTOR_DATA !== 'undefined' &&
      DIRECTOR_DATA
    ) {
      Object.values(DIRECTOR_DATA).forEach(
        function (rows) {
          if (!Array.isArray(rows)) return;

          rows.forEach(function (row) {
            apply(
              row,
              row && row.y,
              true
            );
          });
        }
      );
    }

    /*
     * Actress filmographies.
     */
    if (
      typeof ACTRESS_DATA !== 'undefined' &&
      ACTRESS_DATA
    ) {
      Object.values(ACTRESS_DATA).forEach(
        function (rows) {
          if (!Array.isArray(rows)) return;

          rows.forEach(function (row) {
            apply(
              row,
              row && row.y,
              true
            );
          });
        }
      );
    }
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
        /*
     * If a people profile is already open when the
     * catalog finishes loading, redraw it with the
     * reconciled figures.
     */
    try {
      if (
        document.getElementById('page-actors')
          ?.classList.contains('active') &&
        currentActor
      ) {
        renderActor();
      }

      if (
        document.getElementById('page-actresses')
          ?.classList.contains('active')
      ) {
        if (curCelebTab === 'director') {
          renderDirector();
        } else {
          renderActress();
        }
      }
    } catch (error) {
      console.warn(
        'Could not refresh people profile:',
        error
      );
    }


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

    /*
     * Build the film and page indexes once. Keep all matches so
     * ambiguous identities are still rejected by the checks below.
     */
    var mastersByIdentity = new Map();
    var pagesByIdentity = new Map();

    FILMS.forEach(function (film) {
      if (!film) return;

      var key = FilmCatalog.identity(film.n, film.y);

      if (!mastersByIdentity.has(key)) {
        mastersByIdentity.set(key, []);
      }

      mastersByIdentity.get(key).push(film);
    });

    pages.forEach(function (page) {
      if (!page) return;

      var key = FilmCatalog.identity(page.title, page.year);

      if (!pagesByIdentity.has(key)) {
        pagesByIdentity.set(key, new Set());
      }

      pagesByIdentity.get(key).add(page);
    });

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

         var matched = mastersByIdentity.get(key) || [];
      var age = Date.now() - release;
      var linked = matched.length === 1 &&
        (matched[0].sacnilkUrl || matched[0].sourceUrl) === film.url;
      if (age < 0 || (age < 60 * 86400000 && !linked)) return;
           var pageMatches = Array.from(
        pagesByIdentity.get(key) || []
      );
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
        master = {
          n: film.title,
          y: film.year,
          l: film.language || checked?.industry || '—',
          actors: []
        };

        FILMS.push(master);

        // Keep the index current when an archive film is added.
        if (!mastersByIdentity.has(key)) {
          mastersByIdentity.set(key, []);
        }

        mastersByIdentity.get(key).push(master);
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
