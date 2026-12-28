"use strict";
(() => {
  const form = document.querySelector(".find"), rows = [...document.querySelectorAll(".names li")];
  const name = document.getElementById("q"), year = document.getElementById("year"), count = document.getElementById("count");
  const plain = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const text = rows.map(r => plain(r.textContent));
  function draw() {
    const want = plain(name.value).split(/\s+/).filter(Boolean), y = +year.value;
    const full = y >= 1000 && y <= 2999;
    let shown = 0;
    rows.forEach((r, i) => {
      const b = +r.dataset.b, d = r.dataset.d === "now" ? 9999 : +r.dataset.d;
      const alive = !full || (b && d && b <= y && y <= d);
      const show = alive && want.every(w => text[i].includes(w));
      r.hidden = !show;
      r.querySelector(".age").textContent = show && full ? (y === b ? "born that year" : "turned " + (y - b)) : "";
      shown += show;
    });
    count.textContent = shown + (shown === 1 ? " person" : " people") + (full ? ". People with a date missing are left out." : "");
  }
  form.hidden = false;
  form.addEventListener("submit", e => e.preventDefault());
  form.addEventListener("input", draw);
  draw();
})();
