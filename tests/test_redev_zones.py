"""주변 정비구역 — 지어낸 도형만 쓴다 (네트워크 없음)."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import redev_zones as Z

LAT, LNG = 37.5, 127.0
DLAT, DLNG = 1 / 110540, 1 / (111320 * 0.7933533)     # 1m (위도 37.5도)


def square(east, north, size=100):
    """본건에서 동쪽 east m, 북쪽 north m에 왼쪽 아래 꼭짓점이 있는 size m 네모"""
    x, y = LNG + east * DLNG, LAT + north * DLAT
    w, h = size * DLNG, size * DLAT
    return {'type': 'Polygon', 'coordinates': [[[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]]}


def feat(name, geom):
    return {'geometry': geom, 'properties': {'dgm_nm': name}}


class TestRedevZones(unittest.TestCase):
    def test_kind(self):
        self.assertEqual([Z.kind_of(n) for n in ('화곡1주택재건축정비구역', '신정4재정비촉진구역 지구단위계획구역', '신월7동 1구역 주택정비형 재개발구역',
                                                  '신정재정비촉진지구 존치관리구역', '○○동 모아타운', '○○ 가로주택정비사업')],
                         ['재건축', '재정비촉진', '재개발', '존치관리(정비 제외)', '모아타운', '소규모정비'])

    def test_filter_sort_distance(self):
        fs = [feat('가나 재개발구역', square(1000, 0)),                    # 경계까지 1000m
              feat('다라 재건축정비구역', square(300, 0)),                 # 300m
              feat('마바 지구중심 지구단위계획구역', square(100, 0)),       # 정비 아님 → 빠짐
              feat('용산공원정비구역', square(50, 0)),                     # 공원 → 빠짐
              feat('사아 재정비촉진지구 존치관리구역', square(10, 0)),      # 가깝지만 존치 → 맨 뒤
              feat('자차 재개발구역', square(2500, 0)),                    # 2km 밖 → 빠짐
              feat('카타 재건축정비구역', square(-50, -50))]               # 본건이 구역 안 → 0
        zs = Z.zones_of(fs, LAT, LNG)
        self.assertEqual([z['name'] for z in zs], ['카타 재건축정비구역', '다라 재건축정비구역', '가나 재개발구역', '사아 재정비촉진지구 존치관리구역'])
        self.assertEqual(zs[0]['dist'], 0)
        self.assertAlmostEqual(zs[1]['dist'], 300, delta=3)
        self.assertAlmostEqual(zs[2]['dist'], 1000, delta=5)

    def test_same_name_merged(self):
        zs = Z.zones_of([feat('가나 재개발구역', square(500, 0)), feat('가나 재개발구역', square(200, 0))], LAT, LNG)
        self.assertEqual(len(zs), 1)
        self.assertEqual(len(zs[0]['rings']), 2)
        self.assertAlmostEqual(zs[0]['dist'], 200, delta=3)

    def test_dist_txt(self):
        self.assertEqual([Z.dist_txt(d) for d in (0, 347, 999, 1296)], ['구역 안', '350m', '1000m', '1.3km'])

    def test_wanted_and_no_key(self):
        self.assertTrue(Z.wanted({'meta': {'type': '아파트'}}))
        self.assertFalse(Z.wanted({'region': {'zoneMap': False}}))
        self.assertEqual(Z.fill({'auction': {'lat': LAT, 'lng': LNG}}, None), (None, []))

    def test_view_fits(self):
        zs = Z.zones_of([feat('가나 재개발구역', square(1500, 1000)), feat('다라 재건축정비구역', square(-1500, -1000))], LAT, LNG)
        (clat, clng), zoom = Z.view_of(LAT, LNG, zs)
        self.assertTrue(Z.ZMIN <= zoom <= Z.ZMAX)
        self.assertAlmostEqual(clat, LAT, delta=0.002)


if __name__ == '__main__':
    unittest.main()
