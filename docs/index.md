---
layout: null
---
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ site.title }}</title>
  <style>
    body { font: 16px/1.4 system-ui, sans-serif; margin: 2rem; }
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 1.5rem; }
    /* thousands of cards: skip rendering what is off screen */
    figure { margin: 0; content-visibility: auto; contain-intrinsic-size: auto 320px; }
    img { width: 100%; height: auto; display: block; }
    figcaption { font-size: .85rem; margin-top: .4rem; }
    figure[hidden] { display: none; }
    .search {
      position: sticky; top: 0; z-index: 1; background: Canvas; padding: .6rem 0;
      display: flex; gap: .75rem; align-items: center;
    }
    .search input { font: inherit; padding: .4rem .6rem; width: min(28rem, 100%); }
    .search .count { color: #555; font-size: .9rem; }
    .author { color: #444; }
    .narrator { color: #666; font-size: .8rem; }
    .desc {
      color: #555; font-size: .8rem; margin-top: .2rem;
      display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
    }
  </style>
</head>
<body>
  <h1>{{ site.title }}</h1>

  <div class="search">
    <input id="q" type="search" placeholder="Search by title, author or narrator" aria-label="Search by title, author or narrator" autocomplete="off">
    <span class="count" id="count" aria-live="polite"></span>
  </div>

  <h2>Books ({{ site.data.books | size }})</h2>
  <div class="grid">
  {% for row in site.data.books %}
    <figure>
      <a href="{{ row.page_url }}">
        {% if row.cover_url %}<img loading="lazy" decoding="async" src="{{ row.cover_url }}" alt="{{ row.title | escape }}">{% endif %}
      </a>
      <figcaption>
        <strong>{{ row.title | escape }}</strong>
        <div class="author">{{ row.author | escape }}</div>
        {% if row.narrator %}<div class="narrator">Narrated by {{ row.narrator | escape }}</div>{% endif %}
        {% if row.description %}<div class="desc">{{ row.description | truncatewords: 12 | escape }}</div>{% endif %}
      </figcaption>
    </figure>
  {% endfor %}
  </div>

  <h2>Audiobooks ({{ site.data.audiobooks | size }})</h2>
  <div class="grid">
  {% for row in site.data.audiobooks %}
    <figure>
      <a href="{{ row.page_url }}">
        {% if row.cover_url %}<img loading="lazy" decoding="async" src="{{ row.cover_url }}" alt="{{ row.title | escape }}">{% endif %}
      </a>
      <figcaption>
        <strong>{{ row.title | escape }}</strong>
        <div class="author">{{ row.author | escape }}</div>
        {% if row.narrator %}<div class="narrator">Narrated by {{ row.narrator | escape }}</div>{% endif %}
        {% if row.description %}<div class="desc">{{ row.description | truncatewords: 12 | escape }}</div>{% endif %}
      </figcaption>
    </figure>
  {% endfor %}
  </div>
<script>
(() => {
  const normalize = (value) => value.toLowerCase().replaceAll("ё", "е");
  const figures = [...document.querySelectorAll("figure")].map((el) => {
    const caption = el.querySelector("figcaption");
    const parts = [
      caption.querySelector("strong"),
      caption.querySelector(".author"),
      caption.querySelector(".narrator"),
    ].filter(Boolean);
    return { el, text: normalize(parts.map((part) => part.textContent).join(" ")), hidden: false };
  });
  const input = document.getElementById("q");
  const count = document.getElementById("count");
  const total = figures.length;
  const apply = () => {
    const tokens = normalize(input.value).split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const item of figures) {
      const match = tokens.every((token) => item.text.includes(token));
      if (match) shown += 1;
      if (match === item.hidden) {
        item.el.hidden = !match;
        item.hidden = !match;
      }
    }
    count.textContent = tokens.length ? `${shown} of ${total}` : "";
  };
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(apply, 150);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      input.value = "";
      apply();
    }
  });
})();
</script>
</body>
</html>
