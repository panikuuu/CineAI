# Данные Mise

В комплект входят базовый каталог из 5 000 фильмов, расширение из 647 русскоязычных картин, ещё 1 776 фильмов и оценки зрителей, связанные по TMDB ID. Всего в локальном каталоге 7 423 фильма. Изображения загружаются при просмотре, обновление через TMDB API можно запускать отдельно.

* Год, оригинальное название, жанры, актёры, режиссёры, ключевые слова, длительность, зрительский рейтинг TMDB, число голосов и пути к изображениям получены из [TMDB–IMDb Movies Dataset](https://huggingface.co/datasets/HenryWaltson/TMDB-IMDB-Movies-Dataset).
* Русские названия, описания и локализованные изображения получены из [opex792/kinopoisk](https://huggingface.co/datasets/opex792/kinopoisk). Строки соединяются по IMDb ID. Если в русском наборе также указан TMDB ID, проверяется и его совпадение. При отсутствии перевода используется доступный текст исходного каталога.
* Для фильмов без доступных локализованных изображений используются оригинальные постеры и кадры [Cinemeta](https://v3-cinemeta.strem.io/) с CDN MetaHub. В комплекте есть уменьшенные копии 177 постеров для первого экрана, жанровых подборок и онбординга.
* Источник персональных оценок — [MovieLens latest-small, GroupLens, University of Minnesota](https://grouplens.org/datasets/movielens/latest/). Исходная шкала 0,5–5 и метки времени сохранены. В трансформированном наборе используются те же условия лицензии, что в файле MovieLens-README.txt. Для коммерческого использования требуется разрешение GroupLens.
* Расширенный источник, включённый в установщик для исследовательского использования — [MovieLens 32M](https://grouplens.org/datasets/movielens/32m/). Импорт сопоставляет фильмы по TMDB ID и приводит оценки к шкале 1–10. В результате остаются позиции анонимных профилей, оценки и идентификаторы фильмов. На локальную матрицу распространяются [условия MovieLens 32M](https://files.grouplens.org/datasets/movielens/ml-32m-README.html).
* F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. ACM Transactions on Interactive Intelligent Systems 5, 4, 19, 1–19. [DOI](https://doi.org/10.1145/2827872)

## Русские описания

Поставляемый каталог содержит 7 423 русских синопсиса. 6 101 существующий текст сохранён, 3 адаптированы из указанных русскоязычных источников, 1 319 переведены с исходного английского. Сопоставление выполняется по TMDB ID и контрольной сумме текста. Приложение читает описания из локального каталога.

- Источники трёх адаптаций и условия указаны в [реестре атрибуции](russian-overviews-sources.json). Числа и случаи без исходного текста учтены в [отчёте покрытия](russian-overviews-report.json).
- Перевод подготовлен офлайн моделью [Helsinki-NLP OPUS-MT en-ru](https://huggingface.co/Helsinki-NLP/opus-mt-en-ru) в [формате CTranslate2](https://huggingface.co/Unbakedcookie/live-translator-models) по CC BY 4.0. Установщик включает готовые тексты. Весовой файл модели перевода используется при подготовке данных.

## Отзывы TMDB

Отзывы в этом разделе запрашиваются через [официальный API TMDB](https://developer.themoviedb.org/reference/movie-reviews) по идентификатору фильма по запросу зрителя. This product uses the TMDB API but is not endorsed or certified by TMDB.

## Русскоязычное расширение

Дополнительные фильмы отобраны из [TMDB–IMDb Movies Dataset](https://huggingface.co/datasets/HenryWaltson/TMDB-IMDB-Movies-Dataset) по исходному языку `ru`, статусу `Released`, длительности от 35 минут и минимуму 20 зрительских голосов. Импорт исключает материалы для взрослых, записи без синопсиса, жанров или постера и дубликаты из базового каталога. Названия берутся из оригинальных записей, синопсисы сохраняются на языке источника. Ссылки на постеры и кадры ведут на CDN MetaHub по IMDb ID или на CDN TMDB, если IMDb ID отсутствует.

```powershell
python data/import_russian.py
```

Расширение поставляется в `russian-catalog.json.gz`. При первом запуске новой сборки оно дополняет существующую базу, сохраняя оценки, коллекции и уже установленные метаданные фильмов.

## Популярные фильмы и новинки

В `popular-catalog.json.gz` собраны 1 776 фильмов, которых не было в базовом и русскоязычном каталогах. Из них 189 вышли в 2024 году, 177 в 2025 году и 160 в 2026 году. В основу отбора входят полнометражные релизы с рейтингом TMDB от 6,3 и минимум 1 000 голосов. Для каждого года начиная с 2019-го можно добавить до 100 следующих по числу голосов фильмов с минимумом в 150. Требуются жанры, синопсис, постер и ссылка на бэкдроп. Дубликаты исключаются по TMDB ID и по IMDb ID при наличии.

Для русскоязычных фильмов с 2024 года порог составляет 6,0 и 15 голосов TMDB. Для «Буратино» и «Чебурашки 2» использован порог в пять голосов, так как их широкий прокат и возрастная категория 6+ отдельно подтверждены Фондом кино. Число голосов и зрительские оценки берутся из снимка TMDB. [Данные проката Фонда кино](https://www.fond-kino.ru/documents/download/2677/#page=2)

Отдельная сверка охватывает мировую кассовую десятку и 20 фильмов с наибольшим числом голосов TMDB за каждый год с 2020-го по 2026-й, а также пять российских кассовых лидеров за каждый год с 2023-го по 2026-й. Для 2026 года учитываются данные, доступные на 5 декабря. Пропущенные фильмы сохранены в `popular-top-hits.json` по TMDB ID и году первого релиза. Допуск в эту подборку подтверждает место в чарте и не меняет рейтинг или число голосов. Длительность «Простоквашино» сверена по афише. [Мировые сборы The Numbers](https://www.the-numbers.com/box-office-records/worldwide/all-movies/cumulative/released-in-2026) · [Фонд кино за 2024 год](https://resources.fond-kino.ru/eais/RK/RK-2024_web.pdf#page=18) · [Кинопрокат России за 2025 год](https://www.kinometro.ru/analytics/show/name/bk_kinoprokat_itogi_29012026) · [Чарт России за 2026 год](https://www.kinopoisk.ru/index.php?level=6&view_best_box=1&view_best_box=3&view_year=2026) · [Карточка «Простоквашино»](https://www.kinopoisk.ru/film/5498755/)

- Для фильмов до 2024 года использован [снимок Asaniczka v1119](https://www.kaggle.com/datasets/asaniczka/tmdb-movies-dataset-2023-930k-movies/versions/1119) под [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).
- Даты выпуска, голоса, оценки, жанры, постеры и состав у фильмов с 2024 года и пропущенных лидеров чартов взяты из [снимка Alan Vourc’h v1083 от 5 декабря 2026 года](https://www.kaggle.com/datasets/alanvourch/tmdb-movies-daily-updates/versions/1083) под [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). Учитываются только строки со статусом `Released` и датой не позже 5 декабря 2026 года. В этом снимке нет поля `adult`. Если в снимке Asaniczka нет отметки об аудитории, используется возрастная категория или отдельно подтверждённая принадлежность фильма к чарту.
- Режиссёры и актёры дополнены из [TMDB–IMDb](https://huggingface.co/datasets/HenryWaltson/TMDB-IMDB-Movies-Dataset/tree/620ea877e884bfc96eb56a988ffc57f4586cc9b0). Русские описания, названия и имена взяты из [opex792/kinopoisk](https://huggingface.co/datasets/opex792/kinopoisk/tree/b8c0ae63a16485962acebf741ed3ce328868da83) при совпадении идентификаторов. Для оставшихся фильмов добавлены 304 однозначных русских названия из [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing). Они сохранены в `popular-ru-titles.json`. Всего русские названия есть у 1 667 фильмов, оригинальные доступны в поиске.
- Постеры и бэкдропы загружаются с CDN [Cinemeta](https://v3-cinemeta.strem.io/) по IMDb ID. При отсутствии IMDb ID используются пути [CDN TMDB](https://developer.themoviedb.org/docs/image-basics). Ссылки и метаданные занимают меньше 1 МБ, файлы постеров и кадров загружаются по мере просмотра. Сводные оценки TMDB используются в байесовском рейтинге. Персональные оценки пользователей MovieLens хранятся отдельно.

Для пересборки скачайте указанные ZIP-архивы Kaggle, CSV TMDB–IMDb и `consolidated/kinopoisk.jsonl.gz` в указанной ревизии. Архивы Kaggle распаковывать не нужно.

```powershell
python -m data.import_popular tmdb-asaniczka-1119.zip tmdb-imdb-620ea87.csv `
  --fresh-snapshot tmdb-alanvourch-1083.zip --translations kinopoisk-b8c0ae6.jsonl.gz `
  --as-of 2026-12-05
```

## Пересборка

Скачайте CSV из TMDB–IMDb, файл consolidated/kinopoisk.jsonl.gz и архив ml-latest-small.zip. Скрипт отбирает первые 5 000 фильмов с данными во всех основных полях и реальными оценками MovieLens, затем добавляет переводы.

```powershell
python data/prepare.py "TMDB  IMDB Movies Dataset.csv" kinopoisk.jsonl.gz ml-latest-small.zip
```

Файл catalog.json.gz содержит записи фильмов с полями модели Movie. В ratings.csv.gz находятся колонки userId, tmdbId, rating и timestamp. Названия папок и идентификаторы постеров соответствуют TMDB. Права на изображения принадлежат их правообладателям.

## Кадры и отзывы

В `movie-media.json` сохранены 1 447 идентификаторов трейлеров YouTube и ссылок на изображения. Из них 23 трейлера сопоставлены по публикациям студий и дистрибьюторов. Остальные взяты из набора Sami Abu-El-Haija, Joonseok Lee, Max Harper и Joseph Konstan, *MovieLens 20M YouTube Trailers Dataset* (2018), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Соответствия MovieLens и TMDB взяты из `links.csv`. Доступность проверена при составлении списка. [Описание набора GroupLens](https://files.grouplens.org/datasets/movielens/ml-20m-youtube-README.md)

Для фильмов без редакторских галерей скрипт `python -m data.build_trailer_stills` проверяет автоматически созданные YouTube стоп-кадры. Он выбирает кадр с достаточным разрешением, контрастом и детализацией, исключая тёмные перебивки и однотонные заставки. В каталоге остаются только номер кадра и размеры. Доступность видео и кадров зависит от правообладателя и региона.

В `film-gallery.json` сохранены ссылки, подписи и размеры 244 кадров к 72 фильмам. Источники указаны в карточках. Основная часть кадров взята из [редакторского архива FilmGrab](https://film-grab.com/about/). «Аватар» и «Холодное сердце» используют публикации для прессы. [Аватар](https://press.disney.co.uk/gallery/avatar-re-release), [Холодное сердце](https://press.disney.co.uk/gallery/posters-and-stills).

Кадры отобраны так, чтобы показать разные планы и передать настроение фильма. Ссылки проверены на доступность, исходное разрешение и повторы. Для широких и классических пропорций учитывается размер показа, а изображение не растягивается больше исходного. В установщик входят ссылки. Само изображение загружается при просмотре. Права на кадры принадлежат правообладателям.

В `review-headlines.json` сохранены 108 заголовков отзывов для 36 фильмов из [IMDb Multi-Movie Review Dataset](https://huggingface.co/datasets/Daksh0505/IMDB-Reviews/tree/3d89053f4f8d2cb6e54e9f954096ce36a1b4ea78), подготовленного Daksh Bhardwaj и опубликованного с отметкой [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Mise добавляет русский перевод заголовков с той же лицензией, сохраняет оригиналы и даёт ссылку на раздел отзывов IMDb.

В `review-excerpts.json.gz` сохранены выдержки из 626 зрительских рецензий для 235 фильмов. Источник — [Kinopoisk Movie Reviews Dataset, редакция 9255a2e](https://huggingface.co/datasets/blinoff/kinopoisk/tree/9255a2e766b327e0887ba4e3c770d64c7286e54f), помеченный автором набора как MIT. Скрипт сопоставляет нормализованное название и точный год, отбрасывает неоднозначные совпадения и сохраняет до одной короткой выдержки для каждой тональности. Включены исходный идентификатор и исходная оценка, если она указана на шкале от 1 до 10. Выдержки и заголовки служат для чтения в карточке. Расчёт близости отзывов пользователей Mise использует оценки и тексты из локальных профилей.

```powershell
python -m data.build_review_excerpts kinopoisk.jsonl
```

В `film-metadata.json.gz` хранятся дополнительные жанры из Wikidata (CC0) и агрегированные признаки отзывов для 210 фильмов из Stanford Large Movie Review Dataset. Дополнительно сопоставлены сюжетные метки 2 977 фильмов из MPST (Kar et al., LREC 2018, зеркало с отметкой CC BY 4.0). Сопоставление использует идентификаторы TMDB и IMDb. Тексты этих наборов в установщик не входят. Сравнение также учитывает теги каталога, синопсисы и отзывы Mise без спойлеров. [Лицензия Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing), [Stanford Large Movie Review Dataset](https://ai.stanford.edu/~amaas/data/sentiment/), [MPST](https://aclanthology.org/L18-1274/), [Зеркало MPST](https://huggingface.co/datasets/cryptexcode/MPST)

Для подбора по пяти критериям добавлено 6 116 пар «фильм–метка» по 3 108 фильмам. Из MPST отобраны признаки настроения, сюжета и постановки, которые Mise умеет интерпретировать. Сопоставление IMDb и TMDB берётся из каталога и `links.csv` MovieLens. Неоднозначные соответствия пропускаются. В дополнение входят только метки по идентификаторам фильмов, без исходных текстов и таблицы соответствий. [Версия источника MPST](https://huggingface.co/datasets/cryptexcode/MPST/tree/ee8774c4c8a9c7812856f14bdefecab8fe1576d3) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

```powershell
python -m data.enrich_cinematic_tags mpst_full_data.csv ml-latest-small.zip
```
