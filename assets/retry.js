// The tool list of a server page: search, and a short list first. Without this file every tool shows and the filter is CSS.
(function () {
  "use strict";
  var list = document.getElementById("tool-list"), search = document.getElementById("tool-search");
  if (!list || !search) return;
  var FIRST = matchMedia("(max-width:760px)").matches ? 10 : 20, all = false, rows = Array.from(list.children), more = document.getElementById("tool-more"),
    count = document.getElementById("tool-count"), radios = Array.from(document.getElementsByName("result"));

  function show() {
    var words = search.value.toLowerCase().split(/\s+/).filter(Boolean),
      result = radios.find(function (r) { return r.checked; }).value;
    var match = rows.filter(function (row) {
      var text = row.textContent.toLowerCase();
      return (result === "all" || row.classList.contains("k-" + result)) &&
        words.every(function (w) { return text.includes(w); });
    });
    var shown = all || match.length <= FIRST + 5 ? match : match.slice(0, FIRST);
    rows.forEach(function (row) { row.hidden = !shown.includes(row); });
    more.hidden = shown.length === match.length;
    more.textContent = "Show all " + match.length + " tools";
    count.textContent = match.length ? "Showing " + shown.length + " of " + match.length + (match.length === 1 ? " tool" : " tools")
      : "No tool matches. Try another word or result.";
  }
  search.closest("label").hidden = false;
  search.addEventListener("input", show);
  radios.forEach(function (r) { r.addEventListener("change", function () { all = false; show(); }); });
  more.addEventListener("click", function () {
    var next = rows.filter(function (row) { return !row.hidden; }).length;
    all = true;
    show();
    rows.filter(function (row) { return !row.hidden; })[next].querySelector("summary").focus();
  });
  show();
})();
