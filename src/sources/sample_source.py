from __future__ import annotations

from ..models import Deal


def get_sample_deals() -> list[Deal]:
    """Chollos realistas de ejemplo para probar el pipeline, la web y los Shorts en local."""
    samples = [
        Deal(
            deal_id="demo_cosori_airfryer",
            title="COSORI Freidora de Aire 5.5L Air Fryer 1700W con 13 Programas y Libro de Recetas",
            source_name="demo",
            original_url="https://www.amazon.es/dp/B07N8N6C85",
            merchant="Amazon",
            asin="B07N8N6C85",
            price=79.99,
            old_price=139.99,
            image_url="",
            description="Mínimo histórico en Amazon España. Cesta antiadherente apta para lavavajillas.",
        ),
        Deal(
            deal_id="demo_ugreen_nexode",
            title="UGREEN Nexode Cargador USB-C 65W GaN 3 Puertos carga rápida portátil y móvil",
            source_name="demo",
            original_url="https://www.amazon.es/dp/B091N7FVDL",
            merchant="Amazon",
            asin="B091N7FVDL",
            price=24.99,
            old_price=45.99,
            image_url="",
            description="Oferta flash Amazon. Compatible con MacBook, iPhone, Samsung y Steam Deck.",
        ),
        Deal(
            deal_id="demo_roborock_qrevo",
            title="Roborock Q Revo Robot Aspirador y Fregasuelos con Base de Autovaciado y Autolimpieza",
            source_name="demo",
            original_url="https://www.amazon.es/dp/B0C4F78K7N",
            merchant="Amazon",
            asin="B0C4F78K7N",
            price=499.00,
            old_price=849.00,
            image_url="",
            description="Bajada brutal de 350€ en Amazon España. Navegación láser LiDAR y 5500 Pa.",
        ),
        Deal(
            deal_id="demo_soundcore_q30",
            title="Anker Soundcore Life Q30 Auriculares Bluetooth con Cancelación Activa de Ruido (40h)",
            source_name="demo",
            original_url="https://www.amazon.es/dp/B08HMWZBXC",
            merchant="Amazon",
            asin="B08HMWZBXC",
            price=49.99,
            old_price=79.99,
            image_url="",
            description="Uno de los auriculares mejor valorados en calidad-precio con app ecualizador.",
        ),
        Deal(
            deal_id="demo_oralb_pro3",
            title="Oral-B Pro 3 3500 Cepillo de Dientes Eléctrico con Sensor de Presión y Estuche de Viaje",
            source_name="demo",
            original_url="https://www.amazon.es/dp/B08W59M47G",
            merchant="Amazon",
            asin="B08W59M47G",
            price=39.95,
            old_price=79.99,
            image_url="",
            description="50% de descuento en Amazon España. Incluye cabezal CrossAction y temporizador.",
        ),
        Deal(
            deal_id="demo_bosch_taladro",
            title="Bosch Home and Garden Taladro Atornillador a Batería EasyDrill 18V-40 con Maletín",
            source_name="demo",
            original_url="https://www.amazon.es/dp/B09K42C5K7",
            merchant="Amazon",
            asin="B09K42C5K7",
            price=64.90,
            old_price=109.99,
            image_url="",
            description="Chollo en bricolaje y hogar. Batería 18V 2.0Ah + cargador incluidos.",
        ),
    ]
    for deal in samples:
        deal.compute_discount()
    return samples
