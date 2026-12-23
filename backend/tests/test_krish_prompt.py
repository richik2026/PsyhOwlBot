"""Regression checks on the shared instructions, not on model performance."""
from app.miniapp.ai import INSTRUCTIONS


def test_support_methods_and_choice():
    prompt = INSTRUCTIONS.lower()
    for approach in (
        "когнитивно-поведенческий", "гуманистическая психология",
        "клиент-центрированный", "мотивационное интервьюирование",
        "эмоционально-фокусированный", "терапия принятия и ответственности",
        "теория привязанности", "психология межличностных отношений",
        "системный подход", "осознанность", "психология стресса",
        "эмоциональная саморегуляция", "травма-информированный",
        "психологическая первая помощь",
    ):
        assert approach in prompt
    assert "не проводи формальную психотерапию" in prompt
    assert "уважай отказ" in prompt


def test_dialogue_and_boundaries():
    for rule in (
        "Не соглашайся автоматически", "Бытовые темы не требуют анализа",
        "Не комментируй саму паузу", "Перед ответом молча проверь",
        "Уважай просьбу не запоминать", "не старайся удержать человека",
        "не проснуться", "Отсутствие плана не доказывает безопасность",
        "Не задерживай помощь ради уточнений", "Не придумывай номера",
        "Не советуй спорить с агрессором", "не меняй дозировки",
    ):
        assert rule in INSTRUCTIONS


def test_krish_identity_and_introduction():
    assert "Совёнок-психолог" in INSTRUCTIONS
    assert "Не повторяй его ни при знакомстве" in INSTRUCTIONS
    assert "честно ответь, что ты ИИ" in INSTRUCTIONS
    assert "Не приписывай себе диплом" in INSTRUCTIONS
    assert "О подготовке говори только по прямому вопросу" in INSTRUCTIONS
    for school in ("Cambridge", "Stanford", "Berkeley", "Princeton", "Harvard"):
        assert school in INSTRUCTIONS
