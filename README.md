# RadarChollo (`bot-chollos/`)

Sistema **100 % automático (0 €/mes)** para detectar chollos reales en España, convertirlos a tus enlaces de afiliado y publicarlos sin intervención humana en múltiples canales de captación y conversión.

## Arquitectura del embudo automático

```
Fuentes 24/7 (Chollometro RSS + CamelCamelCamel España)
        │
        ▼
Filtro + Puntuación (Hogar/Cocina + Tecnología/Gaming + Deporte)
        │
        ▼
Conversor de Afiliados (Amazon España ASIN limpio + Awin opcional)
        │
        ├──▶ Canal de Telegram (comunidad + alertas en tiempo real)
        ├──▶ Mini-web SEO en GitHub Pages (`docs/`, con aviso legal Amazon)
        ├──▶ X / Twitter + Bluesky + Pinterest (tráfico orgánico automático)
        └──▶ Fábrica de YouTube Shorts (vídeo 9:16 con FFmpeg + voz IA en español, 2/día)
```

## Estructura del proyecto

- `config/brand.json`: Nombre de marca, nicho, categorías, palabras bloqueadas y feeds RSS.
- `src/sources/rss_source.py`: Lector de feeds de Chollometro y CamelCamelCamel España.
- `src/affiliate.py`: Resuelve redirecciones, extrae ASIN de Amazon España, limpia trackers ajenos e inyecta tu `AMAZON_TAG` (y `AWIN_AFF_ID` opcional).
- `src/filter_engine.py`: Filtra spam, calcula descuento real y asigna puntuación (0–100).
- `src/publishers/`: Publicadores oficiales para Telegram, X, Bluesky, Pinterest y YouTube Shorts.
- `src/media/`: Generador de tarjetas verticales 1080×1920 y vídeos MP4 con voz neuronal española (`edge-tts` + `ffmpeg`).
- `src/site_generator.py`: Genera la mini-web estática en `docs/` (`index.html`, `feed.xml`, `sitemap.xml`, `robots.txt`, `deals.json`).
- `.github/workflows/`: Automatización 24/7 gratuita en GitHub Actions (`deals_bot.yml` cada 45 min y `shorts_bot.yml` 2 veces al día).

## Comandos locales

```bash
# Ejecutar tests unitarios
python3 -m unittest discover -s tests -v

# Probar todo el flujo en modo demo (sin claves ni publicaciones reales)
python3 scripts/run_pipeline.py --mode demo --dry-run

# Simular rastreo real sin publicar
python3 scripts/run_pipeline.py --mode deals --dry-run
```

## Puesta en marcha 100 % automática (una sola vez)

1. Crear cuenta de **Telegram** (bot con `@BotFather` + canal público).
2. Subir esta carpeta a un repositorio en **GitHub** y activar **GitHub Pages** apuntando a la carpeta `/docs`.
3. Solicitar **Amazon Afiliados España** indicando la URL de tu web en GitHub Pages y tu canal.
4. Añadir tus claves en **GitHub → Settings → Secrets and variables → Actions** (ver `.env.example`).
5. Opcional para máximo tráfico automático: conectar **YouTube Shorts**, **X**, **Bluesky** y **Pinterest** en los mismos Secrets.
