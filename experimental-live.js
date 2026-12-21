(function () {
  'use strict';

  var aliases = {
    '2026:ramayana': 'ramayanapart1',
    '2026:dhurandhar2therevenge': 'dhurandhar2',
    '2026:drishyam3theconclusion': 'drishyamtheconclusion',
    '2026:bhoothbangla': 'bhootbhangla',
    '2025:kantaraalegendchapter1': 'kantarachapter1',
    '2025:mahavatarnarsimha': 'mahavtarnarsimha'
  };

  function id(title, year) {
    var name = String(title || '')
      .normalize('NFKD')
      .toLowerCase()
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]/g, '');

    return year + ':' + (aliases[year + ':' + name] || name);
  }

  function safe(value) {
    return String(value).replace(/[&<>"']/g, function (character) {
      return {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
      }[character];
    });
  }

  function fetchJson(path) {
    return fetch(path, { cache: 'no-cache' }).then(function (response) {
      if (!response.ok) throw new Error(path);
      return response.json();
    });
  }

  function validRows(film) {
    if (!film || !Array.isArray(film.days)) return null;

    if (film.days.some(function (row) {
      return !row || typeof row !== 'object';
    })) return null;

    var days = film.days.slice().sort(function (a, b) {
      return a.day - b.day;
    });

    if (days.length < 7) return null;

    var first = Date.parse(days[0].date + 'T00:00:00Z');

    if (!Number.isFinite(first)) return null;

    for (var i = 0; i < days.length; i++) {
      var day = days[i];

      if (
        !day ||
        day.day !== i + 1 ||
        !Number.isFinite(day.indiaNet) ||
        day.indiaNet < 0 ||
        day.date !== new Date(
          first + i * 86400000
        ).toISOString().slice(0, 10)
      ) {
        return null;
      }
    }

    return days;
  }

  function median(values) {
    var sorted = values.slice().sort(function (a, b) {
      return a - b;
    });

    var middle = Math.floor(sorted.length / 2);

    return sorted.length % 2
      ? sorted[middle]
      : (sorted[middle - 1] + sorted[middle]) / 2;
  }

  function sum(days) {
    return days.reduce(function (total, day) {
      return total + day.indiaNet;
    }, 0);
  }

   function recentRun(targetRows, peerRows, targetTotal, peerTotal) {
    var targetDay = targetRows[targetRows.length - 1];
    var peerDay = peerRows[peerRows.length - 1];
    var sameWeekday = new Date(targetDay.date).getUTCDay() ===
      new Date(peerDay.date).getUTCDay();
    var windows = sameWeekday ? [7, 3, 1] : [7];
    var weights = sameWeekday ? [3, 2, 1] : [3];
    var logPace = 0;
    var distance = 0;
    var totalWeight = 0;

    windows.forEach(function (days, index) {
      if (targetRows.length <= days || peerRows.length <= days) {
        return;
      }

      var targetRecent = sum(targetRows.slice(-days));
      var peerRecent = sum(peerRows.slice(-days));
      var targetShare = (targetRecent + targetTotal * 0.005) / targetTotal;
      var peerShare = (peerRecent + peerTotal * 0.005) / peerTotal;
      var difference = Math.log(targetShare / peerShare);
      var weight = weights[index];

      distance += weight * Math.abs(difference);
      logPace += weight * difference;
      totalWeight += weight;
    });

    var relativePace = totalWeight ? Math.exp(logPace / totalWeight) : 1;

    return {
      distance: totalWeight ? distance / totalWeight : 0,
      scale: (targetTotal / peerTotal) *
        (0.35 + 0.65 * Math.min(2, Math.max(0.2, relativePace)))
    };
  }

  function money(value) {
    return '₹' + value.toLocaleString('en-IN', {
      maximumFractionDigits: 2
    }) + ' Cr';
  }

          function optionalForecastData(path) {
        return Promise.race([
          (path === 'data/reception.json'
            ? window.iboReadSharedJSON(path)
            : fetchJson(path)).catch(function () {
            return null;
          }),
          new Promise(function (resolve) {
            setTimeout(function () {
              resolve(null);
            }, 4000);
          })
        ]);
      }

    window.liveForecastReady = Promise.all([
    window.loadDailyFeeds(),
    window.iboReadSharedJSON('data/historical.json'),
    fetchJson('data/historical_totals.json'),
    fetchJson('data/sacnilk.json'),
    optionalForecastData('data/film_genres.json'),
    optionalForecastData('data/forecast_holidays.json'),
    optionalForecastData('data/reception.json')
  ])
    .then(function (results) {
      var liveFeeds = results[0];

      var documents = [
        liveFeeds[0],
        liveFeeds[1],
        results[1],
        results[2],
        results[3]
      ];
      if (typeof FILM_PAGES === 'undefined') return;
var genreFeed = results[4];
var holidayFeed = results[5];
var receptionFeed = results[6];

      function receptionAt(film, cutoffDate) {
        if (!receptionFeed || receptionFeed.source !== 'TMDB' ||
            !Array.isArray(receptionFeed.films)) {
          return null;
        }

        var matches = receptionFeed.films.filter(function (record) {
          return record && record.url === film.url && record.year === film.year;
        });
        if (matches.length !== 1 || !Array.isArray(matches[0].observations)) {
          return null;
        }

        var latest = null;
        matches[0].observations.forEach(function (item) {
          if (!item || !Number.isFinite(item.score) ||
              item.score <= 0 || item.score > 10 ||
              !Number.isInteger(item.voteCount) || item.voteCount < 10 ||
              typeof item.collectedAt !== 'string' ||
              !Number.isFinite(Date.parse(item.collectedAt)) ||
              item.collectedAt.slice(0, 10) > cutoffDate) {
            return;
          }
          if (!latest || item.collectedAt > latest.collectedAt) {
            latest = item;
          }
        });

        return latest;
      }

      function filmGenres(film) {
        if (
          !genreFeed ||
          genreFeed.source !== 'TMDB' ||
          !Array.isArray(genreFeed.films) ||
          !film
        ) {
          return null;
        }

        var records = genreFeed.films.filter(function (record) {
          return (
            record &&
            record.url === film.url &&
            record.year === film.year
          );
        });

        if (
          records.length !== 1 ||
          !Array.isArray(records[0].genres)
        ) {
          return null;
        }

        var values = records[0].genres
          .filter(function (value) {
            return typeof value === 'string' && value.trim();
          })
          .map(function (value) {
            return value.trim().toLowerCase();
          });

        return values.length
          ? Array.from(new Set(values)).sort()
          : null;
      }

      function holidayTags(data, days, language) {
        if (
          !holidayFeed ||
          holidayFeed.source !== 'python-holidays' ||
          !Array.isArray(holidayFeed.years) ||
          !holidayFeed.languages ||
          !holidayFeed.languages[language] ||
          !data
        ) {
          return null;
        }

        var calendar = holidayFeed.languages[language];
        var tags = [];

        for (var i = 0; i < days; i++) {
          var date = new Date(
            data.first + i * 86400000
          );

          if (
            holidayFeed.years.indexOf(
              date.getUTCFullYear()
            ) === -1
          ) {
            return null;
          }

          var entries = calendar[
            date.toISOString().slice(0, 10)
          ];

          if (entries == null) continue;

          if (
            !Array.isArray(entries) ||
            entries.some(function (value) {
              return typeof value !== 'string';
            })
          ) {
            return null;
          }

          tags = tags.concat(entries);
        }

        return Array.from(new Set(tags)).sort();
      }


      var pages = [];
      var languages = {};

      function refreshPages() {
        pages = Object.keys(FILM_PAGES)
          .map(function (key) {
            return FILM_PAGES[key];
          })
          .filter(function (page, index, all) {
            return page &&
              page.key &&
              page.title &&
              all.indexOf(page) === index;
          });

        languages = {};

        pages.forEach(function (page) {
          var key = id(page.title, page.year);
          var language = String(page.lang || '').toLowerCase();

          if (
            !/^(hindi|tamil|telugu|malayalam|kannada)$/.test(language)
          ) {
            return;
          }

          if (!languages[key]) languages[key] = new Set();
          languages[key].add(language);
        });
      }

            var targets = window.resolveDailyFeeds(
        liveFeeds[0],
        liveFeeds[1]
      ).map(function (record) {
        return record.film;
      });
      var totals = {};

      (documents[3].films || [])
        .concat(documents[4].films || [])
        .forEach(function (film) {
          if (
            !film ||
            !film.url ||
            !Number.isFinite(film.indiaNet) ||
            film.indiaNet <= 0
          ) {
            return;
          }

          var key = film.url + '|' + film.year;

          if (!totals[key]) totals[key] = [];
          totals[key].push(film.indiaNet);
        });

           function referenceFor(film, asOf, lastReported) {
        var listed = totals[film.url + '|' + film.year];
        if (listed) return listed;

        if (
          Number.isFinite(film.completedIndiaNet) &&
          film.completedIndiaNet > 0 &&
          lastReported + 60 * 86400000 <= asOf
        ) {
          return [film.completedIndiaNet];
        }

        return null;
      }

      var industries = {};

      (documents[3].films || [])
        .concat(documents[3].industryFilms || [])
        .forEach(function (film) {
          if (
            film &&
                        (
              film.industry === 'Malayalam' ||
              film.industry === 'Kannada' ||
              film.industry === 'Tamil' ||
              film.industry === 'Telugu' ||
              film.industry === 'Hindi'
            )
          ) {
            var key = film.url + '|' + film.year;

            if (!industries[key]) industries[key] = new Set();
            industries[key].add(film.industry.toLowerCase());
          }
        });

      function languageFor(film) {
        var values = new Set(languages[id(film.title, film.year)] || []);
        var reported = String(film.language || '').toLowerCase();

        if (
          /^(hindi|tamil|telugu|malayalam|kannada)$/.test(reported)
        ) {
          values.add(reported);
        }

        var industry = industries[film.url + '|' + film.year];

        if (industry) {
          industry.forEach(function (item) {
            values.add(item);
          });
        }

        return values.size === 1 ? Array.from(values)[0] : null;
      }

      function targetFor(page) {
        var explicit = page.sacnilkUrl || page.sourceUrl;

        var matches = targets.filter(function (film) {
          return film.year === page.year && (
            explicit
              ? film.url === explicit
              : id(film.title, film.year) === id(page.title, page.year)
          );
        });

        if (matches.length !== 1) return null;

        if (
          !explicit &&
          pages.filter(function (other) {
            return other.year === page.year &&
              id(other.title, other.year) === id(page.title, page.year);
          }).length !== 1
        ) {
          return null;
        }

        return matches[0];
      }
            // Experimental calendar-aligned forecast.
      // The existing forecast remains the fallback.
      function stagedForecast(page) {
        function series(film, allowLaterGaps) {
          if (
            !film ||
            !Array.isArray(film.days) ||
            !film.days.length ||
            film.days.some(function (row) {
              return !row || typeof row !== 'object';
            })
          ) {
            return null;
          }

          var rows = film.days.slice().sort(function (a, b) {
            return a.day - b.day;
          });

          if (
            rows[0].day !== 1 ||
            !/^\d{4}-\d{2}-\d{2}$/.test(rows[0].date || '')
          ) {
            return null;
          }

          var first = Date.parse(
            rows[0].date + 'T00:00:00Z'
          );

          if (!Number.isFinite(first)) return null;

          for (var i = 0; i < rows.length; i++) {
            var row = rows[i];

            var expected = new Date(
              first + (row.day - 1) * 86400000
            ).toISOString().slice(0, 10);

            if (
              !Number.isInteger(row.day) ||
              row.day < 1 ||
              (i > 0 && row.day <= rows[i - 1].day) ||
              (!allowLaterGaps && row.day !== i + 1) ||
              !Number.isFinite(row.indiaNet) ||
              row.indiaNet < 0 ||
              row.date !== expected
            ) {
              return null;
            }
          }

          return {
            rows: rows,
            first: first,
            weekday: new Date(first).getUTCDay()
          };
        }

        function bounds(data) {
          // JavaScript weekdays: Sunday = 0, Friday = 5.
          var offset = (5 - data.weekday + 7) % 7;

          return {
            first: offset + 3,
            week: Math.max(7, offset + 3),
            second: offset + 10,
            offset: offset
          };
        }

        function total(rows, start, end) {
          return rows.slice(start, end).reduce(function (sum, row) {
            return sum + row.indiaNet;
          }, 0);
        }

        var film = targetFor(page);
        var data = series(film);

        if (!data) return null;

        var n = data.rows.length;
        var b = bounds(data);

              if (n < b.first) return null;

        var stage = n >= b.second
          ? 'second'
          : n >= b.week
            ? 'week'
            : 'first';

        var stageDay = b[stage];
        var lastDate = data.rows[n - 1].date;
        var stageDate = data.rows[stageDay - 1].date;

        var asOf = Date.parse(
          stageDate + 'T00:00:00Z'
        );

        var today = Date.parse(
          new Date().toISOString().slice(0, 10) +
          'T00:00:00Z'
        );

        var lastTime = Date.parse(
          lastDate + 'T00:00:00Z'
        );

        if (
          today - lastTime > 14 * 86400000 ||
          lastTime - today > 86400000
        ) {
          return null;
        }

        var language = languageFor(film);

        var opening = total(
          data.rows,
          b.offset,
          b.offset + 3
        );

        var stageTotal = total(data.rows, 0, stageDay);
               var latestTotal = total(data.rows, 0, n);

        if (
          !language ||
          opening <= 0 ||
          stageTotal <= 0 ||
          data.rows[0].indiaNet <= 0
        ) {
          return null;
        }
        var targetGenres = filmGenres(film);

        var targetHolidays = holidayTags(
          data,
          stageDay,
          language
        );

        var candidates = [];

        (documents[2].films || []).forEach(function (other) {
          if (
            !other ||
            other.url === film.url ||
            other.year < 2021 ||
            languageFor(other) !== language
          ) {
            return;
          }

          // A historical film may have gaps after the stage
          // being compared, but not within that stage.
          var peer = series(other, true);

          if (!peer) return;

          var pb = bounds(peer);
                    var peerDay = pb[stage];
          var peerThroughDay = peerDay + n - stageDay;

          if (
            peer.rows.length < peerThroughDay ||
            peer.rows[peerThroughDay - 1].day !== peerThroughDay ||
            peer.rows[0].indiaNet <= 0
          ) {
            return;
          }

          var peerOpening = total(
            peer.rows,
            pb.offset,
            pb.offset + 3
          );

          var peerStage = total(
            peer.rows,
            0,
            peerDay
          );

                    var peerToDate = total(peer.rows, 0, peerThroughDay);

          var lastPeer = Date.parse(
            peer.rows[peer.rows.length - 1].date +
            'T00:00:00Z'
          );

                  var refs = referenceFor(other, asOf, lastPeer);

          if (
            !Number.isFinite(lastPeer) ||
            lastPeer + 30 * 86400000 > asOf ||
            !refs ||
            refs.length !== 1 ||
            peerOpening <= 0 ||
            peerStage <= 0 ||
                       refs[0] < peerToDate
          ) {
            return;
          }

                    // Skip films much larger or smaller than this one.
          if (
            peerOpening / opening > 5 ||
            peerOpening / opening < 1 / 5
          ) {
            return;
          }

          var distance = Math.abs(
            Math.log(peerOpening / opening)
          );

          if (stage !== 'first') {
            if (
              data.rows[6].indiaNet <= 0 ||
              peer.rows[6].indiaNet <= 0
            ) {
              return;
            }

            var hold =
              data.rows[6].indiaNet /
              data.rows[0].indiaNet;

            var peerHold =
              peer.rows[6].indiaNet /
              peer.rows[0].indiaNet;

            distance += Math.abs(
              Math.log(peerHold / hold)
            );
          }

          if (stage === 'second') {
            var second = total(
              data.rows,
              b.offset + 7,
              b.offset + 10
            );

            var peerSecond = total(
              peer.rows,
              pb.offset + 7,
              pb.offset + 10
            );

            if (second <= 0 || peerSecond <= 0) {
              return;
            }

            distance += Math.abs(
              Math.log(
                (peerSecond / peerOpening) /
                (second / opening)
              )
            );
          }
                    var peerGenres = filmGenres(other);

          var peerHolidays = holidayTags(
            peer,
            peerDay,
            language
          );

                    // Genre and holiday matching stays off until tested.
          // Turn on by setting window.EXPERIMENTAL_FORECAST_FACTORS = true.
          var useFactors = window.EXPERIMENTAL_FORECAST_FACTORS === true;

          var genresChecked = useFactors && !!(
            targetGenres && peerGenres
          );

          var holidaysChecked = useFactors && (
            targetHolidays !== null &&
            peerHolidays !== null
          );
          if (
            genresChecked &&
            !targetGenres.some(function (genre) {
              return peerGenres.indexOf(genre) !== -1;
            })
          ) {
            distance += 0.1;
          }

          if (
            holidaysChecked &&
            targetHolidays.join('|') !==
              peerHolidays.join('|')
          ) {
            distance += 0.1;
          }


          // Same-weekday releases get a small preference,
          // but releases on other weekdays remain eligible.
          if (peer.weekday !== data.weekday) {
            distance += 0.1;
          }

          var weekdays = [
            'Sun', 'Mon', 'Tue', 'Wed',
            'Thu', 'Fri', 'Sat'
          ];

                            var recent = recentRun(
            data.rows,
            peer.rows.slice(0, peerThroughDay),
            latestTotal,
            peerToDate
          );
          distance += 1.5 * recent.distance;

          candidates.push({
            title: other.title,
            year: other.year,
            weekday: weekdays[peer.weekday],
            genresChecked: genresChecked,
            holidaysChecked: holidaysChecked,
            firstWeekend: peerOpening,
                                            estimate: latestTotal + (refs[0] - peerToDate) * recent.scale,
            distance: distance
          });
        });

        candidates.sort(function (a, b) {
          return (
            a.distance - b.distance ||
            String(a.title).localeCompare(String(b.title))
          );
        });

        candidates = candidates.slice(0, 5);

        if (candidates.length < 3) return null;

        var estimates = candidates.map(function (candidate) {
          return candidate.estimate;
        });

        var stageLabel = stage === 'first'
          ? 'First full Friday–Sunday'
          : stage === 'week'
            ? 'First week'
            : 'Second full Friday–Sunday';

        return {
          method: 'staged',
          stage: stageLabel,
          stageDate: stageDate,
          day: n,
          date: lastDate,
          banked: latestTotal,
          opening: opening,
          genreChecks: candidates.filter(function (candidate) {
            return candidate.genresChecked;
          }).length,

          holidayChecks: candidates.filter(function (candidate) {
            return candidate.holidaysChecked;
          }).length,
          reception: receptionAt(film, stageDate),
          low: Math.min.apply(null, estimates),
          middle: median(estimates),
          high: Math.max.apply(null, estimates),
          peers: candidates
        };
      }

      function forecast(page) {
        var film = targetFor(page);
        var days = validRows(film);

        if (!days) return null;

        var lastDate = days[days.length - 1].date;
        var asOf = Date.parse(lastDate + 'T00:00:00Z');

        var today = Date.parse(
          new Date().toISOString().slice(0, 10) + 'T00:00:00Z'
        );

        // Only show the forecast for recently reported films.
        if (
          today - asOf > 14 * 86400000 ||
          asOf - today > 86400000
        ) {
          return null;
        }

        var language = languageFor(film);
        var firstWeek = sum(days.slice(0, 7));
        var banked = sum(days);

        if (!language || firstWeek <= 0 || days[0].indiaNet <= 0) {
          return null;
        }

        var hold = days[6].indiaNet / days[0].indiaNet;
        var peers = [];

        (documents[2].films || []).forEach(function (other) {
          if (
            !other ||
            other.url === film.url ||
            other.year < 2021 ||
            languageFor(other) !== language ||
            !Array.isArray(other.days) ||
            other.days.some(function (row) {
              return !row || typeof row !== 'object';
            })
          ) {
            return;
          }

          var sorted = other.days.slice().sort(function (a, b) {
            return a.day - b.day;
          });

          // Require comparable daily data through the same release day.
          var throughDay = validRows({
            days: sorted.slice(0, days.length)
          });

          if (
            !throughDay ||
            throughDay.length !== days.length ||
            throughDay[0].indiaNet <= 0
          ) {
            return;
          }

          var firstSeven = throughDay.slice(0, 7);
          var comparableTotal = sum(throughDay);
          var comparableWeek = sum(firstSeven);

          var comparableHold =
            firstSeven[6].indiaNet / firstSeven[0].indiaNet;

          var last = sorted[sorted.length - 1];
          var comparableLastDate = Date.parse(
            (last && last.date) + 'T00:00:00Z'
          );

                 var reference = referenceFor(other, asOf, comparableLastDate);

          if (
            !Number.isFinite(comparableLastDate) ||
            comparableLastDate + 30 * 86400000 > asOf ||
            !reference ||
            reference.length !== 1 ||
            comparableWeek <= 0 ||
            comparableTotal <= 0 ||
            comparableHold <= 0 ||
            reference[0] < comparableTotal ||
            hold <= 0
          ) {
            return;
          }

                   // Skip films much larger or smaller than this one.
          if (
            comparableWeek / firstWeek > 5 ||
            comparableWeek / firstWeek < 1 / 5
          ) {
            return;
          }

                    var recent = recentRun(days, throughDay, banked, comparableTotal);
          var estimate = banked +
            (reference[0] - comparableTotal) * recent.scale;

          var distance =
            Math.abs(Math.log(comparableWeek / firstWeek)) +
            Math.abs(Math.log(comparableHold / hold)) +
            1.5 * recent.distance;

          peers.push({
            title: other.title,
            year: other.year,
            estimate: estimate,
            firstWeek: comparableWeek,
            daySevenHold: comparableHold,
            distance: distance
          });
        });

        peers.sort(function (a, b) {
          return a.distance - b.distance;
        });

        peers = peers.slice(0, 3);

        if (peers.length < 3) return null;

        var estimates = peers.map(function (peer) {
          return peer.estimate;
        });

        return {
          day: days.length,
          date: lastDate,
          banked: banked,
          firstWeek: firstWeek,
          daySevenHold: hold,
          low: Math.min.apply(null, estimates),
          middle: median(estimates),
          high: Math.max.apply(null, estimates),
          peers: peers
        };
      }
            window.getLiveForecastRecords = function () {
        refreshPages();

        return pages.map(function (page) {
          var film = targetFor(page);
          if (!film) return null;

          var result = stagedForecast(page) || forecast(page);
          if (!result) return null;

          return {
            kind: 'live',
            filmKey: film.url + '|' + film.year,
            title: page.title,
            language: languageFor(film),
            stage: result.stage || 'Daily-data fallback',
            stageDate: result.stageDate || result.date,
            lastReportedDate: result.date,
            lastReportedDay: result.day,
            banked: result.banked,
            low: result.low,
            mid: result.middle,
            high: result.high,
            comparisons: result.peers.map(function (peer) {
              return peer.title + ' (' + peer.year + ')';
            })
          };
        }).filter(Boolean);
      };

      function mountForecast(root, panel, hasEstimate) {
        var legacy = root.querySelector('[data-film-forecast-legacy]');
        if (legacy) {
          if (hasEstimate) legacy.replaceWith(panel);
          return;
        }

        var body = root.querySelector('[data-film-forecast-body]');
        if (body) body.prepend(panel);
      }

      function render() {
        refreshPages();

        pages.forEach(function (page) {
          var node = document.getElementById('page-film-' + page.key);

          if (
            !node ||
            node.querySelector('[data-experimental-live-forecast]')
          ) {
            return;
          }

                    var result = stagedForecast(page) || forecast(page);

          if (!result) {
            var source = targetFor(page);

            if (
              !source ||
              !Array.isArray(source.days) ||
              !source.days.length
            ) {
              return;
            }

            var lastDay = source.days.filter(function (day) {
              return day && typeof day === 'object';
            }).sort(function (a, b) {
              return a.day - b.day;
            }).pop();

            var lastTime = Date.parse(
              (lastDay && lastDay.date) + 'T00:00:00Z'
            );

            var today = Date.parse(
              new Date().toISOString().slice(0, 10) + 'T00:00:00Z'
            );

            if (
              !Number.isFinite(lastTime) ||
              today - lastTime > 14 * 86400000 ||
              lastTime - today > 86400000
            ) {
              return;
            }

            var notice = document.createElement('section');

            notice.setAttribute(
              'data-experimental-live-forecast',
              ''
            );

            notice.style.cssText =
              'grid-column:1/-1;padding:1rem 1.25rem;' +
              'border:1px solid var(--border);border-radius:12px;' +
              'background:var(--bg3);color:var(--text);font-family:inherit';

                       var ordered = source.days.filter(function (day) {
              return day && typeof day === 'object';
            }).sort(function (a, b) {
              return a.day - b.day;
            });

            var startTime = Date.parse(
              ordered[0].date + 'T00:00:00Z'
            );

            var needed = Number.isFinite(startTime)
              ? ((5 - new Date(startTime).getUTCDay() + 7) % 7) + 3
              : 3;

            var reason = !languageFor(source)
              ? 'the language is not confirmed as Hindi, Tamil, ' +
                'Telugu, Malayalam or Kannada.'
              : ordered.length < needed
                ? 'the first full Friday–Sunday is not reported yet.'
                : 'fewer than three earlier same-language films ' +
                  'have a similar size and complete daily data ' +
                  'through day ' + ordered.length + '.';

            notice.textContent =
              'Experimental live forecast unavailable: ' + reason;

            mountForecast(node, notice, false);
            return;
          }

          var box = document.createElement('section');
          box.setAttribute('data-experimental-live-forecast', '');

          box.style.cssText =
            'grid-column:1/-1;min-width:0;padding:clamp(1rem,3vw,1.75rem);' +
            'border:1px solid #534729;border-radius:16px;' +
            'background:radial-gradient(ellipse at top right,#3a2d16,transparent 65%),#171918;' +
            'color:#f6f1e7;font-family:inherit';

          var cards = [
            ['Low estimate', money(result.low)],
            ['High estimate', money(result.high)],
            ['Reported through day ' + result.day, money(result.banked)]
          ].map(function (item) {
            return '<div style="min-width:0;padding:.8rem 1rem;' +
              'background:#202120;border:1px solid #393a35;border-radius:10px">' +
              '<div style="font-size:.76rem;color:#c6c1b6">' + item[0] + '</div>' +
              '<strong style="display:block;margin-top:.2rem;font-size:1.15rem">' +
                item[1] +
              '</strong></div>';
          }).join('');

          var comparisons = result.peers.map(function (peer) {
            if (result.method === 'staged') {
              return safe(peer.title) +
                ' (' + peer.year + ', ' + peer.weekday +
                ' release) — first full weekend ' +
                money(peer.firstWeekend);
            }

            return safe(peer.title) + ' (' + peer.year + ')' +
              ' — first 7 days ' + money(peer.firstWeek) +
              ', day 7 vs day 1 ' +
              Math.round(peer.daySevenHold * 100) + '%';
          }).join('<br>');

          var methodDetails = result.method === 'staged'
            ? 'Stage: ' + safe(result.stage) +
              ' · through ' + safe(result.stageDate) +
              ' · first full weekend ' +
              money(result.opening) + '.'
            : 'Current film: first 7 days ' +
              money(result.firstWeek) +
              ', day 7 vs day 1 ' +
              Math.round(result.daySevenHold * 100) + '%.';
         
          var receptionDetails = result.reception
            ? '<br>TMDb audience score: ' +
              result.reception.score.toFixed(1) + '/10 from ' +
              result.reception.voteCount.toLocaleString('en-IN') +
              ' votes, collected ' +
              safe(result.reception.collectedAt.slice(0, 10)) + '.'
            : '';

          var methodNote = result.method === 'staged'
            ? 'Uses 3–5 older same-language films and complete ' +
                  'Friday–Sunday weekends of similar size (within 5×). ' +
              (window.EXPERIMENTAL_FORECAST_FACTORS === true
                ? 'Experimental genre matching checked ' +
                  result.genreChecks + ' of ' +
                  result.peers.length + ' comparisons; holiday ' +
                  'matching checked ' + result.holidayChecks +
                  ' of ' + result.peers.length + '. Missing data ' +
                  'adds no penalty. Regional holidays use language ' +
                  'as a proxy and dates may change. '
                : 'Genre and holiday matching is off. ') +
                           'The stage sets the comparison point. Each new daily report ' +
              'updates the banked total and the estimate of what is left to earn, ' +
              'using the comparisons’ remaining collections and recent pace. ' +
              'Source totals can be revised.'
                       : 'Uses three older same-language films, matched by ' +
              'first-week size (within 5×), day-seven hold, and recent daily pace. ' +
              'Each report updates the banked total and scales what is left to earn. ' +
              'Source totals may be revised.';

            box.innerHTML =
            '<div style="display:flex;align-items:baseline;justify-content:space-between;' +
              'gap:.5rem 1rem;flex-wrap:wrap">' +
              '<h2 style="margin:0;font-size:1.1rem;font-weight:750">Live box office forecast</h2>' +
              '<span style="font-size:.75rem;color:#d8c99f">' +
                safe(result.stage || 'Daily-data fallback') +
              '</span>' +
            '</div>' +

            '<div style="margin:1rem 0;color:#f5d374">' +
              '<div style="font-size:.82rem;color:#e2d9c7">Lifetime India net · central estimate</div>' +
              '<strong style="display:block;font-family:Barlow Condensed,sans-serif;' +
                'font-size:clamp(2.35rem,7vw,4.3rem);line-height:1.05">' +
                money(result.middle) +
              '</strong>' +
              '<div style="margin-top:.4rem;font-size:.78rem;color:#c6c1b6">' +
                'Collections reported through ' + safe(result.date) +
              '</div>' +
            '</div>' +

            '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,9rem),1fr));gap:.6rem">' +
              cards +
            '</div>' +

            '<details style="margin-top:1rem;padding-top:.8rem;border-top:1px solid #454539;' +
              'font-size:.85rem;color:#ddd7ca;line-height:1.6">' +
              '<summary style="cursor:pointer;font-weight:700">Comparisons and method</summary>' +
              '<p>' + methodDetails + receptionDetails + '</p>' +
              '<p>' + comparisons + '</p>' +
              '<p style="font-size:.78rem;color:#c6c1b6">' + methodNote + '</p>' +
            '</details>';

          mountForecast(node, box, true);
        });
      }

      render();

      var timer;

      new MutationObserver(function () {
        clearTimeout(timer);
        timer = setTimeout(render, 100);
      }).observe(document.body, {
        childList: true,
        subtree: true
      });
    })
    .catch(function (error) {
      console.warn('Experimental forecast unavailable:', error);
    });
})();
