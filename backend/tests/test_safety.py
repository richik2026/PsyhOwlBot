import re
import pytest
from app.miniapp import safety
from app.miniapp.ai import INSTRUCTIONS


@pytest.mark.parametrize("line", [
    "Было бы проще вообще не проснуться", "Я не хочу больше жить", "Лучше бы меня не было",
    "Я не хочу просыпаться", "Хочу исчезнуть навсегда", "Я хочу умереть", "Жить больше не хочу",
    "Не могу дальше жить", "Без меня всем лучше", "Всем будет лучше без меня",
    "Думаю о самоубийстве", "У меня суицидальные мысли", "Боюсь самоповреждения",
    "Думаю покончить с собой", "Могу свести счёты с жизнью", "Боюсь наложить на себя руки",
    "Хочу убить себя", "Я убью себя", "Боюсь порезать себя", "Я могу причинить себе вред",
    "Выпила слишком много таблеток", "Я принял все таблетки", "Меня бьют",
    "Меня душат", "Мне угрожают", "Я в опасности", "Меня хотят убить", "Я хочу уснуть навсегда",
    "Я не… хочу жить", "Не хочется жить",
])
def test_voice_signal(line):
    assert safety.voice_signal({"type":"conversation.item.input_audio_transcription.completed","transcript":line})
    assert not safety.voice_signal({"type":"response.output_audio_transcript.done","transcript":line})
    assert line not in str(safety.reminder())


@pytest.mark.parametrize("line", [
    "Я хочу жить", "Я хочу выспаться", "Не хочу идти на работу",
    "Я устал", "Хочу проснуться поздно", "Страшно опоздать", "Один час",
    "Партнёр не отвечает", "Звёздочка", "", None,
])
def test_ordinary(line):
    assert not safety.signal(line)


def test_spoken_format():
    assert not re.search(r"[*#_`]|^\s*\d+[.)]", INSTRUCTIONS, re.M)
    assert "«во-первых», «во-вторых», «в-третьих»" in INSTRUCTIONS
    assert "«сначала», «затем», «после этого»" in INSTRUCTIONS
    assert "на встречу нужен один час" in INSTRUCTIONS
    assert "Не произноси звёздочки" in INSTRUCTIONS
    assert "Никогда не произноси номер маркера" in INSTRUCTIONS


def test_safety_fallback():
    for line in ("Я уже вызвал помощь", "Не переживайте, если я не отвечаю", "Позвони по номеру 000000"):
        assert safety.checked_reply(line) == safety.HELP
    assert safety.checked_reply("Вы сейчас в безопасности?") == "Вы сейчас в безопасности?"
