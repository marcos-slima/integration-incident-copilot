const field = document.querySelector("#search");
const rows = [...document.querySelectorAll(".catalogue-list li")];

function normalize(value) {
  return value.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

field.addEventListener("input", () => {
  const terms = normalize(field.value.trim()).split(/\s+/u);
  let visible = 0;
  for (const row of rows) {
    const title = normalize(row.textContent);
    row.hidden = !terms.every(term => title.includes(term));
    if (!row.hidden) visible++;
  }
  document.querySelector("#empty-results").hidden = visible !== 0;
});
