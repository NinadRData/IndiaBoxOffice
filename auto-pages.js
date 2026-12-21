(function () {
    // Manual budgets are in ₹ crore.
 var manualDetails = {
    'https://www.sacnilk.com/movie/Battle_of_Galwan_2026': {
      director: 'Apoorva Lakhia',
      runtime: 154,
      actors: [
        {name: 'Salman Khan'},
        {name: 'Chitrangada Singh'},
        {name: 'Ankur Bhatia'},
        {name: 'Zeyn Shaw'},
        {name: 'Yashpal Sharma'}
      ]
    },
    'https://www.sacnilk.com/movie/OM_Chapter_1_Udhiram_2026': {
      budget: null,
      budgetSource: ''
    }
  };
  var months = [
    'Jan','Feb','Mar','Apr','May','Jun',
    'Jul','Aug','Sep','Oct','Nov','Dec'
  ];
    var weekdays = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
  var originalShow = window.showFilmPage;

  function buildAutoFilmDailyRows(days) {
    function change(current, previous) {
      return previous && previous.indiaNet > 0
        ? Math.round((current.indiaNet / previous.indiaNet - 1) * 1000) / 10
        : null;
    }

    var total = 0;

    return days.map(function (day, index) {
      var date = new Date(day.date + 'T00:00:00Z');
      total = Math.round((total + day.indiaNet) * 100) / 100;

      return {
        date: date.getUTCDate() + ' ' + months[date.getUTCMonth()],
        day: weekdays[date.getUTCDay()],
        gross: day.indiaNet,
        total: total,
        chgDay: change(day, days[index - 1]),
        chgWeek: change(day, days[index - 7])
      };
    });
  }
  var filmPageCredits = Object.create(null);

    var aliases = {
    '2026:ramayana': 'ramayanapart1',
    '2026:bhoothbangla': 'bhootbhangla',
    '2026:dhurandhar2therevenge': 'dhurandhar2',
    '2026:drishyam3theconclusion': 'drishyamtheconclusion',
    '2025:kantaraalegendchapter1': 'kantarachapter1',
    '2025:mahavatarnarsimha': 'mahavtarnarsimha'
  };

  function norm(value) {
    return String(value || '')
      .toLowerCase()
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]/g, '');
  }

  function identity(title, year) {
    var name = norm(title);
    var key = year + ':' + name;
    return year + ':' + (aliases[key] || name);
  }

  function similar(first, second) {
    first = norm(first);
    second = norm(second);

    return first.length >= 5 &&
      second.length >= 5 &&
      (first.indexOf(second) === 0 ||
       second.indexOf(first) === 0);
  }

  function el(tag, text, style) {
    var node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (style) node.style.cssText = style;
    return node;
  }

  function money(value) {
    return Number.isFinite(value)
      ? '₹' + value.toLocaleString('en-IN', {
          maximumFractionDigits: 2
        }) + ' Cr'
      : '—';
  }

   function simplePage(film) {
    var old = document.getElementById('page-film-' + film.key);
    if (old) old.remove();

    var page = el(
      'div',
      null,
      'background:#10171b;color:#fff;min-height:100vh'
    );
    page.id = 'page-film-' + film.key;
    page.className = 'page';

    var hero = el(
      'div',
      null,
      'position:relative;min-height:330px;display:flex;' +
      'align-items:flex-end;background:#24160f center/cover no-repeat;' +
      'overflow:hidden'
    );

    var shade = el(
      'div',
      null,
      'position:absolute;inset:0;' +
      'background:linear-gradient(90deg,rgba(25,10,5,.88),' +
      'rgba(12,10,10,.52)),linear-gradient(0deg,#080a0b,transparent 75%)'
    );
    hero.append(shade);

    var heroInner = el(
      'div',
      null,
      'position:relative;width:100%;max-width:1380px;' +
      'margin:auto;padding:2.2rem 1.5rem'
    );

    var back = el(
      'button',
      '← BACK',
      'padding:.4rem .75rem;border:1px solid rgba(255,255,255,.3);' +
      'border-radius:4px;background:rgba(255,255,255,.06);' +
      'color:#ddd;cursor:pointer;letter-spacing:2px;font-size:.65rem'
    );

    back.onclick = function () {
      if (typeof closeFilmRoute === 'function') closeFilmRoute();
      else showPage('main');
    };

    heroInner.append(back);

    heroInner.append(el(
      'span',
      '  ' + (film.lang || '—').toUpperCase() + '  ·  ' + film.year,
      'color:#f97316;font-size:.72rem;letter-spacing:2px'
    ));

    heroInner.append(el(
      'h1',
      film.title,
      'font-family:"Barlow Condensed",sans-serif;' +
      'font-size:clamp(3rem,7vw,6rem);font-weight:900;' +
      'line-height:.95;margin:1.5rem 0 .8rem'
    ));

    heroInner.append(el(
      'p',
      'Release: ' + (film.release || '—'),
      'color:#b7aaa3;font-size:.9rem'
    ));

    hero.append(heroInner);
    page.append(hero);

    var band = el(
      'div',
      null,
      'background:#090d0e;padding:2rem 1.5rem'
    );

    var stats = el(
      'div',
      null,
      'display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));' +
      'max-width:1380px;margin:auto;border:1px solid #283036;' +
      'border-radius:10px;overflow:hidden'
    );

    var cards = [
      ['India net', money(film.india), 'Domestic theatrical net', '#facc15'],
      ['Worldwide', money(film.ww), 'Global gross', '#facc15'],
      ['Opening weekend', '—', '3-day opening', '#fb923c'],
      ['Multiplier', '—', 'Opening to total', '#4ade80'],
      ['Footfalls', '—', 'Tickets sold', '#38bdf8'],
      ['Budget', '—', 'Production cost', '#a1a1aa'],
      ['Letterboxd', '—', 'Audience rating', '#a1a1aa']
    ];

    cards.forEach(function (item) {
      var card = el(
        'div',
        null,
        'padding:1.2rem;border-right:1px solid #20282d;' +
        'background:#0c1011;min-height:125px'
      );

      card.append(el(
        'div',
        item[0].toUpperCase(),
        'font-size:.58rem;letter-spacing:2px;' +
        'color:#78858b;font-weight:700'
      ));

      card.append(el(
        'div',
        item[1],
        'font-family:"Barlow Condensed",sans-serif;font-size:1.65rem;' +
        'font-weight:800;color:' + item[3] +
        ';margin:.5rem 0;overflow-wrap:anywhere'
      ));

      card.append(el(
        'div',
        item[2],
        'color:#7a858c;font-size:.72rem'
      ));

      stats.append(card);
    });

    band.append(stats);
    page.append(band);

    var content = el(
      'div',
      null,
      'max-width:1280px;margin:auto;padding:2.2rem 1.5rem 3rem'
    );

    var box = el(
      'div',
      null,
      'background:#11191d;border:1px solid #283036;' +
      'border-radius:10px;overflow:hidden'
    );

    var heading = el(
      'div',
      null,
      'padding:1.2rem 1.4rem;border-bottom:1px solid #283036'
    );

    heading.append(el(
      'h2',
      'Daily box office',
      'font-size:1.2rem;margin:0 0 .35rem'
    ));

    heading.append(el(
      'p',
      'India net · ₹ crore',
      'font-size:.72rem;color:#929fa6;margin:0'
    ));

    box.append(heading);

    var max = Math.max.apply(
      null,
      film.daily.map(function (day) {
        return Number(day.gross) || 0;
      })
    ) || 1;

    film.daily.forEach(function (day, index) {
      var row = el(
        'div',
        null,
        'display:flex;align-items:center;gap:1rem;' +
        'padding:.85rem 1.4rem;border-bottom:1px solid #222c31'
      );

      var label = el('div', null, 'width:110px;flex:none');

      label.append(el(
        'div',
        'Day ' + (index + 1),
        'font-weight:700;font-size:.8rem'
      ));

      label.append(el(
        'div',
        day.date,
        'color:#9ba6ac;font-size:.7rem;margin-top:.2rem'
      ));

      row.append(label);

      var track = el(
        'div',
        null,
        'flex:1;height:5px;background:#29343b;' +
        'border-radius:4px;overflow:hidden'
      );

      var width = Math.max(
        0,
        Math.min(100, (Number(day.gross) || 0) / max * 100)
      );

      track.append(el(
        'div',
        null,
        'height:100%;width:' + width + '%;' +
        'background:linear-gradient(90deg,#9a6503,#facc15)'
      ));

      row.append(track);

      var figures = el(
        'div',
        null,
        'text-align:right;white-space:nowrap'
      );

      figures.append(el(
        'div',
        money(day.gross),
        'font-weight:700;color:#facc15'
      ));

      figures.append(el(
        'div',
        'Total ' + money(day.total),
        'font-size:.68rem;color:#9ba6ac;margin-top:.2rem'
      ));

      row.append(figures);
      box.append(row);
    });

    content.append(box);

    var checked = film.fetchedAt
      ? new Date(film.fetchedAt).toLocaleString()
      : 'unknown';

    var note = el(
      'p',
            'Reported estimates · Last checked: ' + checked +
      ' · Missing details are shown as —.',
      'font-size:.72rem;color:#929fa6;margin:1rem 0'
    );

       content.append(note);
    page.append(content);

    document.body.append(page);
    showPage('film-' + film.key);

    if (typeof tmdbSearch === 'function') {
      tmdbSearch(film.title, film.year, function (result) {
        if (
          result &&
          result.backdrop &&
          /^https:\/\/image\.tmdb\.org\//.test(result.backdrop) &&
          hero.isConnected
        ) {
          hero.style.backgroundImage =
            'url("' + result.backdrop.replace(/["\\]/g, '') + '")';
        }
      });
    }
  }
  // Keep the latest verified cast when a later TMDB refresh lacks credits.
  // Only reuse observations for the same stable TMDB movie ID.
  function recoverFilmCredits(film) {
    if (!film || !Number.isInteger(film.tmdbId) || film.tmdbId <= 0) return film;
    var needsActors = !Array.isArray(film.actors) || !film.actors.length;
    var needsDirector = !film.director;
    if (!needsActors && !needsDirector) return film;
    var history = Array.isArray(film.observations) ? film.observations.slice().reverse() : [];
    var result = Object.assign({}, film);
    history.forEach(function (old) {
      if (!old || old.tmdbId !== film.tmdbId) return;
      if (needsActors && Array.isArray(old.actors) && old.actors.length) {
        var safe = old.actors.filter(function (person) { return person && typeof person.name === 'string' && person.name.trim() && !/[<>"`\\]/.test(person.name); });
        if (safe.length) { result.actors = safe; needsActors = false; }
      }
      if (needsDirector && typeof old.director === 'string' && old.director.trim() && !/[<>"`\\]/.test(old.director)) {
        result.director = old.director; result.directorId = old.directorId; needsDirector = false;
      }
    });
    return result;
  }

   function applyFilmCredits(page) {
    var metadata = filmPageCredits[page.sourceUrl + '|' + page.year];
    if (metadata && metadata.release && metadata.release !== page.release) {
      metadata = null;
    }

    var manual = manualDetails[page.sourceUrl] || {};
    var credit = metadata || {};
    var actors = Array.isArray(credit.actors) && credit.actors.length
      ? credit.actors
      : manual.actors || [];

    if (!Array.isArray(page.cast) || !page.cast.length) {
      page.cast = actors.filter(function (person) {
        return person && typeof person.name === 'string' && person.name.trim();
      }).slice(0, 10).map(function (person) {
        return { name: person.name.trim(), role: '' };
      });
    }

    if (!page.director || page.director === '—') {
      page.director = credit.director || manual.director || '—';
    }

    if (!page.runtime || page.runtime === '—') {
      page.runtime = Number.isInteger(credit.runtime) && credit.runtime > 0
        ? credit.runtime
        : manual.runtime || '—';
    }

  }

  window.applyFilmSourceCredits = applyFilmCredits;

  window.showFilmPage = function (key) {
    var page = Object.values(FILM_PAGES).find(function (film) {
      return film && film.key === key;
    });

    if (!page || !page.autoGenerated) {
      return originalShow.apply(this, arguments);
    }

    applyFilmCredits(page);
    page.studio = page.studio || '—';
      page.synopsis = page.synopsis || 'Synopsis not available.';

    var release = new Date(page.release + 'T00:00:00Z');

    // For a Friday release, the first three reported days are
    // Friday–Sunday. Don't calculate an opening weekend prematurely.
    if (
      page.ow == null &&
      release.getUTCDay() === 5 &&
      page.daily.length >= 3
    ) {
      page.ow = Math.round(
        page.daily.slice(0, 3).reduce(function (sum, day) {
          return sum + day.gross;
        }, 0) * 100
      ) / 100;
    }

    page.multiplier =
      page.ow > 0 && Number.isFinite(page.india)
        ? Math.round(page.india / page.ow * 100) / 100
        : null;

    page.overseas = Array.isArray(page.overseas)
      ? page.overseas
      : [];

       page.timeline = buildFilmWeeklyTimeline(page);

    // Use known worldwide figures for the comparison chart.
    page.comparable = FILMS
      .filter(function (film) {
        return film &&
          Number.isFinite(film.ww) &&
          film.ww > 0 &&
          film.n !== page.title;
      })
      .slice()
      .sort(function (a, b) {
        return b.ww - a.ww;
      })
      .slice(0, 5)
      .map(function (film) {
        return {
          n: film.n + ' (' + film.y + ')',
          ww: film.ww
        };
      });

    if (Number.isFinite(page.ww) && page.ww > 0) {
      page.comparable.push({
        n: page.title + ' (' + page.year + ')',
        ww: page.ww,
        highlight: true
      });
    }

    var result = originalShow.apply(this, arguments);
    var root = document.getElementById('page-film-' + key);

    if (root) {
      var body = root.querySelector(
        'div[style*="grid-template-columns:1fr 1fr"]'
      );

      var displayedPage = filmPageWithCatalogMetrics(page);
      if (body && !(displayedPage.budget > 0 && displayedPage.ww > 0)) {
        var note = document.createElement('div');
        note.style.cssText =
          'grid-column:1/-1;background:var(--bg3);' +
          'border:1px solid rgba(255,255,255,.07);' +
          'border-radius:6px;padding:1.25rem 1.5rem';

        var heading = document.createElement('strong');
        heading.textContent = 'Profitability';
        note.appendChild(heading);

        var message = document.createElement('p');
        message.textContent =
          'Not available: budget or worldwide gross has not been reported.';
        message.style.color = '#a5afb6';
        note.appendChild(message);

        body.insertBefore(note, body.firstChild);
      }

      var footer = root.querySelector('footer');
      if (footer) {
        footer.textContent =
                   'Box Office India · Reported estimates · Last checked: ' +
          (page.fetchedAt
            ? new Date(page.fetchedAt).toLocaleString()
            : 'unknown');
      }
    }

    return result;
  };
        window.autoFilmPagesReady = Promise.all([
      window.loadDailyFeeds(),
      window.iboReadSharedJSON('data/reception.json')
        .catch(function () { return null; }),
      window.iboReadSharedJSON('data/actor-filmographies.json')
        .catch(function () { return null; })
    ]).then(function (results) {
      var tracker = results[0][0];
      var data = results[0][1];
      var reception = results[1];
      var backup = results[2];
      // Use the most recent saved profile for each stable TMDB person ID.
      // The separate snapshot provides coverage before the scheduled feed
      // has had a chance to refresh all seven actors.
      if (backup && backup.source === 'TMDB' && Array.isArray(backup.filmographies)) {
        if (!reception || reception.source !== 'TMDB') reception = {source: 'TMDB', films: [], filmographies: []};
        reception = Object.assign({}, reception);
        var profiles = Array.isArray(reception.filmographies) ? reception.filmographies.slice() : [];
        backup.filmographies.forEach(function (saved) {
          if (!saved || saved.role !== 'actor' || !Number.isInteger(saved.id)) return;
          var i = profiles.findIndex(function (item) { return item && item.role === saved.role && item.id === saved.id; });
          if (i < 0) profiles.push(saved);
          else if ((saved.checked || '') > (profiles[i].checked || '')) profiles[i] = saved;
        });
        reception.filmographies = profiles;
      }
       var personGenders = window.peopleGenderByName = new Map();
    var personIds = window.peopleTmdbIdsByName = new Map();
    var cameoCredits = window.peopleCameoCredits = new Map();
    var voiceCredits = window.peopleVoiceCredits = new Map();
    var castBilling = window.peopleCastBilling = new Map();

    function saveGender(name, gender) {
      if (!name || ![1, 2].includes(gender)) return;
      var canonical = recordCreditName(name);
      var key = actorIndustryKey(canonical);
      var previous = personGenders.get(key);
      personGenders.set(key, previous && previous.gender !== gender
        ? {name: canonical, gender: 0}
        : {name: canonical, gender: gender});
    }

    function saveCameo(title, year, name) {
      var id = FilmCatalog.identity(title, year);
      if (!cameoCredits.has(id)) cameoCredits.set(id, new Set());
      cameoCredits.get(id).add(actorIndustryKey(recordCreditName(name)));
    }

    function isCameo(value) {
      return /\b(?:cameo|special appearance|guest appearance|guest role)\b/i.test(value || '');
    }
    [
      ['Sree Ayyappanum Vavarum', 1982],
      ['Itha Innu Muthal', 1984],
      ['Vasantha Sena', 1985],
      ['Poomukhappadiyil Ninneyum Kaathu', 1986],
      ['Geetham', 1986],
      ['Peruvannapurathe Visheshangal', 1989],
      ['Gopura Vasalile', 1991],
      ['Achaneyanenikkishtam', 2001],
      ['Unnathangalil', 2001],
      ['Love', 2004],
      ['Kilukkam Kilukilukkam', 2006],
      ['Halla Bol', 2008],
      ['Tezz', 2012],
      ['Kadal Kadannu Oru Maathukutty', 2013],
      ['Koothara', 2014],
      ['Mythri', 2015],
      ['Rasam', 2015],
      ['Aadhi', 2018],
      ['Thudakkam', 2026],
      ['Khalifa: The Ruler', 2026], ['Khalifa', 2026],
      ['Haiwaan', 2026], ['Jailer 2', 2026],
      ['Bha. Bha. Ba.', 2025], ['Bha Bha Bha', 2025], ['Kannappa', 2025]
    ].forEach(function (film) { saveCameo(film[0], film[1], 'Mohanlal'); });
    // Explicit user corrections: these are not cameo labels.
    var rejectedCredits = {
      '2013:krrish3': ['abhishekbachchan'],
      '2027:kaaka': ['mohanlal'],
      '2024:article370': ['ajaydevgn'],
      '2025:chhaava': ['ajaydevgn'],
      '2026:jailer2': ['vijaysethupathi']
    };
    function rejected(title, year, person) {
      var names = rejectedCredits[FilmCatalog.identity(title, Number(year))] || [];
      return names.includes(actorIndustryKey(recordCreditName(person)));
    }
    window.isRejectedFilmCredit = rejected;
    var originalCreditCheck = window.countsAsActingCredit;
    if (typeof originalCreditCheck === 'function') {
      window.countsAsActingCredit = function (film, person) {
        if (film && rejected(film.n || film.title, film.y || film.year, person)) return false;
        return originalCreditCheck.apply(this, arguments);
      };
    }
    function creditName(entry) {
      return typeof entry === 'string' ? entry : entry && (entry.name || entry.actor) || '';
    }
    // Only the explicit corrections above may remove existing manual credits.
    function removeRejected(list, title, year) {
      return list.filter(function (credit) { return !rejected(title, year, creditName(credit)); });
    }
    FILMS.forEach(function (film) {
      if (!film || !film.n || !film.y) return;
      if (Array.isArray(film.actors)) film.actors = removeRejected(film.actors, film.n, film.y);
      if (Array.isArray(film.billedActors)) film.billedActors = removeRejected(film.billedActors, film.n, film.y);
    });
    Object.values(FILM_PAGES).forEach(function (page) {
      if (!page || !page.title || !page.year || !Array.isArray(page.cast)) return;
      page.cast = removeRejected(page.cast, page.title, page.year);
    });
    // Build the full identity index before importing any credits. A shared
    // name with multiple TMDB IDs is left for review, never merged by name.
    var sourcePeople = new Map();
    function rememberPerson(role, name, id) {
      if (!name || !Number.isInteger(id) || id <= 0) return;
      var key = role + ':' + actorIndustryKey(recordCreditName(name));
      if (!sourcePeople.has(key)) sourcePeople.set(key, new Set());
      sourcePeople.get(key).add(id);
    }
    if (reception && reception.source === 'TMDB') {
      (Array.isArray(reception.filmographies) ? reception.filmographies : []).forEach(function (p) {
        if (p && (p.role === 'actor' || p.role === 'director')) rememberPerson(p.role, p.name, p.id);
      });
      (Array.isArray(reception.films) ? reception.films : []).forEach(function (f) {
        (f && Array.isArray(f.actors) ? f.actors : []).forEach(function (p) {
          if (p) rememberPerson('actor', p.name, p.id);
        });
      });
    }
    function sourcePersonUnambiguous(role, name, id) {
      var ids = sourcePeople.get(role + ':' + actorIndustryKey(recordCreditName(name)));
      return Number.isInteger(id) && id > 0 && ids && ids.size === 1 && ids.has(id);
    }
      if (reception?.source === 'TMDB' && Array.isArray(reception.filmographies)) {
        var byId = new Map();
        var languages = {
          hi: 'Hindi', te: 'Telugu', ta: 'Tamil', ml: 'Malayalam', kn: 'Kannada',
          bn: 'Bengali', mr: 'Marathi', pa: 'Punjabi', en: 'English'
        };
          FILMS.forEach(function (film) {
          if (!film?.n || !film.y) return;
          var id = FilmCatalog.identity(film.n, film.y);
          byId.set(id, byId.has(id) ? null : film);
        });
                  // Link a TMDB movie ID only when it identifies one existing film.
        // Ambiguous matches are skipped instead of merged.
        var byTmdbId = new Map();
        var idsForMovie = new WeakMap();

        function rememberTmdb(id, film) {
          if (!Number.isInteger(id) || id <= 0 || !film) return;
          if (!idsForMovie.has(film)) idsForMovie.set(film, new Set());
          idsForMovie.get(film).add(id);

          if (!byTmdbId.has(id)) {
            byTmdbId.set(id, film);
          } else if (byTmdbId.get(id) !== film) {
            byTmdbId.set(id, null);
          }
        }

        FILMS.forEach(function (film) {
          rememberTmdb(film && film.tmdbId, film);
        });

        (
          Array.isArray(reception.films)
            ? reception.films
            : []
        ).forEach(function (entry) {
          if (
            !entry ||
            !entry.title ||
            !entry.year ||
            !entry.tmdbId
          ) {
            return;
          }

          var titleId = FilmCatalog.identity(
            entry.title,
            entry.year
          );

          var match = byId.get(titleId);

          if (!match || Number(match.y) !== Number(entry.year)) {
            return;
          }

          var source = match.sourceUrl || match.sacnilkUrl;

          if (source && entry.url && source !== entry.url) {
            return;
          }

          rememberTmdb(entry.tmdbId, match);
        });

        

             var today = new Intl.DateTimeFormat('sv-SE', {
          timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'
        }).format(new Date());
        var upcomingCredits = [];
        window.peopleUpcomingCredits = upcomingCredits;

        reception.filmographies.forEach(function (profile) {
          if (!profile?.name || !['actor', 'director'].includes(profile.role) ||
              !Array.isArray(profile.films)) return;
          if (!sourcePersonUnambiguous(profile.role, profile.name, profile.id)) return;

          if (profile.role === 'actor') {
            saveGender(profile.name, profile.gender);

            // Retain the verified TMDB person ID from the profile.
            // If a name maps to multiple IDs, the existing search
            // logic treats it as ambiguous.
            if (
              Number.isInteger(profile.id) &&
              profile.id > 0
            ) {
              var profileKey = actorIndustryKey(
                recordCreditName(profile.name)
              );

              if (profileKey) {
                if (!personIds.has(profileKey)) {
                  personIds.set(profileKey, new Set());
                }

                personIds.get(profileKey).add(profile.id);
              }
            }
          }
          profile.films.forEach(function (credit) {
            if (!credit || !credit.title || !Number.isInteger(credit.year)) return;
            // User correction: documentary, not a film entry.
            if (FilmCatalog.identity(credit.title, credit.year) === '2018:100yearsofchrysostom') return;
            var knownFilm = Number.isInteger(credit.tmdbId) ? byTmdbId.get(credit.tmdbId) : null;
            if (rejected(credit.title, credit.year, profile.name) ||
                (knownFilm && rejected(knownFilm.n, knownFilm.y, profile.name))) return;
                      // Exclude a behind-the-scenes item only when TMDB also
            // identifies it as documentary or TV content.
            var genres = Array.isArray(credit.genreIds)
              ? credit.genreIds
              : [];

            var behindTheScenes =
              /\b(?:behind[ -]the[ -]scenes|behind\s*(?:and|&)\s*beyond|making[ -]of)\b/i
                .test(credit.title);

                       var selfCredit =
              /^\s*(?:self|himself|herself|themselves)(?:\s*[-(].*)?\s*$/i
                .test(credit.character || '');

            if (
              (
                genres.includes(99) ||
                genres.includes(10770) ||
                selfCredit
              ) &&
              behindTheScenes
            ) {
              return;
            }

           
            // Filmography sources do not consistently tag guest appearances.
            // These TMDB movie IDs were checked against filmography sources
            // including https://en.wikipedia.org/wiki/Rajinikanth_filmography
            // and the corresponding filmographies for the other actors.
            // Keep the overrides when the source refreshes.
            var guestMovieIds = {
              91555: [331527,331532,66308,331539,66289,304512,66280,331561,154311,326457,304260,331567,66266,331295,331569,371576,66249,78840,331573,137164,12274,41517,1044552],
              1293681: [282605,267369], // Chandra: Yash appears in a song
              108215: [278422,63811,215248],
              147023: [412326,966719],
              148037: [22052],
              237045: [308165,1232232],
              147079: [1301219,279330,279108,224953,23790,244025,364080,331568]
            };
            var voiceOrNarration = profile.role === 'actor' &&
              [91555,1293681,108215,147023,148037,237045,147079].includes(profile.id) &&
              /\b(?:narrat(?:or|ion)|voice[ -]?over|voice)\b/i.test(credit.character || '');
            var sourcedGuest = profile.role === 'actor' &&
              (guestMovieIds[profile.id] || []).includes(credit.tmdbId);
            // Documentary profiles are not theatrical filmography entries.
            if (profile.role === 'actor' && genres.includes(99)) return;
            if (voiceOrNarration) {
              var voiceId = FilmCatalog.identity(credit.title, credit.year);
              if (!voiceCredits.has(voiceId)) voiceCredits.set(voiceId, new Set());
              voiceCredits.get(voiceId).add(actorIndustryKey(recordCreditName(profile.name)));
              return;
            }
            if (profile.role === 'actor' && (isCameo(credit.character) || sourcedGuest || /\bguest\s+appearence\b/i.test(credit.character || ''))) {
              var titleId = FilmCatalog.identity(credit.title, credit.year);
              if (byId.has(titleId) && !byId.get(titleId)) return;
              var titleFilm = byId.get(titleId);
              var tmdbId = Number.isInteger(credit.tmdbId) ? credit.tmdbId : null;
              if (tmdbId && byTmdbId.has(tmdbId) && !byTmdbId.get(tmdbId)) return;
              var stableFilm = tmdbId ? byTmdbId.get(tmdbId) : null;
              if (stableFilm && titleFilm && stableFilm !== titleFilm) return;
              var match = stableFilm || titleFilm;
              if (!match || Number(match.y) !== credit.year) return;
              var mappedIds = idsForMovie.get(match);
              if (tmdbId && mappedIds && (mappedIds.size !== 1 || !mappedIds.has(tmdbId))) return;
              if (tmdbId && Number.isInteger(match.tmdbId) && match.tmdbId !== tmdbId) return;
              var creditLanguage = languages[credit.language];
              var matchLanguage = typeof match.l === 'string' ? match.l.trim() : '';
              if (!stableFilm && creditLanguage && matchLanguage &&
                  Object.values(languages).some(function (name) { return name.toLowerCase() === matchLanguage.toLowerCase(); }) &&
                  creditLanguage.toLowerCase() !== matchLanguage.toLowerCase()) return;
              if (!rejected(match.n, match.y, profile.name)) saveCameo(match.n, match.y, profile.name);
              return;
            }

            if (credit.release && credit.release > today) {
              upcomingCredits.push({
                name: profile.name,
                role: profile.role,
                title: credit.title,
                year: credit.year,
                date: credit.release,
                language: languages[credit.language] || ''
              });
              return;
            }

                        var id = FilmCatalog.identity(
              credit.title,
              credit.year
            );

            // Do not guess when a title-and-year match is ambiguous.
            if (byId.has(id) && !byId.get(id)) return;

            // Verified spelling and transliteration variants refer to the
            // same TMDB film. Resolve them before considering a new entry.
            var verifiedTitles = {
              66272: ['Padikkathavan', 1985],
              306383: ['Gajakesari', 2014],
              80880: ['Arya', 2004], 34763: ['Arya 2', 2009],
              333876: ['S/O Satyamurthy', 2015],
              295590: ['Govindudu Andarivadele', 2014],
              113728: ['Dammu', 2012],
              256040: ['Baahubali', 2015], 350312: ['Baahubali 2', 2017],
              279124: ['Athaku Yamudu Ammayiki Mogudu', 1989]
            };
            var alias = verifiedTitles[credit.tmdbId];
            var aliasId = alias && alias[1] === credit.year
              ? FilmCatalog.identity(alias[0], alias[1]) : null;
            if (aliasId && byId.has(aliasId) && !byId.get(aliasId)) return;
            var byTitle = byId.get(id) || (aliasId ? byId.get(aliasId) : null);

            var hasTmdb =
              Number.isInteger(credit.tmdbId) &&
              credit.tmdbId > 0;

            // Do not merge an ID that maps to multiple films.
            if (
              hasTmdb &&
              byTmdbId.has(credit.tmdbId) &&
              !byTmdbId.get(credit.tmdbId)
            ) {
              return;
            }

            var byStableId = hasTmdb
              ? byTmdbId.get(credit.tmdbId)
              : null;

            // Keep conflicting movie IDs separate.
            if (
              hasTmdb &&
              byTitle &&
              Number.isInteger(byTitle.tmdbId) &&
              byTitle.tmdbId !== credit.tmdbId
            ) {
              return;
            }

            // A differing release year needs review rather than
            // an automatic merge.
            if (
              byStableId &&
              Number(byStableId.y) !== credit.year
            ) {
              return;
            }

            if (
              byStableId &&
              byTitle &&
              byStableId !== byTitle
            ) {
              return;
            }

            var film = byStableId || byTitle;
            var mappedIds = film && idsForMovie.get(film);
            if (hasTmdb && mappedIds && (mappedIds.size !== 1 || !mappedIds.has(credit.tmdbId))) return;
            var sourceLanguage = languages[credit.language];
            var filmLanguage = film && typeof film.l === 'string' ? film.l.trim() : '';
            if (film && !byStableId && sourceLanguage && filmLanguage &&
                Object.values(languages).some(function (name) { return name.toLowerCase() === filmLanguage.toLowerCase(); }) &&
                sourceLanguage.toLowerCase() !== filmLanguage.toLowerCase()) return;

            if (film && aliasId && hasTmdb && !Number.isInteger(film.tmdbId)) {
              film.tmdbId = credit.tmdbId;
              rememberTmdb(credit.tmdbId, film);
            }
            if (!film) {
              film = {
                n: credit.title,
                y: credit.year,
                l: languages[credit.language] || '',
                actors: [],
                billedActors: []
              };

              byId.set(id, film);

              if (hasTmdb) {
                film.tmdbId = credit.tmdbId;
                rememberTmdb(credit.tmdbId, film);
              }

              FILMS.push(film);
            }
                          if (!film.release && /^\d{4}-\d{2}-\d{2}$/.test(credit.release || '')) {
              film.release = credit.release;
            }

            if (profile.role === 'director') {
              // Preserve an existing manual director field; fill it only when absent.
              var directors = peopleGrossDirectorNames(film.director);
              if (!directors.length) film.director = profile.name;
              return;
            }

            if (!Array.isArray(film.actors)) film.actors = [];
            var profilePersonKey = actorIndustryKey(recordCreditName(profile.name));
            if (!film.actors.some(function (name) {
              return actorIndustryKey(recordCreditName(name)) === profilePersonKey;
            })) film.actors.push(profile.name);

            var firstFive = Number.isInteger(credit.order) && credit.order >= 0 && credit.order < 5;
            var cameo = /\b(?:cameo|special appearance|guest appearance)\b/i.test(credit.character);
            if (firstFive && !cameo && Array.isArray(film.billedActors) &&
                film.billedActors.length < 5 && !film.billedActors.includes(profile.name)) {
              film.billedActors.push(profile.name);
            }
          });
        });

        _lookupPool = null;
      }

          if (reception && reception.source === 'TMDB' && Array.isArray(reception.films)) {
        /*
         * Index all matching master entries once. Retaining every
         * match preserves the existing duplicate-safety check.
         */
        var creditMastersByIdentity = new Map();

        FILMS.forEach(function (entry) {
          var id = FilmCatalog.identity(entry.n, entry.y);

          if (!creditMastersByIdentity.has(id)) {
            creditMastersByIdentity.set(id, []);
          }

          creditMastersByIdentity.get(id).push(entry);
        });

        reception.films.forEach(function (film) {
          film = recoverFilmCredits(film);
          if (!film || typeof film.url !== 'string' ||
              !Number.isInteger(film.year) || !Number.isInteger(film.tmdbId)) return;

          var key = film.url + '|' + film.year;
                   filmPageCredits[key] = Object.prototype.hasOwnProperty.call(filmPageCredits, key)
            ? null
            : film;

          var id = FilmCatalog.identity(film.title, film.year);
                   var matches = creditMastersByIdentity.get(id) || [];
          if (matches.length !== 1) return;

          var master = matches[0];
          var sourceUrl = master.sourceUrl || master.sacnilkUrl;
          if (sourceUrl && sourceUrl !== film.url) return;

          // A mismatched stable movie ID or ambiguous person is not imported.
          if (Number.isInteger(master.tmdbId) && master.tmdbId !== film.tmdbId) return;
          var cast = (Array.isArray(film.actors) ? film.actors : []).filter(function (person) {
            return typeof person?.name === 'string' && person.name.trim() &&
              !/[<>"`\\]/.test(person.name) &&
              sourcePersonUnambiguous('actor', person.name, person.id) &&
              !rejected(master.n, master.y, person.name);
          });

                   cast.forEach(function (person) {
            saveGender(person.name, person.gender);

            if (Number.isInteger(person.id) && person.id > 0) {
              var personKey = actorIndustryKey(recordCreditName(person.name));
              if (!personIds.has(personKey)) personIds.set(personKey, new Set());
              personIds.get(personKey).add(person.id);
            }

            if (isCameo(person.character)) saveCameo(film.title, film.year, person.name);
          });
          var existingActors = Array.isArray(master.actors) ? master.actors : [];
          var seenActors = new Set(existingActors.map(function (name) {
            return actorIndustryKey(recordCreditName(name));
          }));
          var firstTenIds = new Set((Array.isArray(film.actors) ? film.actors : [])
            .slice(0, 10).map(function (person) { return person && person.id; }));
          var additions = cast.filter(function (person) { return firstTenIds.has(person.id); }).map(function (person) {
            return recordCreditName(person.name);
          }).filter(function (name) {
            var key = actorIndustryKey(name);
            if (!key || seenActors.has(key)) return false;
            seenActors.add(key);
            return true;
          });
          master.actors = existingActors.concat(additions);

          if (cast.some(function (person) { return Number.isInteger(person.order); })) {
            castBilling.set(id, cast.filter(function (person) {
              return Number.isInteger(person.order) && person.order >= 0 &&
                person.order < 5 && !isCameo(person.character);
            }).map(function (person) { return recordCreditName(person.name); }));
          }
        });
      }

      var actressSelect = document.getElementById('actressSelect');
      if (actressSelect) {
        var selectedActress = actressSelect.value;
        var names = new Set(Object.keys(ACTRESS_DATA).map(recordCreditName));
        personGenders.forEach(function (person) {
          if (person.gender === 1) names.add(person.name);
        });

        while (actressSelect.options.length > 1) actressSelect.remove(1);
        Array.from(names).filter(isRecordActress).sort().forEach(function (name) {
          actressSelect.add(new Option(name, name));
        });
        if (Array.from(actressSelect.options).some(function (option) {
          return option.value === selectedActress;
        })) actressSelect.value = selectedActress;
      }
      if (
        !data ||
        !Array.isArray(data.films) ||
        !Array.isArray(FILMS) ||
        typeof FILM_PAGES === 'undefined'
      ) return;
        var reportedAmounts = Object.create(null);

      data.films.forEach(function (film) {
        if (!film || !Number.isInteger(film.year) ||
            !/^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/.test(film.url || '')) {
          return;
        }

        var sourceKey = film.url + '|' + film.year;
        if (Object.prototype.hasOwnProperty.call(reportedAmounts, sourceKey)) {
          reportedAmounts[sourceKey] = null;
          return;
        }

        reportedAmounts[sourceKey] = {
          budget: Number.isFinite(film.budget) && film.budget > 0 &&
            film.budgetSource === film.url ? film.budget : null,
          overseasGross: Number.isFinite(film.overseasGross) &&
            film.overseasGross > 0 &&
            film.overseasGrossSource === film.url ? film.overseasGross : null,
          source: film.url
        };
      });

      window.reportedSacnilkAmounts = reportedAmounts;

      var selectedDaily = Object.create(null);

      window.resolveDailyFeeds(tracker, data).forEach(function (record) {
        selectedDaily[record.film.url] = record;
      });


      data.films.forEach(function (film) {
        if (
          !film ||
          typeof film.title !== 'string' ||
          /[<>'"`]/.test(film.title) ||
          !Number.isInteger(film.year) ||
          !/^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/.test(
            film.url
          ) ||
          !Array.isArray(film.days) ||
          !film.days.length ||
          !Number.isFinite(film.indiaNet)
        ) return;

        var days = film.days.slice().sort(function (a, b) {
          return a.day - b.day;
        });

        var release = new Date(film.release + 'T00:00:00Z');
        if (!Number.isFinite(release.getTime())) return;
                         var selected = selectedDaily[film.url];

        // Skip ambiguous sources. Otherwise use the shared choice.
        if (!selected) return;

        if (selected.source === 'tracker') {
          days = selected.film.days.slice().sort(function (a, b) {
            return a.day - b.day;
          });
        }


        var invalid = days.some(function (day, index) {
          var expected = new Date(
            release.getTime() + index * 86400000
          );

          return !day ||
            day.day !== index + 1 ||
            !Number.isFinite(day.indiaNet) ||
            day.indiaNet < 0 ||
            day.date !== expected.toISOString().slice(0, 10);
        });

        if (invalid) return;

        var key = identity(film.title, film.year);

        var existing = FILMS.filter(function (item) {
          return item &&
            item.y === film.year &&
            identity(item.n, item.y) === key;
        });

        if (existing.length > 1) return;

        var possibleDuplicate = FILMS.some(function (item) {
          return item &&
            item.y === film.year &&
            identity(item.n, item.y) !== key &&
            similar(item.n, film.title);
        });

        if (existing.length === 0 && possibleDuplicate) return;

        if (existing.length === 0) {
          FILMS.push({
            n: film.title,
            y: film.year,
            l: film.language || '—',
            india: film.indiaNet,
            ww: film.worldwideGross,
            ow: null,
            actors: [],
            sourceUrl: film.url
          });
        }

        var pages = Object.keys(FILM_PAGES)
          .map(function (item) {
            return FILM_PAGES[item];
          })
          .filter(function (page, index, all) {
            return page &&
              page.year === film.year &&
              identity(page.title, page.year) === key &&
              all.indexOf(page) === index;
          });

        if (pages.length > 1) return;

        // Link a unique match to its source without overwriting
        // a source URL that was already chosen.
        var master = existing.length === 1 ? existing[0] : null;
        var matchedPage = pages.length === 1 ? pages[0] : null;

        var masterUrl = master &&
          (master.sacnilkUrl || master.sourceUrl);

        var pageUrl = matchedPage &&
          (matchedPage.sacnilkUrl || matchedPage.sourceUrl);

        if (
          (masterUrl && masterUrl !== film.url) ||
          (pageUrl && pageUrl !== film.url)
        ) return;

        if (master && !masterUrl) {
          master.sourceUrl = film.url;
        }

        if (matchedPage && !pageUrl) {
          matchedPage.sourceUrl = film.url;
        }

        if (pages.length === 0) {
          var near = Object.keys(FILM_PAGES).some(function (item) {
            var page = FILM_PAGES[item];
            return page &&
              page.year === film.year &&
              similar(page.title, film.title);
          });

          if (near) return;

          var slug = film.url.split('/').pop()
            .toLowerCase()
            .replace(/[^a-z0-9_-]/g, '-');

          var pageKey = 'auto-' + slug;
          if (FILM_PAGES[pageKey]) return;

          FILM_PAGES[pageKey] = {
            key: pageKey,
            title: film.title,
            year: film.year,
            release: film.release,
            lang: film.language || '—',
            india: film.indiaNet,
            ww: film.worldwideGross,
            daily: buildAutoFilmDailyRows(days),
            sourceUrl: film.url,
            fetchedAt: film.fetchedAt,
            autoGenerated: true
          };
        } else if (pages[0].autoGenerated) {
                    pages[0].daily = buildAutoFilmDailyRows(days);

          pages[0].india = film.indiaNet;
          pages[0].ww = film.worldwideGross;
          pages[0].fetchedAt = film.fetchedAt;
        }

        var manual = manualDetails[film.url];

        if (manual && Number.isFinite(manual.budget) && manual.budget > 0) {
          var masterMatches = FILMS.filter(function (item) {
            return item &&
              item.y === film.year &&
              identity(item.n, item.y) === key;
          });

          if (masterMatches.length === 1 && masterMatches[0].budget == null) {
            masterMatches[0].budget = manual.budget;
            masterMatches[0].budgetSource = manual.budgetSource || null;
          }

          var slug = film.url.split('/').pop()
            .toLowerCase()
            .replace(/[^a-z0-9_-]/g, '-');

          var targetPage = FILM_PAGES['auto-' + slug];

          if (
            targetPage &&
            targetPage.autoGenerated &&
            targetPage.sourceUrl === film.url
          ) {
            targetPage.budget = manual.budget;
            targetPage.budgetSource = manual.budgetSource || null;
          }
        }
      });

      if (typeof _lookupPool !== 'undefined') _lookupPool = null;
      if (typeof renderYrTable === 'function') renderYrTable();
      if (typeof renderTG === 'function') renderTG();
      if (typeof renderTraj === 'function') renderTraj();
      document.dispatchEvent(new Event('opening-weekend-data-ready'));
    })
    .catch(function (error) {
      console.warn('Automatic film discovery unavailable:', error);
    });
})();
