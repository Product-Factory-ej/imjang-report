"""지도 배경 그림 기본 설정 — 브이월드 기본 키는 이 한 곳에만 둔다.

고르는 규칙(basemap.pick): 환경변수 VWORLD_KEY > VWORLD_DEFAULT_KEY > NAVER_MAP_CLIENT_ID · SECRET > 구글.
키 값은 출력 · 오류 · 보고서 어디에도 쓰지 않는다 (basemap.Provider.mask).
"""

VWORLD_DEFAULT_KEY = '347AC715-037D-417E-B015-E3FE53A362A9'   # 브이월드 개발키 — 2027년 5월 만료, 연장 · 운영키 전환은 docs/map-key.md
