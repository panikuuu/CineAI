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
        (11, 1891, 1892, 1893, 1894, 1895, 12180, 140607, 330459, 181808, 348350, 181812),
    ),
    "star-trek-classic": ("Звёздный путь", (152, 154, 157, 168, 172, 174, 193, 199, 200, 201)),
    "star-trek-kelvin": ("Стартрек: Новая хронология", (13475, 54138, 188927)),
    "indiana-jones": ("Индиана Джонс", (85, 87, 89, 217)),
    "matrix": ("Матрица", (603, 604, 605)),
    "john-wick": ("Джон Уик", (245891, 324552)),
    "mad-max": ("Безумный Макс", (9659, 8810, 9355, 76341)),
    "hunger-games": ("Голодные игры", (70160, 101299, 131631, 131634)),
    "pirates": ("Пираты Карибского моря", (22, 58, 285, 1865, 166426)),
    "avengers": ("Мстители", (24428, 99861, 299536)),
    "dark-knight": ("Трилогия о Тёмном рыцаре", (272, 155, 49026)),
    "dark-knight-returns": ("Возвращение Тёмного рыцаря", (123025, 142061)),
    "back-to-future": ("Назад в будущее", (105, 165, 196)),
    "mission-impossible": ("Миссия невыполнима", (954, 955, 956, 56292, 177677, 353081)),
    "shrek": ("Шрэк", (808, 809, 810, 13394, 10192)),
    "toy-story": ("История игрушек", (862, 863, 10193)),
    "dragons": ("Как приручить дракона", (10191, 82702)),
    "ice-age": ("Ледниковый период", (425, 950, 8355, 79218, 57800, 278154, 387893)),
    "kung-fu-panda": ("Кунг-фу Панда", (9502, 15854, 49444, 140300)),
    "godfather": ("Крёстный отец", (238, 240, 242)),
    "terminator": ("Терминатор", (218, 280, 296, 534, 87101)),
    "alien": ("Чужой", (348, 679, 8077, 8078, 126889)),
    "predator": ("Хищник", (106, 169, 34851)),
    "alien-vs-predator": ("Чужой против Хищника", (395, 440)),
    "cars": ("Тачки", (920, 49013, 260514)),
    "jurassic": ("Парк Юрского периода", (329, 330, 331, 135397, 351286)),
    "spider-man": ("Человек-паук", (557, 558, 559)),
    "amazing-spider-man": ("Новый Человек-паук", (1930, 102382)),
    "deadpool": ("Дэдпул", (293660, 383498)),
    "guardians": ("Стражи Галактики", (118340, 283995)),
    "iron-man": ("Железный человек", (1726, 10138, 68721)),
    "captain-america": ("Первый мститель", (1771, 100402, 271110)),
    "thor": ("Тор", (10195, 76338, 284053)),
    "ant-man": ("Человек-муравей", (102899, 363088)),
    "x-men": ("Люди Икс", (36657, 36658, 36668, 2080, 49538, 127585, 246655, 263115)),
    "finding-nemo": ("В поисках Немо и Дори", (12, 127380)),
    "monsters-inc": ("Корпорация монстров", (585, 62211)),
    **EXTRA_FRANCHISES,
}
SERIES_BY_FILM = {film_id: key for key, (_, ids) in SERIES.items() for film_id in ids}
FAMILY_BY_FILM = {film_id: family for family, ids in FRANCHISE_ALIASES.items() for film_id in ids}
STORY_ORDER = {
    "wizarding-world": (259316, 338952, 338953, 671, 672, 673, 674, 675, 767, 12444, 12445),
    "middle-earth": (49051, 57158, 122917, 120, 121, 122),
    "star-wars": (1893, 1894, 1895, 12180, 348350, 330459, 11, 1891, 1892, 140607, 181808, 181812),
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
