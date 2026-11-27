// theme toggle, abstract/BibTeX panels, copy button, publication filter
document.getElementById("theme").addEventListener("click", () => {
  const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = t;
  localStorage.setItem("theme", t);
});

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-toggle]");
  if (b) {
    const p = document.getElementById(b.dataset.toggle);
    p.hidden = !p.hidden;
    b.setAttribute("aria-expanded", String(!p.hidden));
  }
  const c = e.target.closest(".copy");
  if (c) {
    navigator.clipboard.writeText(c.nextElementSibling.textContent).then(() => {
      c.textContent = "copied";
      setTimeout(() => (c.textContent = "copy"), 1500);
    });
  }
});

const f = document.getElementById("filter");
if (f) {
  const norm = (s) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
  f.addEventListener("input", () => {
    const q = norm(f.value);
    document.querySelectorAll(".paper").forEach((li) => (li.hidden = q && !li.dataset.search.includes(q)));
    document.querySelectorAll(".year").forEach((h) => {
      const list = h.nextElementSibling;
      h.hidden = ![...list.children].some((li) => !li.hidden);
    });
  });
}
