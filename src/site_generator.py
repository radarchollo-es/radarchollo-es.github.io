from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

from .config import DOCS_DIR, Settings
from .copywriter import format_eur
from .models import Deal


def _render_card_html(deal: Deal) -> str:
    title = html.escape(deal.title)
    merchant = html.escape(deal.merchant)
    url = html.escape(deal.target_url)
    cat_key = html.escape(deal.category)
    cat_label = html.escape(f"{deal.category_emoji} {deal.category_label}")
    price_now = html.escape(format_eur(deal.price) or "Ver oferta")
    price_old = html.escape(format_eur(deal.old_price)) if deal.old_price else ""

    badge_html = (
        f'<span class="badge">-{deal.discount_pct}%</span>'
        if deal.discount_pct
        else '<span class="badge badge-alt">TOP</span>'
    )
    if deal.image_url:
        media_html = (
            f'<img src="{html.escape(deal.image_url)}" alt="{title}" loading="lazy" />'
        )
    else:
        media_html = (
            f'<div class="placeholder-img">'
            f'<span>{html.escape(deal.category_emoji)}</span>'
            f'<small>{merchant}</small>'
            f'</div>'
        )

    old_html = f'<span class="price-old">{price_old}</span>' if price_old else ""
    savings_html = (
        f'<span class="savings">Ahorras {html.escape(format_eur(deal.savings_eur))}</span>'
        if deal.savings_eur and deal.savings_eur >= 3
        else ""
    )

    return f"""
      <article class="card" data-category="{cat_key}" data-discount="{deal.discount_pct or 0}" data-title="{title.lower()}">
        <div class="card-media">
          {badge_html}
          <span class="merchant-pill">{merchant}</span>
          {media_html}
        </div>
        <div class="card-body">
          <div class="card-cat">{cat_label}</div>
          <h2 class="card-title">{title}</h2>
          <div class="price-row">
            <span class="price-now">{price_now}</span>
            {old_html}
          </div>
          {savings_html}
          <a class="cta-btn" href="{url}" target="_blank" rel="sponsored nofollow noopener">
            Ver chollo en {merchant} →
          </a>
        </div>
      </article>"""


def _build_rss_feed(deals: list[Deal], settings: Settings) -> str:
    site = settings.site_url or "https://example.com"
    now_rfc = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    items = []
    for d in deals[:60]:
        price_str = f" — {format_eur(d.price)}" if d.price is not None else ""
        pct_str = f" (-{d.discount_pct}%)" if d.discount_pct else ""
        items.append(
            f"""    <item>
      <title>{html.escape(d.title + price_str + pct_str)}</title>
      <link>{html.escape(d.target_url)}</link>
      <guid isPermaLink="false">{html.escape(d.deal_id)}</guid>
      <description>{html.escape(d.description or d.title)}</description>
    </item>"""
        )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>{html.escape(settings.brand_name)} — Chollos en tiempo real</title>
    <link>{html.escape(site)}</link>
    <description>{html.escape(settings.tagline)}</description>
    <language>es-es</language>
    <lastBuildDate>{now_rfc}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
