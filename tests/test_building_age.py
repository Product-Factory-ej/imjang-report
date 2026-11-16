"""건물 노후도 분류 테스트 — 지어낸 도형만 쓴다 (네트워크 없음)."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import building_age as B


def box(x, y, w=0.0002, h=0.0002):
    return {'type': 'Polygon', 'coordinates': [[[x, y], [x + w, y], [x + w, y + h], [x, y + h], [x, y]]]}


def new(x, y, floors, rd='가나로1길', no='1', geom=None):
    return {'geometry': geom or box(x, y), 'properties': {'gro_flo_co': str(floors), 'rd_nm': rd, 'buld_no': no}}


def old(x, y, floors, day, geom=None):
    return {'geometry': geom or box(x, y), 'properties': {'grnd_flr': str(floors), 'useapr_day': day}}


class TestBuildingAge(unittest.TestCase):
    def test_bands(self):
        self.assertEqual([B.band_of(a) for a in (35, 30, 25, 12, 5, -1, None)], [0, 0, 1, 2, 3, 3, 4])

    def test_classify(self):
        spbd = [new(127.0, 37.5, 3), new(127.001, 37.5, 6), new(127.002, 37.5, 4), new(127.003, 37.5, 15), new(127.004, 37.5, 2)]
        info = [old(127.0, 37.5, 3, '19900101'),          # 그대로 → 36년
                old(127.001, 37.5, 2, '19780704'),        # 2층 → 6층: 다시 지음
                                                          # 127.002: 옛 기록 없음 → 신축
                old(127.003, 37.5, 25, '20020101'),       # 아파트(10층 이상)는 층수 차이로 신축을 가리지 않음 → 24년
                old(127.004, 37.5, 2, '')]                # 날짜 없음 · 층수 같음 → 정보 없음
        ages = [a for _, _, a in B.classify(spbd, info, 2026)]
        self.assertEqual(ages, [36, -1, -1, 24, None])

    def test_prefers_dated_record(self):
        spbd = [new(127.0, 37.5, 6)]
        info = [old(127.0, 37.5, 6, ''), old(127.0, 37.5, 6, '20140418')]
        self.assertEqual(B.classify(spbd, info, 2026)[0][2], 12)

    def test_l_shape_matches(self):
        # ㄱ자 건물: 무게중심이 건물 밖이어도 안쪽 점으로 옛 기록을 찾는다
        L = {'type': 'Polygon', 'coordinates': [[[0, 0], [10, 0], [10, 1], [1, 1], [1, 10], [0, 10], [0, 0]]]}
        scale = lambda g: {'type': 'Polygon', 'coordinates': [[[127 + x * 1e-4, 37.5 + y * 1e-4] for x, y in g['coordinates'][0]]]}
        self.assertEqual(B.classify([new(0, 0, 12, geom=scale(L))], [old(0, 0, 12, '20000101', geom=scale(L))], 2026)[0][2], 26)

    def test_find_self_by_road_address(self):
        items = B.classify([new(127.0, 37.5, 4, '가나로1길', '3'), new(127.001, 37.5, 6, '가나로1길', '71-18')], [], 2026)
        me = B.find_self(items, {'auction': {'roadAddress': '서울특별시 가나구 가나로1길 71-18, 가나빌 6층', 'lat': 37.5, 'lng': 127.0}})
        self.assertEqual(me[0]['properties']['buld_no'], '71-18')

    def test_wanted(self):
        self.assertTrue(B.wanted({'meta': {'type': '빌라'}}))
        self.assertFalse(B.wanted({'meta': {'type': '아파트'}}))
        self.assertTrue(B.wanted({'meta': {'type': '아파트'}, 'region': {'ageMap': True}}))
        self.assertFalse(B.wanted({'meta': {'type': '빌라'}, 'region': {'ageMap': False}}))

    def test_no_key_no_map(self):
        self.assertEqual(B.fill({'meta': {'type': '빌라'}, 'auction': {'lat': 37.5, 'lng': 127.0}}, None), (None, []))


if __name__ == '__main__':
    unittest.main()
