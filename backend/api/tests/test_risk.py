from django.test import SimpleTestCase
from api.risk import classify, recommend
from api.services import sample_checkpoints

class ClassifyTests(SimpleTestCase):
    def test_wind_bands(self):
        cases = [(10,"Low"),(24.9,"Low"),(25,"Moderate"),(34,"Moderate"),
                 (35,"High"),(44,"High"),(45,"Severe"),(54,"Severe"),(55,"No Travel"),(70,"No Travel")]
        for wind, expected in cases:
            self.assertEqual(classify(wind,0,0,10000), expected, wind)
    def test_rain_bands(self):
        cases = [(0.05,"Low"),(0.10,"Moderate"),(0.25,"High"),(0.50,"Severe"),(1.00,"Severe"),(1.01,"No Travel")]
        for rain, expected in cases:
            self.assertEqual(classify(0,rain,0,10000), expected, rain)
    def test_snow_bands(self):
        cases = [(0.4,"Low"),(0.5,"Moderate"),(1.0,"High"),(2.0,"Severe"),(3.0,"Severe"),(3.1,"No Travel")]
        for snow, expected in cases:
            self.assertEqual(classify(0,0,snow,10000), expected, snow)
    def test_load_rules(self):
        self.assertEqual(classify(50,0,0,30001), "No Travel")   # 45-54 + >30k
        self.assertEqual(classify(50,0,0,30000), "Severe")
        self.assertEqual(classify(40,0,0,40001), "Severe")      # 35-44 + >40k
        self.assertEqual(classify(40,0,0,40000), "High")
        self.assertEqual(classify(60,0,0,0), "No Travel")       # any load
    def test_worst_condition_wins(self):
        self.assertEqual(classify(10,0.6,0,10000), "Severe")
        self.assertEqual(classify(30,0,2.5,10000), "Severe")

class RecommendTests(SimpleTestCase):
    def route(self, **kw):
        base = dict(no_travel_miles=0, severe_miles=0, high_miles=0, avg_risk=0, duration_min=60)
        return {**base, **kw}
    def test_ordering(self):
        fast_risky = self.route(severe_miles=10, duration_min=30)
        slow_safe = self.route(severe_miles=0, high_miles=5, duration_min=120)
        self.assertIs(recommend([fast_risky, slow_safe]), slow_safe)
        a = self.route(high_miles=5, avg_risk=2, duration_min=30)
        b = self.route(high_miles=5, avg_risk=1, duration_min=90)
        self.assertIs(recommend([a, b]), b)
        c = self.route(avg_risk=1, duration_min=90)
        d = self.route(avg_risk=1, duration_min=60)
        self.assertIs(recommend([c, d]), d)
        e = self.route(no_travel_miles=5, duration_min=30)
        f = self.route(severe_miles=50, duration_min=90)
        self.assertIs(recommend([e, f]), f)

class SamplingTests(SimpleTestCase):
    def test_checkpoints_every_25_miles(self):
        # ~69 miles east along equator-ish line (1 degree lon ~ 69 mi)
        geometry = [[0.0, 0.0], [1.0, 0.0]]
        total_m = 111195
        cps = sample_checkpoints(geometry, total_m, 25)
        self.assertEqual([c["mile"] for c in cps], [0.0, 25.0, 50.0, 69.1])
