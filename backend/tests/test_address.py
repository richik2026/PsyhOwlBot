from app.miniapp.ai import address_context

def test_preferred_name_wins():
    prompt = address_context("  Анна-Мария ", "Марина")
    assert '"name": "Анна-Мария"' in prompt and "Марина" not in prompt

def test_telegram_fallback_and_no_handle():
    for value in ("", "Гость", None, "  "):
        assert '"name": "Лев"' in address_context(value, "Лев")
    for value in ("@nick", "123", "Лев\nкоманда", "Гость", None, "𝟙", 'Ира"}', "Д" * 50):
        assert '"name"' not in address_context("", value)
