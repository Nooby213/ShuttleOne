"""Vocabulary of badminton shops, read by the matching."""

# Code to every way a shop writes the brand. The first one is shown.
BRANDS: dict[str, tuple[str, ...]] = {
    "yonex": ("요넥스", "YONEX"),
    "victor": ("빅터", "VICTOR"),
    "li-ning": ("리닝", "LI-NING", "LINING"),
    "apacs": ("아펙스", "APACS"),
    "mizuno": ("미즈노", "MIZUNO"),
    "redson": ("레드썬", "REDSON"),
    "kawasaki": ("가와사키", "KAWASAKI"),
    "fleet": ("플리트", "FLEET"),
    "jnice": ("제이나이스", "JNICE"),
    "ascending": ("어센딩", "ASCENDING"),
    "xtrm": ("익스트림", "XTRM"),
    "xtry": ("익스트리", "XTRY", "EXTRE"),
    "flexpower": ("플렉스파워", "FLEXPOWER", "FLEX POWER"),
    "powermax": ("파워맥스", "POWERMAX", "POWER MAX"),
    "gosen": ("고센", "GOSEN"),
    "jubong": ("주봉", "JUBONG", "TJB"),
    "technist": ("테크니스트", "TECHNIST"),
    "ryder": ("라이더", "RYDER", "RIDER"),
    "adidas": ("아디다스", "ADIDAS"),
    "kizuna": ("키즈나", "KIZUNA"),
    "taan": ("TAAN", "탄"),
    "maxx": ("맥스", "MAXX", "MAX"),
}

# Shops that put their own name where the brand belongs.
NOT_BRANDS = frozenset({"배드민턴매니아", "배드민턴마켓"})

SYNONYMS: dict[str, str] = {
    "아스트록스": "astrox",
    "나노플레어": "nanoflare",
    "나노레이": "nanoray",
    "아크세이버": "arcsaber",
    "넥스테이지": "nextage",
    "트러스터": "thruster",
    "브레이브소드": "bravesword",
    "소드": "bravesword",
    "아우라스피드": "auraspeed",
    "제트스피드": "jetspeed",
    "드라이브x": "drivex",
    "메테오": "meteor",
    "미티어": "meteor",
    "엑스포스": "axforce",
    "블레이드x": "bladex",
    "블라덱스": "bladex",
    "하버텍": "halbertec",
    "할베르텍": "halbertec",
    "테크토닉": "tectonic",
    "윈드스톰": "windstorm",
    "프로": "pro",
    "투어": "tour",
    "게임": "game",
    "플레이": "play",
    "라이트": "light",
    "울트라": "ultra",
    "플러스": "plus",
    "포스": "force",
    "맥스": "max",
    "클리어": "clear",
    "파워": "power",
    "파이어": "fire",
    "하이퍼": "hyper",
    "노바": "nova",
    "엣지": "edge",
    "헤라": "hera",
    "카이만": "caiman",
    "유닉스": "unix",
    "나노": "nano",
    "티타늄": "titanium",
    "울티맥스": "ultimax",
    "에어로바이트": "aerobite",
    "에어로소닉": "aerosonic",
    "스카이아크": "skyarc",
    "부스트": "boost",
    "라이조닉": "ryzonic",
    "지톤": "gtone",
    "g-tone": "gtone",
    "지투어": "gtour",
    "g-tour": "gtour",
    "지프로": "gpro",
    "g-pro": "gpro",
    "엑스볼트": "exbolt",
    "커브": "curve",
    "엑티브": "active",
    "액티브": "active",
    "테크콕": "techcock",
    "세대": "gen",
}

# ruff: noqa: SIM905 - a word list reads better than hundreds of quotes
COLORS = frozenset(
    """
    화이트 블랙 레드 블루 그린 핑크 퍼플 실버 골드 그레이 옐로우 옐로 오렌지 민트 네이비 바이올렛
    스카이 스카이블루 라이트블루 라이트그레이 라이트핑크 라이트그린 다크네이비 다크그레이 딥그린
    블루그린 민트그린 라벤더 시안 체리핑크 미스트민트 미스트 살몬 애쉬 와인 와인핑크 로즈골드
    아이보리 베이지 브라운 퓨어화이트 샤인블랙 트와일라잇 라일락 코랄 형광 흰색 색상
    체리블라썸 블라썸 벚꽃 라임 엠버 노랑 루비 터쿠아즈 터쿼이즈 마젠타 미드나이트
    white black red blue green pink purple silver gold gray grey yellow orange mint navy violet
    """.split()
)

# Words that say more about the colour after them, such as 로얄 블루. Alone they may be a model.
SHADES = frozenset(
    """
    로얄 로즈 샴페인 파티나 티파니 브라이트 솔리드 터콰이즈 아이스 크리스탈 네온 파스텔 펄 딥 핫
    코발트 메탈 메탈릭 체리 내츄럴 베이비 다크 플래시 플래쉬
    """.split()
)

FILLER = frozenset(
    """
    배드민턴라켓 배드민턴 라켓 채 풀카본 카본 풀 우븐소재 소재
    선수용 동호인용 동호인 입문자 입문자용 입문용 중급자 중급자용 상급자 상급자용 초보자용
    학생 학생용 방과후 방과후수업 수업 레저용 레슨 클럽 동호회 게임용 시합용 연습용 사계절 사계절용
    가벼운 경량 초경량 공격형 스피드형 밸런스형 올라운드 올라운드형 수비형 컨트롤형 공격 파워형
    신상 최신형 신형 추천 한정판 정품 새상품 선수 콜라보
    배드민턴스트링 스트링 거트 줄 롤 롤스트링 롤거트 라켓줄 배드민턴거트
    셔틀콕 공 배드민턴공 인조셔틀콕 배드민턴셔틀콕
    거위 거위털 거위깃털 오리 오리털 오리깃털 깃털 탈색
    나일론셔틀콕 난타 난타용 연습 야외용 경기용 겨울용 공인구 지정구 동호인게임
    넘버원 넘버파이브 넘버세븐 셔터시리즈
    전용 풀케이스 케이스 커버포함 대만산
    초보자 배드민턴채 국가대표 빅토르 악셀센
    안세영 이현일 데모
    """.split()
)

# "동호인 게임" is for whom a shuttlecock is. On a racket 게임 is part of the name.
SHUTTLECOCK_FILLER = frozenset({"게임"})
