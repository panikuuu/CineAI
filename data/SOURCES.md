# Данные CineAI

В комплект входят базовый каталог из 5 000 фильмов, расширение из 647 русскоязычных картин и оценки зрителей, связанные по TMDB ID. Каталог установлен локально. Запросы к TMDB нужны только для обновления.

* Год, оригинальное название, жанры, актёры, режиссёры, ключевые слова, длительность, зрительский рейтинг TMDB, число голосов и пути к изображениям получены из [TMDB–IMDb Movies Dataset](https://huggingface.co/datasets/HenryWaltson/TMDB-IMDB-Movies-Dataset).
* Русские названия, описания и локализованные изображения получены из [opex792/kinopoisk](https://huggingface.co/datasets/opex792/kinopoisk). Строки соединяются по IMDb ID. Если в русском наборе также указан TMDB ID, проверяется и его совпадение. При отсутствии перевода используется доступный текст исходного каталога.
* Для фильмов без доступных локализованных изображений используются оригинальные постеры и кадры [Cinemeta](https://v3-cinemeta.strem.io/) с CDN MetaHub. В комплекте есть уменьшенные копии 177 постеров для первого экрана, жанровых подборок и онбординга.
* Источник персональных оценок — [MovieLens latest-small, GroupLens, University of Minnesota](https://grouplens.org/datasets/movielens/latest/). Исходная шкала 0,5–5 и метки времени сохранены. В трансформированном наборе используются те же условия лицензии, что в файле MovieLens-README.txt. Для коммерческого использования требуется разрешение GroupLens.
* F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. ACM Transactions on Interactive Intelligent Systems 5, 4, 19, 1–19. [DOI](https://doi.org/10.1145/2827872)

## Русскоязычное расширение

Дополнительные фильмы отобраны из [TMDB–IMDb Movies Dataset](https://huggingface.co/datasets/HenryWaltson/TMDB-IMDB-Movies-Dataset) по исходному языку `ru`, статусу `Released`, длительности от 35 минут и минимуму 20 зрительских голосов. Импорт исключает материалы для взрослых, записи без синопсиса, жанров или постера и дубликаты из базового каталога. Названия берутся из оригинальных записей, синопсисы сохраняются на языке источника. Ссылки на постеры и кадры ведут на CDN MetaHub по IMDb ID или на CDN TMDB, если IMDb ID отсутствует.

```powershell
python data/import_russian.py
```

Расширение поставляется в `russian-catalog.json.gz`. При первом запуске новой сборки оно дополняет существующую базу, сохраняя оценки, коллекции и уже установленные метаданные фильмов.

## Пересборка

Скачайте CSV из TMDB–IMDb, файл consolidated/kinopoisk.jsonl.gz и архив ml-latest-small.zip. Скрипт отбирает первые 5 000 фильмов с данными во всех основных полях и реальными оценками MovieLens, затем добавляет переводы.

```powershell
python data/prepare.py "TMDB  IMDB Movies Dataset.csv" kinopoisk.jsonl.gz ml-latest-small.zip
```

Файл catalog.json.gz содержит записи фильмов с полями модели Movie. В ratings.csv.gz находятся колонки userId, tmdbId, rating и timestamp. Названия папок и идентификаторы постеров соответствуют TMDB. Права на изображения принадлежат их правообладателям.

## Кадры и отзывы

Подборка кадров в `trailer-frames/` содержит оригинальные превью сцен из официальных трейлеров Warner Bros., 20th Century Fox, Paramount, Universal и Miramax. Ссылки на ролики перечислены в `trailer-frames/sources.json`. Права на кадры принадлежат правообладателям.

В `review-headlines.json` сохранены короткие заголовки и цифровые оценки из [IMDb Multi-Movie Review Dataset](https://huggingface.co/datasets/saiVishwab/IMDB-Reviews/tree/5f835b6), подготовленного Daksh Bhardwaj и опубликованного с отметкой [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Здесь сохранены лишь заголовки, оценки и исходные идентификаторы фильмов. В карточке есть ссылка на отзывы IMDb. Записи из этого набора не используются как сигналы похожих авторов.
