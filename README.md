# IPTV playlist auto-updater

Готовый набор файлов для GitHub-репозитория с автообновлением плейлиста.

## Файлы

- `update_playlist.py` — скачивает публичные M3U-листы, убирает дубли и «мусорные» каналы, проверяет потоки (HTTP 200 + валидный первый сегмент) в 20 потоков и пишет `playlist.m3u` + `config.json`.
- `.github/workflows/update.yml` — GitHub Actions: обновление каждые 6 часов и кнопка **Run workflow**.

## Запуск

1. Создайте публичный репозиторий (например, `my-iptv-list`).
2. Положите в корень `update_playlist.py` и папку `.github/workflows/update.yml`.
3. Откройте вкладку **Actions** → выберите **Auto Update IPTV Playlist** → **Run workflow**.
4. Через 30–60 секунд в корне появятся `playlist.m3u` и `config.json`.

## Подключение к Android TV

В настройках приложения укажите ссылку на `config.json`:

```
https://raw.githubusercontent.com/acab1981-netizen/my-iptv-list/main/config.json
```

Приложение скачивает `config.json`, сравнивает `playlist_hash` и тихо подгружает свежий рабочий плейлист.

> Внимание: правильный префикс — `raw.githubusercontent.com` (не `githubusercontent.com`), и после домена обязательно `/`.
