from pathlib import Path


def test_static_ui_uses_persisted_shopping_api_contract():
    app_js = Path(__file__).parents[3] / "ui" / "app.js"
    source = app_js.read_text(encoding="utf-8")

    assert '"shopping_client_id"' in source
    assert '"recipe_cart"' not in source
    assert '"X-Client-ID"' in source
    assert "/shopping-list/entries" in source
    assert "/shopping-list/calculate" in source
