(function () {
  var chart = document.getElementById('weekly-chart');
  var live = document.getElementById('live-tracker-section');
  if (!chart) return;

  var weekly = chart.parentElement.parentElement;

  function el(tag, text, css) {
    var node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (css) node.style.cssText = css;
    return node;
  }

  function money(number) {
    return Number.isFinite(number)
      ? '₹' + number.toLocaleString('en-IN', {
          maximumFractionDigits: 2
        }) + ' Cr'
      : '—';
  }

  function date(value) {
    return new Date(value + 'T12:00:00Z');
  }

  function showDate(value) {
    return date(value).toLocaleDateString('en-IN', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC'
    });
  }

  function iso(value) {
    return value.toISOString().slice(0, 10);
  }

  function add(value, days) {
    return new Date(value.getTime() + days * 86400000);
  }

   function reset(box, title, detail) {
    if (!box) return;
    box.replaceChildren();
    box.append(el(
      'h2',
      title,
      'font-size:1rem;letter-spacing:.14em;' +
      'text-transform:uppercase;margin:0 0 .5rem'
    ));

    box.append(el(
      'p',
      detail,
      'font-size:.76rem;color:#a5afb6;' +
      'margin:0 0 1rem;line-height:1.5'
    ));
  }

  reset(weekly, 'Last week at the box office', 'Loading collections…');
  reset(live, 'Live tracker', 'Loading collections…');

   window.loadDailyFeeds()
    .then(function (results) {
            var tracker = results[0];
      var discovery = results[1];
      var stamps = [tracker, discovery].filter(function (feed) {
        return feed && Array.isArray(feed.films) &&
          Number.isFinite(Date.parse(feed.updatedAt));
      }).map(function (feed) {
        return Date.parse(feed.updatedAt);
      });

      if (!stamps.length) throw new Error('Daily feeds unavailable');

      return {
        updatedAt: new Date(Math.max.apply(null, stamps)).toISOString(),
        discoveryFeed: discovery,
        films: window.resolveDailyFeeds(tracker, discovery).map(function (record) {
          return record.film;
        })
      };
    })
    .then(function (data) {
      if (
        !Array.isArray(data.films) ||
        !Number.isFinite(Date.parse(data.updatedAt))
      ) {
        throw new Error('Invalid tracker');
      }

      var parts = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Asia/Kolkata',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit'
      }).formatToParts(new Date(data.updatedAt));

      var dateParts = {};
      parts.forEach(function (part) {
        dateParts[part.type] = part.value;
      });

      var asOf = dateParts.year + '-' +
        dateParts.month + '-' + dateParts.day;

      var today = date(asOf);

      // Find this week's Friday, then the previous Friday–Thursday.
      var currentFriday = add(
        today,
        -((today.getUTCDay() + 2) % 7)
      );

      var start = iso(add(currentFriday, -7));
      var end = iso(add(currentFriday, -1));

      var stale = Date.now() - Date.parse(data.updatedAt) >
        48 * 3600000;

            var updated = new Date(data.updatedAt).toLocaleString();
      var staleText = stale ? ' (may be out of date)' : '';
      var feedText = 'Latest feed saved ' + updated + staleText;
      if (!data.discoveryFeed) {
        feedText += ' · Discovery feed unavailable';
      } else {
        var discoveryTime = Date.parse(
          data.discoveryFeed.updatedAt || ''
        );

        var discoveryAge = Date.now() - discoveryTime;

        if (
          !Number.isFinite(discoveryTime) ||
          discoveryAge < -5 * 60000
        ) {
          feedText += ' · Discovery feed timestamp unavailable';
        } else {
          feedText += ' · Discovery feed saved ' +
            new Date(discoveryTime).toLocaleString() +
            (
              discoveryAge > 48 * 3600000
                ? ' (may be out of date)'
                : ''
            );
        }
      }

      reset(
        weekly,
        'Last week at the box office',
        'India net · ' + showDate(start) + ' – ' + showDate(end) +
        ' · Friday–Thursday · ' + feedText
      );

      reset(
        live,
        'Live tracker',
        'Latest reported figures · ' + feedText
      );

      var rows = [];
      var cards = [];

      data.films.forEach(function (film) {
        if (
          typeof film.title !== 'string' ||
          !/^https:\/\/www\.sacnilk\.com\/movie\/[A-Za-z0-9_-]+$/.test(
            film.url
          ) ||
          !Array.isArray(film.days)
        ) return;

        var seen = {};

        var days = film.days.filter(function (day) {
          if (
            !day ||
            !/^\d{4}-\d{2}-\d{2}$/.test(day.date) ||
            !Number.isFinite(day.indiaNet) ||
            seen[day.date]
          ) return false;

          seen[day.date] = true;
          return true;
        }).sort(function (a, b) {
          return a.date.localeCompare(b.date);
        });

        if (!days.length) return;

        var last = days[days.length - 1];
                // Don't show old cached releases as currently running.
        if (date(asOf) - date(last.date) > 14 * 86400000) return;

        var week = days.filter(function (day) {
          return day.date >= start && day.date <= end;
        });

        if (week.length) {
          var expectedStart =
            days[0].day === 1 && days[0].date > start
              ? days[0].date
              : start;

          var expected =
            Math.round(
              (date(end) - date(expectedStart)) / 86400000
            ) + 1;

          rows.push({
            film: film,
            amount: week.reduce(function (sum, day) {
              return sum + day.indiaNet;
            }, 0),
            count: week.length,
            expected: expected
          });
        }

        cards.push({ film: film, last: last });
      });

      rows.sort(function (a, b) {
        return b.amount - a.amount;
      });

          window.renderHomeResultsTable(
        weekly,
        'Weekly box office',
        ['#', 'Film', 'Weekly India net', 'Days reported'],
        rows.map(function (row) {
          return {
            film: row.film,
            values: [
              money(row.amount),
              row.count + ' of ' + row.expected + (row.count < row.expected ? ' · partial' : '')
            ]
          };
        }),
        'No reported daily collections for this week.'
      );

      cards.sort(function (a, b) {
        return b.last.date.localeCompare(a.last.date) ||
          b.last.indiaNet - a.last.indiaNet;
      });

            if (live) window.renderHomeResultsTable(
        live,
        'Live tracker',
        ['#', 'Film', 'India net', 'Worldwide', 'Latest day net', 'Report date'],
        cards.map(function (entry) {
          return {
            film: entry.film,
            values: [
              money(entry.film.indiaNet),
              money(entry.film.worldwideGross),
              money(entry.last.indiaNet),
              showDate(entry.last.date) + ' · Day ' + entry.last.day
            ]
          };
        }),
        'No recent daily reports available.'
      );
    })
    .catch(function () {
      reset(
        weekly,
        'Last week at the box office',
        'Daily data is unavailable.'
      );
      reset(live, 'Live tracker', 'Daily data is unavailable.');
    });
})();
