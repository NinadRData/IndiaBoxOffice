(function () {
  var status = document.getElementById('home-booking-status');
  var list = document.getElementById('home-booking-list');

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

      var today = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit'
      }).format(new Date());

      var films = feed.films.filter(function (film) {
        return film && film.title && film.releaseDate > today &&
          Number.isFinite(film.grossCr) && film.grossCr > 0 &&
          /^https:\/\/www\.sacnilk\.com\/livetracker\/[A-Za-z0-9_-]+_Advance-Booking-Live$/.test(film.source);
      }).slice(0, 10);

      var time = new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'
      }).format(new Date(updated));
      status.textContent = (films.length ? 'Collected ' : 'No upcoming bookings in the latest feed · ') +
        time + ' IST' + (Date.now() - updated > 24 * 3600000 ? ' · may be out of date' : '');

      films.forEach(function (film) {
        var row = document.createElement('li');
        row.style.cssText = 'background:var(--bg2);border:1px solid var(--border);border-radius:8px;padding:.8rem 1rem;';

        var link = document.createElement('a');
        link.href = film.source;
        link.textContent = film.title;
        link.style.cssText = 'color:var(--text);font-weight:700;';

        var detail = document.createElement('div');
        var date = new Date(film.releaseDate + 'T12:00:00Z').toLocaleDateString('en-IN', {
          timeZone: 'UTC', day: 'numeric', month: 'short'
        });
        detail.textContent = 'Releases ' + date + ' · ₹' + film.grossCr.toLocaleString('en-IN', {
          maximumFractionDigits: 7
        }) + ' Cr';
        detail.style.cssText = 'margin-top:.35rem;color:var(--text-dim);font-size:.8rem;';

        row.append(link, detail);
        list.appendChild(row);
      });
    })
    .catch(function () {
      status.textContent = 'Advance bookings are currently unavailable.';
    });
})();