"""


def generate_site(
    deals: list[Deal],
    settings: Settings,
    output_dir: Path | None = None,
) -> Path:
    """Genera la web estática completa (HTML + RSS + sitemap + JSON) lista para GitHub Pages."""
    out = output_dir or DOCS_DIR
    out.mkdir(parents=True, exist_ok=True)

    brand = html.escape(settings.brand_name)
    tagline = html.escape(settings.tagline)
    updated = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
    tg_url = settings.telegram_channel_url or "#"
    tg_cta_html = (
        f'<a class="tg-cta" href="{html.escape(tg_url)}" target="_blank" rel="noopener">'
        f'📲 Únete al Canal de Telegram (alertas al instante)</a>'
        if tg_url and "TU_CANAL" not in tg_url
        else '<span class="tg-cta tg-cta-muted">📲 Canal de Telegram · Actívalo en config/brand.json</span>'
    )

    categories = settings.brand.get("categories", {})
    filter_buttons = [
        '<button class="pill active" data-filter="all">🔥 Todos</button>',
        '<button class="pill" data-filter="mega">💥 Chollazos ≥50%</button>',
    ]
    for key, cfg in categories.items():
        label = html.escape(f"{cfg.get('emoji', '•')} {cfg.get('label', key)}")
        filter_buttons.append(
            f'<button class="pill" data-filter="{html.escape(key)}">{label}</button>'
        )

    cards_html = "\n".join(_render_card_html(d) for d in deals) or (
        '<p class="empty">Aún no hay chollos publicados. Ejecuta el bot para poblar el catálogo.</p>'
    )

    page_html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{brand} — Chollos, Ofertas y Mínimos Históricos Hoy</title>
  <meta name="description" content="{tagline}" />
  <link rel="icon" type="image/jpeg" href="logo.jpg" />
  <link rel="alternate" type="application/rss+xml" title="{brand} RSS" href="feed.xml" />
  <style>
    :root {{
      --bg: #121212;
      --surface: #1a1a1a;
      --card: #222222;
      --border: #333333;
      --text: #ffffff;
      --muted: #a3a3a3;
      --accent: #ea723d;
      --accent-dark: #ea5819;
      --danger: #ea5819;
      --gold: #ea723d;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    header {{
      background: linear-gradient(135deg, #121212 0%, #241812 100%);
      border-bottom: 1px solid var(--border);
      padding: 2.2rem 1.2rem 1.8rem;
      text-align: center;
    }}
    .brand-logo {{
      width: 78px; height: 78px; border-radius: 50%; object-fit: cover;
      border: 2px solid var(--accent); margin-bottom: 0.6rem;
      box-shadow: 0 0 28px rgba(234, 114, 61, 0.4);
    }}
    .brand-title {{ font-size: 2.2rem; font-weight: 900; letter-spacing: -0.03em; }}
    .brand-title span {{ color: var(--gold); }}
    .tagline {{ color: var(--muted); max-width: 680px; margin: 0.5rem auto 1.2rem; font-size: 1rem; }}
    .tg-cta {{
      display: inline-block;
      background: #229ED9;
      color: #fff;
      text-decoration: none;
      font-weight: 700;
      padding: 0.75rem 1.4rem;
      border-radius: 999px;
      transition: transform 0.15s ease, opacity 0.15s ease;
    }}
    .tg-cta:hover {{ transform: translateY(-2px); opacity: 0.95; }}
    .tg-cta-muted {{ background: #334155; color: #cbd5e1; }}
    .meta-bar {{ margin-top: 0.9rem; font-size: 0.85rem; color: var(--muted); }}
    main {{ max-width: 1200px; margin: 0 auto; padding: 1.5rem 1rem 3rem; }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 1.5rem;
    }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 0.5rem; }}
    .pill {{
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      padding: 0.5rem 0.95rem;
      border-radius: 999px;
      cursor: pointer;
      font-weight: 600;
      font-size: 0.9rem;
    }}
    .pill.active, .pill:hover {{ background: var(--gold); color: #0f172a; border-color: var(--gold); }}
    #search {{
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 0.55rem 1rem;
      border-radius: 10px;
      min-width: 240px;
      font-size: 0.95rem;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
      gap: 1.2rem;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      transition: transform 0.15s ease, border-color 0.15s ease;
    }}
    .card:hover {{ transform: translateY(-3px); border-color: var(--gold); }}
    .card-media {{
      position: relative;
      background: #ffffff;
      height: 210px;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 1rem;
    }}
    .card-media img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
    .placeholder-img {{
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      color: #334155; font-size: 3rem; font-weight: 800;
    }}
    .placeholder-img small {{ font-size: 0.95rem; color: #64748b; margin-top: 0.35rem; }}
    .badge {{
      position: absolute; top: 10px; left: 10px;
      background: var(--danger); color: #fff;
      font-weight: 800; font-size: 0.85rem;
      padding: 0.25rem 0.65rem; border-radius: 999px;
    }}
    .badge-alt {{ background: #6366f1; }}
    .merchant-pill {{
      position: absolute; top: 10px; right: 10px;
      background: rgba(15, 23, 42, 0.88); color: #f8fafc;
      font-size: 0.75rem; font-weight: 700;
      padding: 0.22rem 0.6rem; border-radius: 999px;
    }}
    .card-body {{ padding: 1rem; display: flex; flex-direction: column; flex: 1; }}
    .card-cat {{ font-size: 0.78rem; color: var(--muted); margin-bottom: 0.35rem; font-weight: 600; }}
    .card-title {{
      font-size: 1rem; font-weight: 700; margin-bottom: 0.8rem;
      display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
    }}
    .price-row {{ display: flex; align-items: baseline; gap: 0.6rem; margin-top: auto; }}
    .price-now {{ font-size: 1.55rem; font-weight: 900; color: var(--accent); }}
    .price-old {{ font-size: 0.95rem; color: var(--muted); text-decoration: line-through; }}
    .savings {{ font-size: 0.8rem; color: var(--gold); font-weight: 700; margin: 0.2rem 0 0.75rem; }}
    .cta-btn {{
      display: block; text-align: center; text-decoration: none;
      background: var(--accent); color: #ffffff; font-weight: 800;
      padding: 0.7rem 1rem; border-radius: 10px; margin-top: 0.75rem;
      transition: background 0.15s ease;
    }}
    .cta-btn:hover {{ background: var(--accent-dark); }}
    footer {{
      border-top: 1px solid var(--border);
      padding: 2rem 1rem;
      text-align: center;
      color: var(--muted);
      font-size: 0.85rem;
      max-width: 960px;
      margin: 0 auto;
    }}
    footer p + p {{ margin-top: 0.5rem; }}
    .hidden {{ display: none !important; }}
  </style>
</head>
<body>
  <header>
    <img class="brand-logo" src="logo.jpg" alt="{brand}" />
    <h1 class="brand-title">{brand}<span>.</span></h1>
    <p class="tagline">{tagline}</p>
    {tg_cta_html}
    <div class="meta-bar">Última actualización automática: {updated} · {len(deals)} chollos activos</div>
  </header>

  <main>
    <div class="controls">
      <div class="pills">
        {"".join(filter_buttons)}
      </div>
      <input id="search" type="search" placeholder="Buscar producto o marca..." aria-label="Buscar chollos" />
    </div>

    <section class="grid" id="deals-grid">
      {cards_html}
    </section>
  </main>

  <footer>
    <p><strong>Aviso de afiliación:</strong> En calidad de Afiliado de Amazon, obtengo ingresos por las compras adscritas que cumplen los requisitos aplicables. Los precios y la disponibilidad pueden cambiar en cualquier momento y sin previo aviso.</p>
    <p>{brand} · Actualizado automáticamente 24/7 · <a href="feed.xml" style="color:#94a3b8;">RSS</a></p>
  </footer>

  <script>
    const pills = document.querySelectorAll('.pill');
    const cards = document.querySelectorAll('.card');
    const search = document.getElementById('search');
    let activeCat = 'all';

    function applyFilters() {{
      const q = (search.value || '').trim().toLowerCase();
      cards.forEach(card => {{
        const disc = parseInt(card.dataset.discount || '0', 10);
        const matchCat = activeCat === 'all'
          || (activeCat === 'mega' && disc >= 50)
          || card.dataset.category === activeCat;
        const matchQuery = !q || card.dataset.title.includes(q);
        card.classList.toggle('hidden', !(matchCat && matchQuery));
      }});
    }}

    pills.forEach(btn => {{
      btn.addEventListener('click', () => {{
        pills.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        activeCat = btn.dataset.filter;
        applyFilters();
      }});
    }});
    search.addEventListener('input', applyFilters);
  </script>
</body>
</html>
"""

    index_path = out / "index.html"
    index_path.write_text(page_html, encoding="utf-8")
    (out / "feed.xml").write_text(_build_rss_feed(deals, settings), encoding="utf-8")
    (out / "deals.json").write_text(
        json.dumps([d.to_dict() for d in deals], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    site_url = settings.site_url or "https://example.com"
    (out / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n",
        encoding="utf-8",
    )
    (out / "sitemap.xml").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>{html.escape(site_url)}/</loc>
    <changefreq>hourly</changefreq>
    <priority>1.0</priority>
  </url>
</urlset>
""",
        encoding="utf-8",
    )
    return index_path
