"""Collapse recommendation candidates by curated TMDB film-series membership."""

from cineai.franchise_aliases import EXTRA_FRANCHISES, FRANCHISE_ALIASES

# IDs are listed in theatrical release order. Distinguish different adaptations,
# such as Nolan's Batman trilogy and the animated Dark Knight Returns.
SERIES = {
    "wizarding-world": (
        "Гарри Поттер",
        (671, 672, 673, 674, 675, 767, 12444, 12445, 259316, 338952, 338953),
    ),
    "middle-earth": (
        "Властелин колец и Хоббит",
        (120, 121, 122, 49051, 57158, 122917),
    ),
    "star-wars": (
        "Звёздные войны",
        (11, 1891, 1892, 1893, 1894, 1895, 12180, 140607, 330459, 181808, 348350, 181812, 1228710),
    ),
    "star-trek-classic": ("Звёздный путь", (152, 154, 157, 168, 172, 174, 193, 199, 200, 201)),
    "star-trek-kelvin": ("Стартрек: Новая хронология", (13475, 54138, 188927)),
    "indiana-jones": ("Индиана Джонс", (85, 87, 89, 217, 335977)),
    "matrix": ("Матрица", (603, 604, 605, 624860)),
    "john-wick": ("Джон Уик", (245891, 324552, 458156, 603692, 541671)),
    "mad-max": ("Безумный Макс", (9659, 8810, 9355, 76341, 786892)),
    "hunger-games": ("Голодные игры", (70160, 101299, 131631, 131634, 695721, 1300968)),
    "pirates": ("Пираты Карибского моря", (22, 58, 285, 1865, 166426)),
    "avengers": ("Мстители", (24428, 99861, 299536, 299534)),
    "dark-knight": ("Трилогия о Тёмном рыцаре", (272, 155, 49026)),
    "dark-knight-returns": ("Возвращение Тёмного рыцаря", (123025, 142061)),
    "back-to-future": ("Назад в будущее", (105, 165, 196)),
    "mission-impossible": ("Миссия невыполнима", (954, 955, 956, 56292, 177677, 353081, 575264, 575265)),
    "shrek": ("Шрэк", (808, 809, 810, 13394, 10192)),
    "toy-story": ("История игрушек", (862, 863, 10193, 301528, 1084244)),
    "dragons": ("Как приручить дракона", (10191, 82702, 166428)),
    "ice-age": ("Ледниковый период", (425, 950, 8355, 79218, 57800, 278154, 387893)),
    "kung-fu-panda": ("Кунг-фу Панда", (9502, 15854, 49444, 140300, 1011985)),
    "godfather": ("Крёстный отец", (238, 240, 242)),
    "terminator": ("Терминатор", (218, 280, 296, 534, 87101, 290859)),
    "alien": ("Чужой", (348, 679, 8077, 8078, 70981, 126889, 945961)),
    "predator": ("Хищник", (106, 169, 34851, 346910, 766507, 1242898)),
    "alien-vs-predator": ("Чужой против Хищника", (395, 440)),
    "cars": ("Тачки", (920, 49013, 260514)),
    "jurassic": ("Парк Юрского периода", (329, 330, 331, 135397, 351286, 507086, 1234821)),
    "spider-man": ("Человек-паук", (557, 558, 559)),
    "amazing-spider-man": ("Новый Человек-паук", (1930, 102382)),
    "spider-man-mcu": ("Человек-паук с Томом Холландом", (315635, 429617, 634649, 969681)),
    "spider-verse": ("Человек-паук: Через вселенные", (324857, 569094)),
    "deadpool": ("Дэдпул", (293660, 383498, 533535)),
    "guardians": ("Стражи Галактики", (118340, 283995, 447365)),
    "iron-man": ("Железный человек", (1726, 10138, 68721)),
    "captain-america": ("Первый мститель", (1771, 100402, 271110, 822119)),
    "thor": ("Тор", (10195, 76338, 284053, 616037)),
    "ant-man": ("Человек-муравей", (102899, 363088, 640146)),
    "x-men": ("Люди Икс", (36657, 36658, 36668, 2080, 49538, 127585, 246655, 263115)),
    "finding-nemo": ("В поисках Немо и Дори", (12, 127380)),
    "monsters-inc": ("Корпорация монстров", (585, 62211)),
    "dune-villeneuve": ("Дюна", (438631, 693134)),
    "avatar": ("Аватар", (19995, 76600, 83533)),
    "inside-out": ("Головоломка", (150540, 1022789)),
    "knives-out": ("Достать ножи", (546554, 661374, 812583)),
    "frozen": ("Холодное сердце", (109445, 330457)),
    "sonic": ("Соник в кино", (454626, 675353, 939243)),
    "top-gun": ("Топ Ган", (744, 361743)),
    "quiet-place": ("Тихое место", (447332, 520763, 762441)),
    "it": ("Оно", (346364, 474350)),
    "unbreakable": ("Неуязвимый, Сплит и Стекло", (9741, 381288, 450465)),
    "doctor-strange": ("Доктор Стрэндж", (284052, 453395)),
    "black-panther": ("Чёрная Пантера", (284054, 505642)),
    "monsterverse": ("Годзилла и Конг", (124905, 293167, 373571, 399566, 823464)),
    "wonder-woman": ("Чудо-женщина", (297762, 464052)),
    "suicide-squad": ("Отряд самоубийц и Харли Квинн", (297761, 495764, 436969)),
    "wreck-it-ralph": ("Ральф", (82690, 404368)),
    "zombieland": ("Zомбилэнд", (19908, 338967)),
    "maleficent": ("Малефисента", (102651, 420809)),
    "enola-holmes": ("Энола Холмс", (497582, 829280)),
    "equalizer": ("Великий уравнитель", (156022, 345887, 926393)),
    "happy-death-day": ("Счастливого дня смерти", (440021, 512196)),
    "kissing-booth": ("Будка поцелуев", (454983, 583083, 727745)),
    "all-the-boys": ("Всем парням, которых я любила", (466282, 565426, 614409)),
    "after": ("После", (537915, 613504, 744275, 744276, 820525)),
    "the-shining": ("Сияние и Доктор Сон", (694, 501170)),
    "fifty-shades": ("Пятьдесят оттенков", (216015, 341174, 337167)),
    "extraction": ("Эвакуация", (545609, 697843)),
    "gladiator": ("Гладиатор", (98, 558449)),
    "zootopia": ("Зверополис", (269149, 1084242)),
    "moana": ("Моана", (277834, 1241982)),
    "beetlejuice": ("Битлджус", (4011, 917496)),
    "mortal-kombat-2021": ("Мортал Комбат", (460465, 931285)),
    "devil-wears-prada": ("Дьявол носит Prada", (350, 1314481)),
    "ready-or-not": ("Я иду искать", (567609, 1266127)),
    "nobody": ("Никто", (615457, 1007734)),
    "accountant": ("Расплата", (302946, 870028)),
    "tron": ("Трон", (97, 20526, 533533)),
    "smile": ("Улыбка", (882598, 1100782)),
    "black-phone": ("Чёрный телефон", (756999, 1197137)),
    "wicked": ("Злая", (402431, 967941)),
    "twister": ("Смерч", (664, 718821)),
    "m3gan": ("М3ГАН", (536554, 1071585)),
    "terrifier": ("Ужасающий", (420634, 663712, 1034541)),
    "omen": ("Омен", (794, 437342)),
    "lilo-and-stitch": ("Лило и Стич", (11544, 20760)),
    "super-mario": ("Братья Супер Марио", (502356, 1226863)),
    "lion-king-remake": ("Король Лев и Муфаса", (420818, 762509)),
    "lake-changjin": ("Битва при Чосинском водохранилище", (779029, 928123)),
    "wandering-earth": ("Блуждающая Земля", (535167, 842675)),
    "five-nights-at-freddys": ("Пять ночей с Фредди", (507089, 1228246)),
    "little-mermaid-animation": ("Русалочка", (10144, 10898)),
    **EXTRA_FRANCHISES,
}
SERIES_BY_FILM = {film_id: key for key, (_, ids) in SERIES.items() for film_id in ids}
FAMILY_BY_FILM = {film_id: family for family, ids in FRANCHISE_ALIASES.items() for film_id in ids}
STORY_ORDER = {
    "wizarding-world": (259316, 338952, 338953, 671, 672, 673, 674, 675, 767, 12444, 12445),
    "middle-earth": (49051, 57158, 122917, 120, 121, 122),
    "star-wars": (1893, 1894, 1895, 12180, 348350, 330459, 11, 1891, 1892, 1228710, 140607, 181808, 181812),
    "john-wick": (245891, 324552, 458156, 541671, 603692),
    "hunger-games": (695721, 1300968, 70160, 101299, 131631, 131634),
    "quiet-place": (762441, 447332, 520763),
    "alien": (70981, 126889, 348, 945961, 679, 8077, 8078),
    "kingsman": (476669, 207703, 343668),
    "omen": (437342, 794),
    "wandering-earth": (842675, 535167),
    "last-warrior": (1228475, 471968, 589754, 598014),
}


