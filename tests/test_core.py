from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.affiliate import chollometro_visit_url, extract_asin, monetize_deal
from src.config import load_settings
from src.copywriter import (
    build_facebook_photo_caption,
    build_short_script,
    build_smart_hashtags,
)
from src.filter_engine import classify_and_score
from src.models import Deal
from src.site_generator import generate_site
from src.sources.rss_source import parse_rss_xml
from src.storage import DealStorage


class TestBotChollosCore(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = load_settings()
        self.settings.amazon_tag = "radarchollo-21"
        self.settings.awin_aff_id = "123456"

    def test_extract_asin_variants(self) -> None:
        urls = [
            "https://www.amazon.es/COSORI-Freidora/dp/B07N8N6C85/ref=sr_1_1?tag=ajeno-21",
            "https://www.amazon.es/gp/product/B091N7FVDL?th=1",
            "https://es.camelcamelcamel.com/product/B08HMWZBXC",
        ]
        self.assertEqual(extract_asin(urls[0]), "B07N8N6C85")
        self.assertEqual(extract_asin(urls[1]), "B091N7FVDL")
        self.assertEqual(extract_asin(urls[2]), "B08HMWZBXC")

    def test_monetize_amazon_strips_third_party_tag(self) -> None:
        deal = Deal(
            deal_id="d1",
            title="COSORI Freidora de Aire 5.5L",
            source_name="test",
            original_url="https://www.amazon.es/dp/B07N8N6C85?tag=otro-21&utm_source=spam",
            price=79.99,
            old_price=139.99,
        )
        monetize_deal(deal, self.settings, resolve_redirects=False)
        self.assertTrue(deal.is_monetized)
        self.assertEqual(deal.merchant, "Amazon")
        self.assertEqual(deal.asin, "B07N8N6C85")
        self.assertIn("tag=radarchollo-21", deal.affiliate_url)
        self.assertNotIn("otro-21", deal.affiliate_url)

    def test_monetize_awin_merchant(self) -> None:
        deal = Deal(
            deal_id="d2",
            title="Monitor Gaming LG 27 pulgadas",
            source_name="test",
            original_url="https://www.pccomponentes.com/monitor-lg-27?utm_medium=test",
            price=189.0,
            old_price=279.0,
        )
        monetize_deal(deal, self.settings, resolve_redirects=False)
        self.assertTrue(deal.is_monetized)
        self.assertEqual(deal.merchant, "PcComponentes")
        self.assertIn("awin1.com/cread.php", deal.affiliate_url)
        self.assertIn("awinaffid=123456", deal.affiliate_url)

    def test_parse_camel_rss_and_filter(self) -> None:
        xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>COSORI Freidora de Aire 5.5L down 42.86% to \xe2\x82\xac79.99 from \xe2\x82\xac139.99</title>
            <link>https://es.camelcamelcamel.com/product/B07N8N6C85</link>
            <guid>camel-1</guid>
            <description><![CDATA[<img src="https://m.media-amazon.com/images/I/test.jpg"/> Oferta flash]]></description>
          </item>
        </channel></rss>"""
        deals = parse_rss_xml(xml, {"name": "camel_top_drops_es", "type": "camel"})
        self.assertEqual(len(deals), 1)
        d = deals[0]
        self.assertEqual(d.asin, "B07N8N6C85")
        self.assertEqual(d.price, 79.99)
        self.assertEqual(d.old_price, 139.99)
        self.assertEqual(d.discount_pct, 43)
        # Con 43% y sin temperatura alta se descarta; si es superventas (>=250°), pasa la doble puerta TOP
        monetize_deal(d, self.settings, resolve_redirects=False)
        ok_low, _ = classify_and_score(d, self.settings, source_weight=18)
        self.assertFalse(ok_low)
        d.community_temp = 320
        ok, reason = classify_and_score(d, self.settings, source_weight=18)
        self.assertTrue(ok, reason)
        self.assertEqual(d.category, "hogar_cocina")
        self.assertGreaterEqual(d.score, 70)

    def test_chollometro_visit_url_and_temp_strip(self) -> None:
        self.assertEqual(
            chollometro_visit_url("https://www.chollometro.com/ofertas/redkey-a10-2122880"),
            "https://www.chollometro.com/visit/threadmain/2122880",
        )
        xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><item>
          <title>312\xc2\xb0 - COSORI Freidora de Aire 5.5L por 79,99\xe2\x82\xac (antes 139,99\xe2\x82\xac)</title>
          <link>https://www.chollometro.com/ofertas/cosori-freidora-2122880</link>
          <guid>cm-1</guid>
          <description>Oferta Amazon</description>
        </item></channel></rss>"""
        deals = parse_rss_xml(xml, {"name": "chollometro_populares", "type": "chollometro"})
        self.assertEqual(deals[0].community_temp, 312)
        self.assertTrue(deals[0].title.startswith("COSORI"))

    def test_blocked_keyword_rejected(self) -> None:
        deal = Deal(
            deal_id="bad1",
            title="Bono de bienvenida casino online 100€",
            source_name="test",
            original_url="https://example.com/promo",
            price=20.0,
            old_price=50.0,
        )
        ok, _ = classify_and_score(deal, self.settings)
        self.assertFalse(ok)

    def test_storage_dedup_and_site_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            storage = DealStorage(tmp_path / "state.json")
            deal = Deal(
                deal_id="d_store",
                title="UGREEN Cargador 65W GaN",
                source_name="test",
                original_url="https://www.amazon.es/dp/B091N7FVDL",
                merchant="Amazon",
                asin="B091N7FVDL",
                price=24.99,
                old_price=45.99,
                score=82,
                is_monetized=True,
            )
            deal.compute_discount()
            self.assertFalse(storage.is_seen(deal))
            storage.record_published(deal)
            storage.save()

            reloaded = DealStorage(tmp_path / "state.json")
            self.assertTrue(reloaded.is_seen(deal))
            self.assertEqual(len(reloaded.get_published_deals()), 1)

            index = generate_site(reloaded.get_published_deals(), self.settings, tmp_path / "docs")
            self.assertTrue(index.exists())
            html_txt = index.read_text(encoding="utf-8")
            self.assertIn("UGREEN Cargador 65W GaN", html_txt)
            self.assertIn("Afiliado de Amazon", html_txt)

    def test_smart_hashtags_and_facebook_photo_caption(self) -> None:
        deal = Deal(
            deal_id="d_tags",
            title="COSORI Freidora de Aire 5.5L Turbo Blaze",
            source_name="test",
            original_url="https://www.amazon.es/dp/B07N8N6C85",
            merchant="Amazon",
            asin="B07N8N6C85",
            price=69.99,
            old_price=149.99,
            category="hogar_cocina",
            category_label="Hogar y Cocina",
            category_emoji="🏠",
            is_monetized=True,
        )
        deal.compute_discount()
        monetize_deal(deal, self.settings, resolve_redirects=False)

        yt_tags = build_smart_hashtags(deal, self.settings, platform="youtube_api")
        self.assertIn("cosori", yt_tags)
        self.assertIn("freidoradeaire", yt_tags)
        self.assertIn("cholloamazon", yt_tags)
        self.assertIn("minimohistorico", yt_tags)
        self.assertLessEqual(len(yt_tags), 15)

        script = build_short_script(deal, self.settings)
        self.assertIn("#cosori", script["youtube_description"])
        self.assertIn("#shorts", script["youtube_description"])
        self.assertIn("freidoradeaire", script["youtube_tags"])

        fb_caption = build_facebook_photo_caption(deal, self.settings)
        self.assertIn("https://www.amazon.es/dp/B07N8N6C85", fb_caption)
        self.assertIn("#cosori", fb_caption)
        self.assertIn("#freidoradeaire", fb_caption)

    def test_fb_photo_rate_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = DealStorage(Path(tmp) / "state.json")
            self.assertTrue(storage.can_post_fb_photo(45))
            storage.mark_fb_photo_posted()
            self.assertFalse(storage.can_post_fb_photo(45))
            self.assertEqual(storage.data["stats"]["total_fb_photos"], 1)

    def test_repair_encoded_question_mark_in_amazon_url(self) -> None:
        deal = Deal(
            deal_id="d_enc",
            title="BAD PEOPLE Conjunto Completo",
            source_name="test",
            original_url="https://www.amazon.es/s%3Fk%3DBAD%2BPEOPLE%2BConjunto%2BCompleto",
        )
        monetize_deal(deal, self.settings, resolve_redirects=False)
        self.assertIn("https://www.amazon.es/s?k=", deal.affiliate_url)
        self.assertNotIn("%3F", deal.affiliate_url)
        self.assertIn("tag=radarchollo-21", deal.affiliate_url)

    def test_short_category_rotation_and_yt_quota(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            storage = DealStorage(Path(tmp) / "state.json")
            d1 = Deal(
                deal_id="d_hogar",
                title="Cafetera Top",
                source_name="test",
                original_url="https://www.amazon.es/dp/B000000001",
                merchant="Amazon",
                price=49.0,
                old_price=120.0,
                discount_pct=59,
                image_url="https://example.com/1.jpg",
                category="hogar_cocina",
                score=95,
                is_monetized=True,
            )
            d2 = Deal(
                deal_id="d_tech",
                title="Auriculares Top",
                source_name="test",
                original_url="https://www.amazon.es/dp/B000000002",
                merchant="Amazon",
                price=39.0,
                old_price=95.0,
                discount_pct=59,
                image_url="https://example.com/2.jpg",
                category="tecnologia_gaming",
                score=92,
                is_monetized=True,
            )
            storage.record_published(d1)
            storage.record_published(d2)
            storage.data["stats"]["last_short_category"] = "hogar_cocina"
            picked = storage.pick_best_deal_for_short(preferred_min_discount=60)
            self.assertIsNotNone(picked)
            self.assertEqual(picked.deal_id, "d_tech")

            # Deduplicación estricta por ASIN: marcar d_tech también bloquea otro deal_id con el mismo ASIN
            d2.asin = "B000000002"
            d2_dup = Deal(
                deal_id="d_tech_dup",
                title="Auriculares Top (otro feed)",
                source_name="other_feed",
                original_url="https://www.amazon.es/dp/B000000002",
                merchant="Amazon",
                asin="B000000002",
                price=39.0,
                old_price=95.0,
                discount_pct=59,
                image_url="https://example.com/2.jpg",
                category="tecnologia_gaming",
                score=99,
                is_monetized=True,
            )
            storage.record_published(d2)
            storage.record_published(d2_dup)
            storage.mark_short_generated("d_tech")
            next_pick = storage.pick_best_deal_for_short(preferred_min_discount=60)
            self.assertIsNotNone(next_pick)
            self.assertEqual(next_pick.deal_id, "d_hogar")

            for _ in range(6):
                self.assertTrue(storage.can_upload_youtube_today(6))
                storage.record_youtube_upload_today()
            self.assertFalse(storage.can_upload_youtube_today(6))

            # Cupo diario estricto de 3 chollos TOP/día
            self.assertEqual(storage.remaining_deals_quota_today(3), 3)
            for _ in range(3):
                storage.record_deal_published_today()
            self.assertEqual(storage.remaining_deals_quota_today(3), 0)

    def test_top_gate_accepts_mega_discount_without_temp(self) -> None:
        deal = Deal(
            deal_id="d_mega60",
            title="COSORI Freidora de Aire 5.5L",
            source_name="test",
            original_url="https://www.amazon.es/dp/B07N8N6C85",
            price=55.0,
            old_price=139.99,
            image_url="https://example.com/cosori.jpg",
        )
        monetize_deal(deal, self.settings, resolve_redirects=False)
        ok, reason = classify_and_score(deal, self.settings, source_weight=16)
        self.assertTrue(ok, reason)
        self.assertGreaterEqual(deal.discount_pct or 0, 55)


if __name__ == "__main__":
    unittest.main()
