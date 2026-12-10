(function () {
  var status = document.getElementById('home-booking-status');
  var list = document.getElementById('home-booking-list');
  if (!status || !list) return;

  var validSource = /^https:\/\/www\.sacnilk\.com\/livetracker\/[A-Za-z0-9_-]+_Advance-Booking-Live$/;

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function money(crore) {
    var value = crore >= 1 ? crore : crore >= .01 ? crore * 100 : crore * 10000000;
    var unit = crore >= 1 ? ' Cr' : crore >= .01 ? ' L' : '';
    return '₹' + value.toLocaleString('en-IN', { maximumFractionDigits: 2 }) + unit;
  }

  function validFilm(film) {
    return film && typeof film.title === 'string' && film.title.trim() &&
      Number.isFinite(film.grossCr) && film.grossCr > 0 &&
      validSource.test(film.source);
  }

   function renderGroup(label, films, released) {
    var group = make('section', 'booking-group');
    group.append(make('h3', '', label));
    list.append(group);

    var rows = films.slice().sort(function (a, b) {
      return b.grossCr - a.grossCr;
    }).map(function (film) {
      var period = released
        ? 'Next ' + film.windowDays + (film.windowDays === 1 ? ' day' : ' days')
        : new Date(film.releaseDate + 'T12:00:00Z').toLocaleDateString(
            'en-IN', { timeZone: 'UTC', day: 'numeric', month: 'short' }
          );
      var metric = released && !film.withoutBlocks
        ? 'Reported gross'
        : 'Excludes blocked seats';
      var source = make('a', 'booking-source', 'Details ↗');
      source.href = film.source;

      return {
        film: {
          title: film.title,
          year: Number((film.releaseDate || '').slice(0, 4)),
          url: film.source
        },
        values: [money(film.grossCr), period, metric, source]
      };
    });

    window.renderHomeResultsTable(
      group, label + ' advance bookings',
      ['#', 'Film', 'Advance gross', released ? 'Booking window' : 'Release', 'Basis', 'Details'],
      rows, 'No bookings reported in this group.'
    );
  }

  fetch('data/advance_bookings.json', { cache: 'no-cache' })
    .then(function (response) {
      if (!response.ok) throw new Error('Booking feed unavailable');
      return response.json();
    })
    .then(function (feed) {
      var updated = Date.parse(feed.updatedAt);
      if (!Array.isArray(feed.films) || !Number.isFinite(updated)) {
        throw new Error('Invalid booking feed');
      }

      var today = new Intl.DateTimeFormat('sv-SE', {
        timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'
      }).format(new Date());

      var upcoming = feed.films.filter(function (film) {
        return validFilm(film) &&
          /^\d{4}-\d{2}-\d{2}$/.test(film.releaseDate || '') &&
          film.releaseDate >= today;
      });

      var released = (Array.isArray(feed.inRelease) ? feed.inRelease : [])
        .filter(function (film) {
          return validFilm(film) &&
            Number.isInteger(film.windowDays) && film.windowDays > 0;
        });

      var time = new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'
      }).format(new Date(updated));

      status.textContent = 'Updated ' + time + ' IST' +
        (Date.now() - updated > 24 * 3600000 ? ' · feed may be out of date' : '');

      list.replaceChildren();
      renderGroup('Upcoming releases', upcoming, false);
      renderGroup('Already released · future shows', released, true);
    })
    .catch(function () {
      status.textContent = 'Advance bookings are currently unavailable.';
    });
})();
