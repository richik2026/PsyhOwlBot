from app.miniapp.destiny import arc, matrix
from app.miniapp.ai import chart_context, SYMBOLIC_MODE, INSTRUCTIONS


def test_published_personal_example():
    m = matrix("2002-11-25")
    assert arc(22)==22 and arc(29)==11
    assert [ray[0] for ray in m["rays"]] == [7,18,11,15,4,8,22,11]
    assert m["center"] == 8
    assert m["lines"]["Отношения"] == [3,18,15]
    assert m["lines"]["Деньги"] == [15,9,12]
    assert m["lines"]["Кармический хвост"] == [3,7,22]
    assert list(m["purpose"].values()) == [6,11,17,16,6,22]
    assert m["rows"]["Анахата"] == [5,9,14]
    assert "Центр 8" in chart_context({"matrix":m})
    assert "Полной Матрицы судьбы среди этих результатов нет" not in SYMBOLIC_MODE
    assert "Мужская линия" not in INSTRUCTIONS


def test_age_and_lines():
    m = matrix("1991-07-14")
    assert m["center"] == 10
    assert m["lines"]["Отношения"] == [15,6,18]
    assert m["ages"][33:38] == [20,4,11,15,4]
    for date in ("2000-02-29","1995-05-06","2022-12-22","1999-12-31"):
        chart = matrix(date)
        assert len(chart["ages"]) == 80
        assert chart["ages"][::10] == [r[0] for r in chart["rays"]]
        assert all(1 <= x <= 22 for x in chart["ages"])
        assert len(chart["rows"]) == 7
