(function () {
  'use strict';

  var movieUrl = /^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/;
  var aliases = {
    // Verified release-year-specific transliterations.
    '1985:padikkadavan': 'padikkathavan',
    '1989:mappillai': 'mappilai',
    '1999:padaiyappa': 'padayappa',
    '2014:gajakessari': 'gajakesari',
    '2004:aarya': 'arya', '2009:aarya2': 'arya2',
    '2015:sonofsatyamurthy': 'sosatyamurthy',
    '2014:govinduduandarivaadele': 'govinduduandarivadele',
    '2012:dhammu': 'dammu',
    '1989:attakuyamuduammayikimogudu': 'athakuyamuduammayikimogudu',
        '2024:devarapart1': 'devara',
    '2024:devarapartone': 'devara',
    '2024:thegreatestofalltime': 'thegoat',
    '2024:greatestofalltime': 'thegoat',
    '2020:tanhajitheunsungwarrior': 'tanhaji',
        '2019:urithesurgicalstrike': 'uri',
    '2026:ramayana': 'ramayanapart1',
    '2026:dhurandhar2therevenge': 'dhurandhar2',
       '2026:bhoothbangla': 'bhootbhangla',
    '2026:bhoothbhangla': 'bhootbhangla',
    '2026:bhootbangla': 'bhootbhangla',
    '2023:tujhoothimainmakaar': 'tujhoothimainmakkaar',
    '2023:tujhoothimainmakkar': 'tujhoothimainmakkaar',
    '2022:brahmastra': 'brahmastrapartoneshiva',
    '2022:brahmastrapart1shiva': 'brahmastrapartoneshiva',
    '2022:brahmastrashiva': 'brahmastrapartoneshiva',
    '2026:drishyam3theconclusion': 'drishyamtheconclusion',
    '2025:kantaraalegendchapter1': 'kantarachapter1',
    '2025:mahavatarnarsimha': 'mahavtarnarsimha',
          '2023:gadar2thekathacontinues': 'gadar2',
    '2025:lokahchapter1chandra': 'lokahchapter1',
    '2024:gunturkaraam': 'gunturkaaram',
    '2023:salaarpart1ceasefire': 'salaar',
        '2023:salaarceasefirepart1': 'salaar',
       '2021:pushpatherisepart1': 'pushpatherise',
    '2021:pushpapart1therise': 'pushpatherise',
    '2021:pushpapart1': 'pushpatherise',
    '2022:kgfchapter2': 'kgf2',
    '2024:pushpa2therule': 'pushpa2',
    '2024:pushpatherulepart2': 'pushpa2',
    '2024:pushpatherule': 'pushpa2',
    '2022:ponniyinselvanpart1': 'ponniyinselvani',
    '2022:ponniyinselvan1': 'ponniyinselvani',
    '2022:ps1': 'ponniyinselvani',
    '2023:ponniyinselvanpart2': 'ponniyinselvanii',
    '2023:ponniyinselvan2': 'ponniyinselvanii',
       '2023:ps2': 'ponniyinselvanii',
       '2023:walterveeraiya': 'waltairveerayya',
    '2023:waltairveeraiya': 'waltairveerayya',
    '2023:walterveerayya': 'waltairveerayya',
    '2023:bholashankar': 'bholaashankar',
    '2023:bholaashankara': 'bholaashankar',
    '2023:bholashankara': 'bholaashankar',
    '2026:ramayanariseofalegend': 'ramayanapart1',
    '2015:baahubalithebeginning': 'baahubali',
       '2017:baahubali2theconclusion': 'baahubali2',
    '2023:rockyaurranikiipremkahaani': 'rockyaurranikipremkahani',
      '2023:rockyaurranikipremkahaani': 'rockyaurranikipremkahani',
    '2011:pyarkapunchnama': 'pyaarkapunchnama',
    '2014:kaanchi': 'kaanchitheunbreakable',
    '2019:lukkachuppi': 'lukachuppi',
    '2023:satyanarayankikatha': 'satyapremkikatha',
    '2026:prahaartheujjwalnikamstory': 'prahaartheuntoldstoryofujjwalnikam',
    '2026:vvanforceoftheforrest': 'vvaan',
    '2026:vvaanforceoftheforrest': 'vvaan',
    '2026:thevvaanforceoftheforrest': 'vvaan',
    '2026:vvaanforceoftheforest': 'vvaan',
    '2026:vvanforceoftheforest': 'vvaan'
  };

    var verifiedPartOne = new Map();
  var verifiedPartOneIds = new Set();

  function rawTitleKey(title, year) {
    var name = String(title || '').normalize('NFKD').toLowerCase()
      .replace(/[\u0300-\u036f]/g, '').replace(/&/g, 'and').replace(/[^a-z0-9]/g, '');
    return Number(year) + ':' + name;
  }

  function identity(title, year) {
    var key = rawTitleKey(title, year);
    var match = verifiedPartOne.get(key);
       if (match) key = rawTitleKey(match.title, year);
    return aliases[key] ? Number(year) + ':' + aliases[key] : key;
  }

  function partOneTitle(title, year) {
    return verifiedPartOne.get(rawTitleKey(title, year))?.title || '';
  }

  function reconcilePartOne(masters, pages, feeds) {
    verifiedPartOne.clear();
    verifiedPartOneIds.clear();

    var sourceGroups = new Map();
    var localGroups = new Map();
    var removed = new Set();

    function base(title, year) {
      var stem = String(title || '').trim()
        .replace(/(?:[\s:–—-]+|\s*\()part\s+(?:1|one)\)?\s*$/i, '');
      return rawTitleKey(stem, year);
    }

    (feeds || []).forEach(function (feed) {
      (feed?.films || []).forEach(function (film) {
        if (film?.title && Number.isInteger(film.year) && movieUrl.test(film.url || '')) {
          group(sourceGroups, base(film.title, film.year), film);
        }
      });
    });

    masters.forEach(function (film) {
      if (film?.n) group(localGroups, base(film.n, film.y), {title: film.n, row: film, master: true});
    });
    pages.forEach(function (page) {
      if (page?.title) group(localGroups, base(page.title, page.year), {title: page.title, row: page});
    });

    localGroups.forEach(function (references, key) {
      var sources = sourceGroups.get(key) || [];
      var canonical = sources[0];
      if (!canonical || key.split(':')[1].length < 5) return;
      if (new Set(sources.map(function (film) { return film.url; })).size !== 1) return;

      var variants = new Set(sources.map(function (film) {
        return rawTitleKey(film.title, film.year);
      }).concat(references.map(function (entry) {
        return rawTitleKey(entry.title, canonical.year);
      })));
      if (variants.size < 2) return;

      var local = references.map(function (entry) { return entry.row; });
      if (local.some(function (row) {
        return [row.sacnilkUrl, row.sourceUrl].some(function (url) {
          return url && url !== canonical.url;
        });
      })) return;

      var dates = new Set(sources.concat(local).map(function (row) {
        return row.release;
      }).filter(function (date) { return /^\d{4}-\d{2}-\d{2}$/.test(date || ''); }));

      var languages = new Set(sources.concat(local).map(function (row) {
        return String(row.language || row.l || row.lang || '').trim().toLowerCase();
      }).filter(function (lang) { return lang && lang !== '—'; }));

      if (dates.size > 1 || languages.size > 1) return;

      var canonicalKey = rawTitleKey(canonical.title, canonical.year);
      variants.forEach(function (variant) { verifiedPartOne.set(variant, canonical); });
      verifiedPartOneIds.add(canonicalKey);

      var candidates = references.filter(function (entry) { return entry.master; });
      if (!candidates.length) return;

      var preferred = candidates.find(function (entry) {
        return rawTitleKey(entry.title, canonical.year) === canonicalKey;
      }) || candidates[0];
      var master = preferred.row;

      candidates.forEach(function (entry) {
        var other = entry.row;
        if (other === master) return;

        Object.keys(other).forEach(function (field) {
          if (master[field] == null) master[field] = other[field];
        });
        master.actors = Array.from(new Set([].concat(master.actors || [], other.actors || [])));
        removed.add(other);
      });

      master.n = canonical.title;
      master.sourceUrl = canonical.url;
    });

    for (var index = masters.length - 1; index >= 0; index--) {
      if (removed.has(masters[index])) masters.splice(index, 1);
    }
  }

  function group(map, key, value) {
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(value);
  }

  function validMoney(value) {
    return Number.isFinite(value) && value >= 0;
  }

  function firstWeekend(days, release) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(release || '')) return null;
    var date = Date.parse(release + 'T00:00:00Z');
    if (!Number.isFinite(date)) return null;
    var weekday = new Date(date).getUTCDay();
      var offset = weekday === 0 || weekday === 6 ? 0 : 5 - weekday;
    var count = weekday === 0 ? 1 : weekday === 6 ? 2 : 3;
    var total = 0;
    for (var i = offset; i < offset + count; i++) {
      var day = new Date(date + i * 86400000).toISOString().slice(0, 10);
      var matches = days.filter(function (row) { return row && row.date === day; });
      if (matches.length !== 1 || matches[0].day !== i + 1 || !validMoney(matches[0].indiaNet)) return null;
      total += matches[0].indiaNet;
    }
    return Math.round(total * 100) / 100;
  }

  function build(masters, pages, inputs, overrides) {
    var sources = new Map();
    var reports = [];
    var data = inputs || {};
    [
      ['snapshot', data.snapshot], ['tracker', data.tracker],
      ['discovery', data.discovery], ['history', data.history]
    ].forEach(function (input) {
      var kind = input[0];
      var doc = input[1];
      var seen = new Set();
      if (!doc || !Array.isArray(doc.films)) return;
      doc.films.forEach(function (film) {
        if (!film || !movieUrl.test(film.url || '') || !film.title || !Number.isInteger(film.year)) return;
        var key = identity(film.title, film.year);
        if (!sources.has(film.url)) sources.set(film.url, { key: key, row: film, fields: {} });
        var source = sources.get(film.url);
        if (seen.has(film.url) || source.key !== key ||
            (source.release && film.release && source.release !== film.release)) source.conflict = true;
        seen.add(film.url);
        if (film.release) source.release = film.release;
        if (film.language && film.language !== '—') source.language = film.language;
                if (kind === 'history') source.history = film;
        var time = Date.parse((kind === 'tracker' ? doc.snapshotUpdatedAt
          : (kind === 'discovery' || kind === 'history') ? film.fetchedAt || doc.updatedAt : doc.updatedAt) || '');
        if (!Number.isFinite(time)) return;

        // The historical collector records a separately verified completed
        // India-net total only for runs whose latest day is at least 60 days old.
        var fields = kind === 'history'
          ? ['indiaNet', 'budget', 'worldwideGross']
          : ['indiaNet', 'worldwideGross', 'overseasGross', 'budget'];

        if (kind === 'history' && film.worldwideGrossSource !== film.url) {
          fields = fields.filter(function (field) {
            return field !== 'worldwideGross';
          });
        }
        fields.forEach(function (field) {
          var amount = kind === 'history' && field === 'indiaNet'
            ? film.completedIndiaNet : film[field];
          if (!validMoney(amount) || (/^(budget|overseasGross)$/.test(field) &&
              (amount <= 0 || film[field + 'Source'] !== film.url))) return;
          var old = source.fields[field];
          if (!old || time > old.time) source.fields[field] = { value: amount, time: time, url: film.url };
          else if (time === old.time && old.value !== amount) {
            source.fields[field] = { value: null, time: time, url: film.url };
          }
        });
      });
    });

    var sourceKeys = new Map();
    sources.forEach(function (source, url) {
      group(sourceKeys, source.key, url);
      if (source.conflict) reports.push('Conflicting source identity for ' + source.row.title);
    });
    var daily = new Map((data.daily || []).map(function (entry) {
      return [entry.film.url, entry.film];
    }));
    var groups = new Map();
    var byObject = new WeakMap();
    var records = new Map();
    var byTitle = new Map();
    var byId = new Map();
    var manual = overrides && overrides.films || {};

    masters.forEach(function (row) { if (row && row.n) group(groups, identity(row.n, row.y), { master: row }); });
    Array.from(new Set(pages)).forEach(function (row) {
      if (row && row.title) group(groups, identity(row.title, row.year), { page: row });
    });

    function create(key, master, page, suffix) {
      var row = master || page;
      var title = row.n || row.title;
      var year = Number(row.y || row.year);
      var urls = Array.from(new Set([master, page].filter(Boolean).flatMap(function (item) {
        return [item.sacnilkUrl, item.sourceUrl].filter(function (url) { return movieUrl.test(url || ''); });
      })));
      var possible = sourceKeys.get(key) || [];
      var url = urls.length === 1 ? urls[0] : !urls.length && !suffix && possible.length === 1 ? possible[0] : null;
      var feed = url && sources.get(url);
      if (urls.length > 1 || (!url && possible.length > 1) ||
          (feed && (feed.conflict || feed.key !== key ||
            (page && /^\d{4}-\d{2}-\d{2}$/.test(page.release || '') && feed.release && page.release !== feed.release)))) {
        reports.push('Unresolved source match for ' + title + ' (' + year + ')');
        feed = null;
        url = null;
      }

      // Title IDs for records without a verified URL keep the existing archive accessible.
      var id = url ? 'sacnilk:' + url.split('/').pop() + ':' + year : 'title:' + key;
      if (suffix) id += ':' + suffix;
      var change = manual[id] || {};
      var details = change.details || {};
      var corrections = change.collections || {};
      var fields = feed && feed.fields || {};
      var actuals = page && page.prediction && page.prediction.actuals || {};
      var dated = feed && (daily.get(url) || feed.history);
      var release = details.release || (page && page.release) || (feed && feed.release) || (master && master.release) || null;

      function choose(field, options) {
        var value = [corrections[field]].concat(options).find(validMoney);
        return value === undefined ? null : value;
      }

      var indiaNet = choose('indiaNet', [fields.indiaNet?.value, master?.india, page?.india, actuals.running_total]);
      var worldwideGross = choose('worldwideGross', [
        fields.worldwideGross?.value, master?.ww, page?.ww, actuals.running_ww
      ]);
      if (worldwideGross !== null && indiaNet !== null && worldwideGross < indiaNet) {
        reports.push('Worldwide gross below India net for ' + title + ' (' + year + ')');
        worldwideGross = null;
      }

      var record = {
        id: id, title: details.title || title, year: year, release: release, sourceUrl: url,
        language: details.language || [master?.l, page?.lang, feed?.language].find(function (x) { return x && x !== '—'; }) || null,
        director: details.director || [page?.director, master?.director].find(function (x) { return x && x !== '—'; }) || null,
        cast: Array.isArray(details.cast) ? details.cast :
          Array.isArray(page?.cast) && page.cast.length ? page.cast :
          (master?.actors || []).map(function (name) { return { name: name }; }),
        synopsis: details.synopsis || page?.synopsis || null,
        indiaNet: indiaNet, worldwideGross: worldwideGross,
        overseasGross: choose('overseasGross', [fields.overseasGross?.value, page?.overseasGross]),
        openingWeekend: choose('openingWeekend', [
          firstWeekend(dated?.days || [], release), master?.ow, page?.ow, actuals.ow
        ]),
        budget: choose('budget', [master?.budget, page?.budget, fields.budget?.value]),
        footfalls: choose('footfalls', [master?.ff, page?.ff]),
        dailyIndiaNet: dated?.days || [], daily: page?.daily || [],
        worldwideCumulative: page?.wwCum || [],
        master: master, page: page, sources: fields, manual: change
      };
      records.set(id, record);
      if (!suffix) byTitle.set(key, record);
      byId.set(id, record);
      if (master) byObject.set(master, record);
      if (page) byObject.set(page, record);
    }

    groups.forEach(function (entries, key) {
      var master = entries.filter(function (row) { return row.master; });
           var page = entries.filter(function (row) { return row.page; });

      if (page.length > 1 && verifiedPartOneIds.has(key)) {
        page = [page.find(function (entry) { return !entry.page.autoGenerated; }) || page[0]];
      }

      var left = master[0]?.master;
      var right = page[0]?.page;
      var a = String(left?.l || '').toLowerCase();
      var b = String(right?.lang || '').toLowerCase();
      var links = new Set([left, right].filter(Boolean).flatMap(function (row) {
        return [row.sacnilkUrl, row.sourceUrl].filter(function (url) { return movieUrl.test(url || ''); });
      }));
      if (master.length <= 1 && page.length <= 1 && links.size <= 1 &&
          (!a || !b || a === '—' || b === '—' || a === b)) {
        create(key, left, right);
      } else {
        reports.push('Multiple local records for ' + (left?.n || right?.title));
        entries.forEach(function (entry, index) {
          create(key, entry.master, entry.page, entry.page?.key || String(index + 1));
        });
      }
    });

    return {
      records: records, reports: reports, byObject: byObject, byId: byId,
      find: function (title, year) { return byTitle.get(identity(title, year)) || null; }
    };
  }

  function apply(catalog) {
    catalog.records.forEach(function (record) {
      [record.master, record.page].filter(Boolean).forEach(function (row) {
        row.india = record.indiaNet;
        row.ww = record.worldwideGross;
        row.ow = record.openingWeekend;
        row.ff = record.footfalls;
        row.budget = record.budget;
        if (record.sourceUrl && !row.sourceUrl) row.sourceUrl = record.sourceUrl;
        if (row === record.page) {
          row.director = record.director || row.director;
          if (record.manual.details?.release) row.release = record.release;
          if (record.language) row.lang = record.language;
          row.cast = record.cast;
          row.overseasGross = record.overseasGross;
          if (record.synopsis) row.synopsis = record.synopsis;
          var actual = row.prediction?.actuals;
          if (actual) {
            actual.running_total = record.indiaNet;
            actual.running_ww = record.worldwideGross;
            actual.ow = record.openingWeekend;
          }
              } else {
          if (record.language) row.l = record.language;
          if (record.director) row.director = record.director;

          var creditedNames = record.cast.map(function (credit) {
            return typeof credit === 'string' ? credit : credit?.name;
          }).filter(Boolean);

          row.actors = Array.from(new Set((row.actors || []).concat(creditedNames)));
        }
      });
    });
  }

    function mergeMasterDuplicates(masters) {
    var groups = new Map();

    masters.forEach(function (film) {
      var key = film?.n && Number.isInteger(Number(film.y))
        ? identity(film.n, film.y)
        : film;
      group(groups, key, film);
    });

    function known(value) {
      return value != null &&
        !['', '—', 'tba', 'tbd', 'unknown'].includes(String(value).trim().toLowerCase());
    }

    function urls(film) {
      return [film.sourceUrl, film.sacnilkUrl].filter(function (url) {
        return movieUrl.test(url || '');
      });
    }

    function score(film) {
      return (urls(film).length ? 100 : 0) +
        ['director', 'studio', 'india', 'ww', 'ow', 'budget', 'ff']
          .filter(function (key) { return known(film[key]); }).length +
        Math.min(10, film.actors?.length || 0);
    }

    return Array.from(groups.values()).flatMap(function (rows) {
      if (rows.length < 2 || !rows[0]?.n) return rows;

      var languages = new Set(rows.map(function (row) {
        return String(row.l || '').trim().toLowerCase();
      }).filter(known));
      var sources = new Set(rows.flatMap(urls));
      var dates = new Set(rows.map(function (row) {
        return row.release;
      }).filter(known));
      var tmdb = new Set(rows.map(function (row) {
        return row.tmdbId;
      }).filter(Number.isInteger));

      var sameSource = sources.size === 1 && rows.every(function (row) {
        return urls(row).length > 0;
      });

      if (sources.size > 1 || dates.size > 1 || tmdb.size > 1 ||
          languages.size > 1 || (!sameSource && !rows.every(function (row) {
            return known(row.l);
          }))) return rows;

      var ranked = rows.slice().sort(function (a, b) { return score(b) - score(a); });
      var primary = ranked[0];
      ranked.slice(1).forEach(function (row) {
        Object.keys(row).forEach(function (key) {
          if (!known(primary[key]) && known(row[key])) primary[key] = row[key];
        });
        primary.actors = Array.from(new Set((primary.actors || []).concat(row.actors || [])));
      });

      return [primary];
    });
  }

  window.FilmCatalog = {
    mergeMasterDuplicates: mergeMasterDuplicates,
    identity: identity,
    build: build,
    apply: apply,
    reconcilePartOne: reconcilePartOne,
    partOneTitle: partOneTitle,
    current: null
  };
})();
