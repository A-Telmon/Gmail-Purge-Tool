// Ricava l'indirizzo del repository GitHub dall'indirizzo della pagina
// (https://UTENTE.github.io/REPO/...) così non serve scriverlo a mano.
(function () {
  var host = location.hostname;
  if (!/\.github\.io$/.test(host)) return;
  var user = host.split(".")[0];
  var repo = location.pathname.split("/")[1] || (user + ".github.io");
  var base = "https://github.com/" + user + "/" + repo;
  var links = {
    source: base,
    download: base + "/releases/latest",
    issues: base + "/issues",
    issues2: base + "/issues"
  };
  for (var id in links) {
    var el = document.getElementById(id);
    if (el) el.href = links[id];
  }
})();
