// AIRIX Fare Lab search page. asof is the collection date being simulated
// (1 July to 31 August 2026); it is passed on to the results page unchanged.
(function () {
  const params = new URLSearchParams(window.location.search);
  const days = Object.keys(window.AIRIX_SITE_FARES || {}).sort();
  const asof = params.get("asof") || days[0] || "2026-07-01";

  const from = document.getElementById("from");
  const to = document.getElementById("to");
  const date = document.getElementById("date");
  const start = new Date(asof + "T00:00:00Z");
  start.setUTCDate(start.getUTCDate() + 21);
  date.value = start.toISOString().slice(0, 10);
  date.min = asof;

  const help = document.getElementById("date-help");
  help.textContent = "Fares as seen on " + new Date(asof + "T00:00:00Z").toLocaleDateString("en-IN",
    { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) + ".";

  document.getElementById("swap").addEventListener("click", function () {
    const a = from.value;
    from.value = to.value;
    to.value = a;
  });

  document.getElementById("search-form").addEventListener("submit", function (e) {
    e.preventDefault();
    const url = new URL("results.html", window.location.href);
    url.search = new URLSearchParams({ from: from.value, to: to.value, date: date.value, asof: asof }).toString();
    window.location.assign(url.href);
  });
})();
