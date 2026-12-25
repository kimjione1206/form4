// 종목 검색: /search.json 을 한 번 받아 브라우저 안에서만 찾는다. 검색어는 어디로도 보내지 않는다.
(function () {
  var NONE = "찾는 회사가 이 사이트에 없어요. 최근 60일 안에 임원·이사 거래 신고가 있는 회사만 있어서, 거래가 없었거나 이름이 다를 수 있어요. 미국 종목 코드(예: AAPL)로도 찾아보세요.";
  var list;
  function load() {
    if (!list) {
      list = fetch("/search.json").then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      });
      list.catch(function () { list = null; });
    }
    return list;
  }
  // 띄어쓰기와 점·붙임표는 빼고 견준다: 버크셔해서웨이 = 버크셔 해서웨이, BRKB = BRK.B
  function flat(s) { return (s || "").toUpperCase().replace(/[\s.,'·-]/g, ""); }
  // 종목 코드가 딱 맞으면 그것만. 아니면 종목 코드 앞부분이 맞는 회사(GOOG → GOOGL) 먼저, 이름(영어·한국어·다른 이름)에 든 회사를 뒤에, 겹치지 않게.
  function find(entries, q) {
    var hits = entries.filter(function (e) { return flat(e.t) === q; });
    if (hits.length) return hits;
    var prefix = entries.filter(function (e) { return flat(e.t).indexOf(q) === 0; });
    var named = entries.filter(function (e) {
      return prefix.indexOf(e) === -1 && [e.n, e.k, e.a].some(function (s) { return flat(s).indexOf(q) !== -1; });
    });
    return prefix.concat(named);
  }
  function message(out, text) {
    var p = document.createElement("p");
    p.textContent = text;
    out.appendChild(p);
  }
  document.querySelectorAll("form[data-search]").forEach(function (form) {
    var input = form.querySelector("input");
    var out = form.querySelector("[data-search-out]");
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var q = flat(input.value);
      if (!q) return;
      load().then(function (entries) {
        var hits = find(entries, q);
        if (hits.length === 1) {
          location.href = "/c/" + hits[0].s + "/";
          return;
        }
        out.textContent = "";
        out.hidden = false;
        if (!hits.length) return message(out, NONE);
        hits.slice(0, 10).forEach(function (e) {
          var a = document.createElement("a");
          a.href = "/c/" + e.s + "/";
          a.textContent = (e.k ? e.k + " " : "") + e.n + " ";
          var t = document.createElement("span");
          t.className = "mono small dim";
          t.textContent = e.t;
          a.appendChild(t);
          [[e.q, "매수 목록"], [e.qs, "매도 목록"]].forEach(function (x) {
            if (!x[0]) return;
            var chip = document.createElement("span");
            chip.className = "chip";
            chip.textContent = x[1];
            a.appendChild(chip);
          });
          out.appendChild(a);
        });
      }, function () {
        out.textContent = "";
        out.hidden = false;
        message(out, "검색 목록을 불러오지 못했어요. 잠시 뒤 다시 찾아 주세요.");
      });
    });
  });
})();
