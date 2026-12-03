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

В `movie-media.json` сохранены 1 447 идентификаторов трейлеров YouTube и ссылок на изображения. Из них 23 трейлера сопоставлены по публикациям студий и дистрибьюторов. Остальные взяты из набора Sami Abu-El-Haija, Joonseok Lee, Max Harper и Joseph Konstan, *MovieLens 20M YouTube Trailers Dataset* (2018), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Соответствия MovieLens и TMDB взяты из `links.csv`. Доступность проверена при составлении списка. [Описание набора GroupLens](https://files.grouplens.org/datasets/movielens/ml-20m-youtube-README.md)

Для фильмов без редакторских галерей скрипт `python -m data.build_trailer_stills` проверяет автоматически созданные YouTube стоп-кадры. Он выбирает кадр с достаточным разрешением, контрастом и детализацией, исключая тёмные перебивки и однотонные заставки. В каталоге остаются только номер кадра и размеры. Доступность видео и кадров зависит от правообладателя и региона.

В `film-gallery.json` сохранены ссылки, подписи и размеры 244 кадров к 72 фильмам. Источники указаны в карточках. Основная часть кадров взята из [редакторского архива FilmGrab](https://film-grab.com/about/). «Аватар» и «Холодное сердце» используют публикации для прессы. [Аватар](https://press.disney.co.uk/gallery/avatar-re-release), [Холодное сердце](https://press.disney.co.uk/gallery/posters-and-stills).

Кадры отобраны так, чтобы показать разные планы и передать настроение фильма. Ссылки проверены на доступность, исходное разрешение и повторы. Для широких и классических пропорций учитывается размер показа, а изображение не растягивается больше исходного. В установщик входят ссылки. Само изображение загружается при просмотре. Права на кадры принадлежат правообладателям.

В `review-headlines.json` сохранены короткие заголовки и цифровые оценки из [IMDb Multi-Movie Review Dataset](https://huggingface.co/datasets/saiVishwab/IMDB-Reviews/tree/5f835b6), подготовленного Daksh Bhardwaj и опубликованного с отметкой [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Здесь сохранены лишь заголовки, оценки и исходные идентификаторы фильмов. В карточке есть ссылка на отзывы IMDb. Записи из этого набора не используются как сигналы похожих авторов.

В `film-metadata.json.gz` хранятся дополнительные жанры из Wikidata (CC0) и агрегированные признаки отзывов для 210 фильмов из Stanford Large Movie Review Dataset. Дополнительно сопоставлены сюжетные метки 2 977 фильмов из MPST (Kar et al., LREC 2018, зеркало с отметкой CC BY 4.0). Сопоставление использует идентификаторы TMDB и IMDb. Тексты этих наборов в установщик не входят. Сравнение также учитывает теги каталога, синопсисы и отзывы CineAI без спойлеров. [Лицензия Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing), [Stanford Large Movie Review Dataset](https://ai.stanford.edu/~amaas/data/sentiment/), [MPST](https://aclanthology.org/L18-1274/), [Зеркало MPST](https://huggingface.co/datasets/cryptexcode/MPST)

Для подбора по пяти критериям добавлено 6 116 пар «фильм–метка» по 3 108 фильмам. Из MPST отобраны признаки настроения, сюжета и постановки, которые CineAI умеет интерпретировать. Сопоставление IMDb и TMDB берётся из каталога и `links.csv` MovieLens. Неоднозначные соответствия пропускаются. В дополнение входят только метки по идентификаторам фильмов, без исходных текстов и таблицы соответствий. [Версия источника MPST](https://huggingface.co/datasets/cryptexcode/MPST/tree/ee8774c4c8a9c7812856f14bdefecab8fe1576d3) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

```powershell
python -m data.enrich_cinematic_tags mpst_full_data.csv ml-latest-small.zip
```
