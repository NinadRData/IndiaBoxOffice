/* TMDB upcoming Indian theatrical releases; keeps manual UPCOMING entries. */
(function () {
  if (!Array.isArray(window.UPCOMING) || typeof TMDB_KEY === 'undefined') return;
  var names = {hi:'Hindi', ta:'Tamil', te:'Telugu', ml:'Malayalam', kn:'Kannada'};
  var base = 'https://api.themoviedb.org/3/';
  var norm = function (s) { return String(s || '').toLowerCase().replace(/&/g,'and').replace(/[^a-z0-9]/g,''); };
  var today = new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Kolkata', year:'numeric', month:'2-digit', day:'2-digit'}).format(new Date());
  var end = new Date(today + 'T00:00:00Z');
  end.setUTCFullYear(end.getUTCFullYear() + 1);
  var endDate = end.toISOString().slice(0,10);
  function get(path, params) {
    params.api_key = TMDB_KEY;
    return fetch(base + path + '?' + new URLSearchParams(params)).then(function (r) {
      if (!r.ok) throw new Error('TMDB HTTP ' + r.status);
      return r.json();
    });
  }
   var receptionFilms = [];

  function findKnownFilm(record) {
    var matches = FILMS.filter(function (film) {
      return film &&
        Number(film.y) === Number(record.year) &&
        norm(film.n) === norm(record.title);
    });

    return matches.length === 1 ? matches[0] : null;
  }

  function findCollectionPredecessor(film) {
    if (!film.collectionId || !film.date) return null;

    var cutoff = film.date < today ? film.date : today;
    var candidates = receptionFilms.filter(function (record) {
      return record &&
        record.collectionId === film.collectionId &&
        record.tmdbId !== film.tmdbId &&
        /^\d{4}-\d{2}-\d{2}$/.test(record.release || '') &&
        record.release < cutoff;
    }).sort(function (a, b) {
      return b.release.localeCompare(a.release);
    });

    if (!candidates.length ||
        (candidates[1] && candidates[1].release === candidates[0].release)) {
      return null;
    }

    var prior = findKnownFilm(candidates[0]);
    return prior &&
      norm(prior.l) === norm(film.l) &&
      Number.isFinite(Number(prior.ow)) &&
      Number(prior.ow) > 0
      ? prior
      : null;
  }

  var originalPrediction = window.getUpcomingAutoPrediction;
  if (typeof originalPrediction === 'function') {
    window.getUpcomingAutoPrediction = function (film) {
      var predecessor = findCollectionPredecessor(film);

      if (film.tmdbAuto && !predecessor) {
        var actors = [film.actor]
          .concat(Array.isArray(film.actors) ? film.actors : [])
          .map(norm)
          .filter(Boolean);
        var director = norm(film.director);
                var peers = FILMS.filter(function (known) {
          return known &&
            Number(known.y) >= 2021 &&
            Number.isFinite(Number(known.ow)) &&
            Number(known.ow) > 0 &&
            (
              (
                Array.isArray(known.actors) &&
                known.actors.some(function (name) {
                  return actors.indexOf(norm(name)) !== -1;
                })
              ) ||
              (
                director &&
                norm(known.director) === director
              )
            ) &&
            predictorEligibleFilm(known, film.date);
        });

        if (peers.length < 3) return null;
      }

      return originalPrediction(predecessor
        ? Object.assign({}, film, { collectionPredecessor: predecessor })
        : film);
    };
  }

    window.upcomingReceptionReady = window.iboReadSharedJSON('data/reception.json')
    .then(function (data) {
      if (!data || data.source !== 'TMDB' || !Array.isArray(data.films)) return;

      receptionFilms = data.films;
      receptionFilms.forEach(function (record) {
        if (!record) return;
        var film = findKnownFilm(record);
        if (!film) return;

        var cast = Array.isArray(record.actors) ? record.actors : [];
        film.actors = Array.isArray(film.actors) ? film.actors : [];

        cast.forEach(function (person) {
          var name = person && person.name;
          if (name && !film.actors.some(function (existing) {
            return norm(existing) === norm(name);
          })) {
            film.actors.push(name);
          }
        });

        if (!film.director && record.director) {
          film.director = record.director;
        }
      });

      if (typeof renderPreds === 'function') renderPreds();
    })
    .catch(function (error) {
      console.warn('[upcoming] TMDB reception metadata unavailable:', error);
    });
    // Cache only a completely successful discovery for up to six hours.
  // The saved India date must also match the current India date.
  var cacheKey = 'ibo-upcoming-tmdb-v1';

  function cachedFilms() {
    try {
      var stored = JSON.parse(
        localStorage.getItem(cacheKey) || 'null'
      );

      if (
        !stored ||
        stored.day !== today ||
        !Number.isFinite(stored.savedAt) ||
        stored.savedAt > Date.now() ||
        Date.now() - stored.savedAt >= 6 * 3600000 ||
        !Array.isArray(stored.films)
      ) {
        return null;
      }

      var valid = stored.films.every(function (film) {
        return (
          film &&
          typeof film.n === 'string' &&
          film.n.trim() &&
          Number.isInteger(film.y) &&
          Number.isInteger(film.tmdbId) &&
          film.tmdbId > 0 &&
          Object.values(names).includes(film.l) &&
          /^\d{4}-\d{2}-\d{2}$/.test(film.date || '') &&
          Number(film.date.slice(0, 4)) === film.y &&
          film.date >= today &&
          film.date <= endDate &&
          film.tmdbAuto === true &&
          Array.isArray(film.actors) &&
          film.actors.every(function (actor) {
            return typeof actor === 'string';
          })
        );
      });

      return valid ? stored.films : null;
    } catch (error) {
      // If browser storage is unavailable, perform a fresh discovery.
      return null;
    }
  }

  function discoverFilms() {
    var cached = cachedFilms();

    if (cached !== null) {
      return Promise.resolve(cached);
    }

    var requests = Object.keys(names).map(function (lang) {
      return get('discover/movie', {
        region: 'IN',
        with_release_type: '2|3',
        'release_date.gte': today,
        'release_date.lte': endDate,
        with_original_language: lang,
        sort_by: 'popularity.desc',
        page: 1
      });
    });

    return Promise.all(requests).then(function (lists) {
      var seenIds = {};
      var candidates = [];
      var hadDetailError = false;

      lists.forEach(function (list) {
        (list.results || []).forEach(function (movie) {
          if (
            movie &&
            movie.id &&
            names[movie.original_language] &&
            !seenIds[movie.id]
          ) {
            seenIds[movie.id] = true;
            candidates.push(movie);
          }
        });
      });

      var results = [];
      var index = 0;

      function worker() {
        if (index >= candidates.length) {
          return Promise.resolve();
        }

        var item = candidates[index++];

        return get('movie/' + item.id, {
          append_to_response: 'release_dates,credits'
        })
          .then(function (details) {
            var india = (
              (details.release_dates || {}).results || []
            ).find(function (entry) {
              return entry.iso_3166_1 === 'IN';
            });

            var dates = india
              ? india.release_dates
                  .filter(function (entry) {
                    return (
                      (entry.type === 2 || entry.type === 3) &&
                      entry.release_date
                    );
                  })
                  .map(function (entry) {
                    return entry.release_date.slice(0, 10);
                  })
                  .filter(function (date) {
                    return /^\d{4}-\d{2}-\d{2}$/.test(date);
                  })
                  .sort()
              : [];

            // Use the earliest Indian theatrical release.
            var date = dates[0];

            if (!date || date < today || date > endDate) {
              return;
            }

            var credits = details.credits || {};
            var cast = credits.cast || [];
            var crew = credits.crew || [];

            var director = crew.find(function (person) {
              return person.job === 'Director';
            });

            results.push({
              n: details.title || item.title,
              y: Number(date.slice(0, 4)),
              l: names[item.original_language],
              date: date,

              actor: cast.length ? cast[0].name : '',
              director: director ? director.name : '',

              collectionName:
                details.belongs_to_collection &&
                typeof details.belongs_to_collection.name === 'string'
                  ? details.belongs_to_collection.name
                  : '',

              collectionId:
                details.belongs_to_collection &&
                Number.isInteger(details.belongs_to_collection.id)
                  ? details.belongs_to_collection.id
                  : null,

              actors: cast.slice(0, 10).map(function (person) {
                return person && person.name ? person.name : '';
              }).filter(Boolean),

              note: 'TMDB · Indian theatrical release · date subject to change',
              tmdbAuto: true,
              tmdbId: item.id
            });
          })
          .catch(function () {
            /*
             * Keep any successful films for this visit, but don't
             * cache an incomplete discovery as a complete one.
             */
            hadDetailError = true;
          })
          .then(worker);
      }

      /*
       * Three concurrent detail requests leave more capacity for
       * poster lookups. All candidates are still processed.
       */
      return Promise.all(
        Array.from({ length: 3 }, worker)
      ).then(function () {
        if (!hadDetailError) {
          try {
            localStorage.setItem(
              cacheKey,
              JSON.stringify({
                day: today,
                savedAt: Date.now(),
                films: results
              })
            );
          } catch (error) {
            // Discovery still works if storage is unavailable.
          }
        }

        return results;
      });
    });
  }

  window.upcomingDiscoveryReady = discoverFilms().then(function (films) {
        var existing = {};

    UPCOMING.forEach(function (f) {
      var key = norm(f.n);

      if (!existing[key]) existing[key] = [];
      existing[key].push(f);
    });

    var incomingCounts = {};

    films.forEach(function (film) {
      var id = norm(film.n) + '|' + film.y + '|' + norm(film.l);
      incomingCounts[id] = (incomingCounts[id] || 0) + 1;
    });

    films.sort(function (a, b) {
      return a.date.localeCompare(b.date);
    }).forEach(function (film) {
      var key = norm(film.n);

      if (!key) return;

      var matches = existing[key] || [];

      if (matches.length) {
        // Skip ambiguous existing titles.
        if (matches.length !== 1) return;

        var manual = matches[0];
        var manualYear = Number(
          manual.y || String(manual.date || '').slice(0, 4)
        );

        var incomingId =
          key + '|' + film.y + '|' + norm(film.l);

        // Require matching year and language. If the manual entry
        // has a date, require that to match too.
        if (
          incomingCounts[incomingId] !== 1 ||
          manualYear !== film.y ||
          !manual.l ||
          norm(manual.l) !== norm(film.l) ||
          (manual.date && manual.date !== film.date)
        ) {
          return;
        }

        var metadata =
          typeof PREDS !== 'undefined' && Array.isArray(PREDS)
            ? PREDS.filter(function (p) {
                return p && norm(p.title) === key;
              })
            : [];

        if (metadata.length > 1) return;

        var details = metadata[0] || {};
        if (!manual.date) manual.date = film.date;
        if (!manual.tmdbId) manual.tmdbId = film.tmdbId;
        if (!manual.collectionId && film.collectionId) {
          manual.collectionId = film.collectionId;
        }
        if (!Array.isArray(manual.actors) || !manual.actors.length) {
          manual.actors = film.actors;
        }

        if (!manual.actor && !details.actor && film.actor) {
          manual.actor = film.actor;
        }

        if (!manual.director && !details.director && film.director) {
          manual.director = film.director;
        }

        if (!manual.collectionName && film.collectionName) {
          manual.collectionName = film.collectionName;
        }

        return;
      }

      UPCOMING.push(film);
      existing[key] = [film];
    });
    if (typeof renderPreds === 'function') renderPreds();
    console.info('[upcoming] TMDB discovery complete:', films.length, 'verified upcoming entries');
  }).catch(function (err) { console.warn('[upcoming] TMDB discovery unavailable:', err); });
})();