def movie_lookup(ids):
    from cineai.recommender import movie_lookup as lookup

    return lookup(ids)


def recommendation_group(movie_id):
    """Use a wider family for recommendations and preserve separate timelines."""
    return FAMILY_BY_FILM.get(movie_id) or SERIES_BY_FILM.get(movie_id, int(movie_id))


def distinct_films(ids, excluded=()):
    """Keep the best ranked representative of each as-yet unrepresented family."""
    used = {recommendation_group(movie_id) for movie_id in excluded}
    for movie_id in ids:
        group = recommendation_group(movie_id)
        if group not in used:
            used.add(group)
            yield movie_id


def series_timeline(movie_id):
    key = SERIES_BY_FILM.get(movie_id)
    if not key:
        return None
    title, ids = SERIES[key]
    movies = movie_lookup(ids)
    if len(movies) < 2:
        return None
    release = sorted((movies[i] for i in ids if i in movies), key=lambda movie: movie.year or 9999)
    story = [i for i in STORY_ORDER.get(key, ()) if i in movies]
    return {"title": title, "films": release,
            "story_order": story if story and story != [movie.id for movie in release] else []}


def series_cards(ranked, *, limit=12, allowed=None, excluded=(), excluded_groups=()):
    """Use the highest ranking eligible film as cover, keeping a series in one spot."""
    blocked = set(excluded)

    def eligible(movie_id):
        return movie_id not in blocked and (allowed is None or movie_id in allowed)

    selected = []
    shown = set(excluded_groups)
    missing = set()
    for movie, reason in ranked:
        if len(selected) >= limit:
            break
        if not eligible(movie.id):
            continue
        key = SERIES_BY_FILM.get(movie.id)
        identity = recommendation_group(movie.id)
        if identity in shown:
            continue
        shown.add(identity)
        selected.append((movie, reason, key))
        if key:
            missing.update(i for i in SERIES[key][1] if i != movie.id and eligible(i))

    known = {movie.id: movie for movie, _, _ in selected}
    missing.difference_update(known)
    if missing:
        known.update(movie_lookup(sorted(missing)))

    cards = []
    for movie, reason, key in selected:
        bundle = None
        if key:
            title, ids = SERIES[key]
            films = [known[i] for i in ids if i in known and eligible(i)]
            if len(films) > 1:
                bundle = {"id": key, "title": title, "films": films}
        cards.append({"movie": movie, "reason": reason, "series": bundle})
    return cards
