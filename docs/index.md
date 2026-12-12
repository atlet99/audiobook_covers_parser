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
    figure { margin: 0; }
    img { width: 100%; height: auto; display: block; }
    figcaption { font-size: .85rem; margin-top: .4rem; }
  </style>
</head>
<body>
  <h1>{{ site.title }}</h1>
  <p>{{ site.data.covers | size }} entries</p>
  <div class="grid">
  {% for row in site.data.covers %}
    <figure>
      <a href="{{ row.page_url }}">
        {% if row.cover_url %}<img loading="lazy" src="{{ row.cover_url }}" alt="{{ row.title | escape }}">{% endif %}
      </a>
      <figcaption>
        <strong>{{ row.title | escape }}</strong><br>
        {{ row.author | escape }} · {{ row.kind }}
      </figcaption>
    </figure>
  {% endfor %}
  </div>
</body>
</html>
