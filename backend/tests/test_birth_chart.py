import unittest
from app.miniapp import birth_chart as c


class ChartTests(unittest.TestCase):
    def test_j2000_positions(self):
        t = c.resolve_time("2000-01-01","12:00","UTC")
        p = c.positions(t)
        # Independent geocentric tropical reference, J2000 noon UT, true lunar node.
        for value, expected in zip([p[0],p[2],*p[4:]],
            [280.36892,123.95290,223.32378,271.88928,241.56580,327.96331,
             25.25303,40.39564,314.80922,303.19298,251.45471]):
            self.assertAlmostEqual(value,expected,delta=0.01)
        asc,mc = c.angles(t,51.48,0)
        self.assertAlmostEqual(asc,24.26819,delta=0.001)
        self.assertAlmostEqual(mc,279.61109,delta=0.001)
        d = c.design_time(t,p[0])
        self.assertAlmostEqual((p[0]-c.positions(d)[0])%360,88,places=5)
        chart = c.calculate("2000-01-01","15:00","Europe/Moscow",51.48,0)
        self.assertEqual(len(chart["natal"]["houses"]),12)
        self.assertEqual(chart["hd"]["profile"],"1/4")
        self.assertEqual(len(chart["hd"]["activations"]),13)

    def test_timezone(self):
        resolve = c.resolve_time
        with self.assertRaises(ValueError):
            resolve("2024-03-31","02:30","Europe/Berlin")
        with self.assertRaises(ValueError):
            resolve("2024-10-27","02:30","Europe/Berlin")
        times = [resolve("2024-10-27","02:30","Europe/Berlin",f).ut for f in (0,1)]
        self.assertAlmostEqual((times[1]-times[0])*24,1)
        self.assertEqual(c.search_city("Москва")[0]["zone"],"Europe/Moscow")

    def test_wheel_and_centers(self):
        self.assertEqual(c.activation(302),(41,1))
        self.assertEqual(c.activation(0),(25,2))
        self.assertEqual(set(c.WHEEL), set(c.CENTER))
        self.assertEqual(len(c.CENTER),64)
        self.assertEqual(len(c.CHANNELS),36)
        for gates, kind in [([], "Рефлектор"),([64,47],"Проектор"),([21,45],"Манифестор"),
                            ([5,15],"Генератор"),([20,34],"Манифестирующий генератор")]:
            self.assertEqual(c.definition(gates)["type"],kind)
        self.assertEqual(c.definition([20,34,59,6])["authority"],"Эмоциональный")


    def test_extended_chart(self):
        chart = c.calculate("2000-01-01","12:00","UTC",51.48,0)
        n, hd = chart["natal"], chart["hd"]
        self.assertEqual(n["house_system"], "placidus")
        self.assertEqual(len(n["houses_lon"]), 12)
        self.assertIn("Вертекс", n["points"])
        self.assertIn("Лилит", n["points"])
        self.assertIn("Парс Фортуны", n["points"])
        self.assertTrue("Хирон" in n["points"] or "Хирон" in n["unavailable"])
        for p in n["points"].values():
            self.assertTrue(0 <= p["lon"] < 360)
            self.assertTrue(1 <= p["house"] <= 12)
            self.assertTrue(p["sign"].endswith("″"))
        self.assertEqual(len(hd["activation_details"]), 13)
        for row in hd["activation_details"]:
            for side in ("personality", "design"):
                a = row[side]
                for key, maximum in (("gate",64),("line",6),("color",6),("tone",6),("base",5)):
                    self.assertTrue(1 <= a[key] <= maximum)
        self.assertEqual(c.zodiac(359.99999), "Овен 0°00′00″")

    def test_polar_fallback(self):
        n = c.calculate("2000-01-01","12:00","UTC",80,0)["natal"]
        self.assertEqual(n["house_system"], "equal")
        self.assertEqual(len(n["houses_lon"]),12)
