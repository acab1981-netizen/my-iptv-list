"""Сборка и проверка открытого IPTV-плейлиста для GitHub Actions.

Скрипт скачивает публичные M3U-листы, убирает мёртвые и мусорные потоки,
проверяет доступность в 20 потоков и пишет playlist.m3u + config.json.
"""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests

# Открытые легальные источники (можно добавить свои)
SOURCE_URLS = [
    "https://iptv-org.github.io/iptv/countries/ru.m3u",
    "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8",
]

# Пустой список = брать все каналы. Иначе только каналы с этими словами в названии.
INCLUDE_KEYWORDS = []
EXCLUDE_KEYWORDS = ["xxx", "18+", "adult", "porn", "test"]

OUTPUT_M3U = "playlist.m3u"
OUTPUT_CONFIG = "config.json"
EPG_URL = "https://iptv-org.github.io/epg/guides/ru.xml"
USER_AGENT = "Mozilla/5.0 (compatible; IPTV-Playlist-Updater/1.0)"
TIMEOUT = 3          # секунд на проверку одного потока
MAX_WORKERS = 20     # по заданию: 20 потоков
CHUNK_SIZE = 512

ATTR_RE = re.compile(r'([\w-]+)="([^"]*)"')


def download_m3u(url: str) -> str:
    response = requests.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    response.encoding = response.encoding or "utf-8"
    return response.text


def parse_m3u(content: str) -> list[dict]:
    channels = []
    meta = None
    group_hint = None

    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            meta = line
        elif line.startswith("#EXTGRP:"):
            group_hint = line.split(":", 1)[1].strip()
        elif line.startswith("#"):
            continue
        elif meta:
            attrs = {k: v for k, v in ATTR_RE.findall(meta)}
            name = meta.rsplit(",", 1)[-1].strip() or attrs.get("tvg-name") or "Без названия"
            channels.append({
                "name": name,
                "logo": attrs.get("tvg-logo", ""),
                "group": group_hint or attrs.get("group-title") or "Общие",
                "tvg_id": attrs.get("tvg-id", ""),
                "url": line,
            })
            meta = None
            group_hint = None

    return channels


def filter_channels(channels: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for channel in channels:
        name = channel["name"].lower()
        url = channel["url"]
        if not url.startswith(("http://", "https://")) or url in seen:
            continue
        if any(bad in name for bad in EXCLUDE_KEYWORDS):
            continue
        if INCLUDE_KEYWORDS and not any(good.lower() in name for good in INCLUDE_KEYWORDS):
            continue
        seen.add(url)
        result.append(channel)
    return result


def check_stream(channel: dict) -> dict | None:
    """HTTP 200 + валидный первый кусок данных (плейлист или видеосегмент)."""
    try:
        with requests.get(
            channel["url"],
            stream=True,
            timeout=TIMEOUT,
            headers={"User-Agent": USER_AGENT},
        ) as response:
            if response.status_code != 200:
                return None
            chunk = next(response.iter_content(chunk_size=CHUNK_SIZE), None)
            if not chunk:
                return None
            text = chunk[:256].decode("utf-8", errors="ignore").lstrip("\ufeff").strip()
            if ".m3u8" in channel["url"].lower() or text.startswith("#EXTM3U"):
                if not text.startswith("#EXTM3U"):
                    return None
            elif len(chunk) < 188:  # минимальный SIZE MPEG-TS пакета
                return None
            return channel
    except Exception:
        return None


def build_m3u(channels: list[dict]) -> str:
    lines = [f'#EXTM3U url-tvg="{EPG_URL}"']
    for channel in channels:
        lines.append(
            f'#EXTINF:-1 tvg-id="{channel["tvg_id"]}" '
            f'tvg-logo="{channel["logo"]}" '
            f'group-title="{channel["group"]}",{channel["name"]}'
        )
        lines.append(channel["url"])
    return "\n".join(lines) + "\n"


def main() -> None:
    raw = []
    for url in SOURCE_URLS:
        try:
            print(f"Скачиваю: {url}")
            raw.extend(parse_m3u(download_m3u(url)))
        except Exception as error:
            print(f"Ошибка загрузки {url}: {error}")

    candidates = filter_channels(raw)
    print(f"Кандидатов после фильтрации: {len(candidates)}. Проверяю потоки...")

    working = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(check_stream, channel) for channel in candidates]
        for future in as_completed(futures):
            result = future.result()
            if result:
                working.append(result)

    working.sort(key=lambda item: (item["group"], item["name"]))
    print(f"Рабочих каналов: {len(working)}")

    m3u = build_m3u(working)
    with open(OUTPUT_M3U, "w", encoding="utf-8") as file:
        file.write(m3u)

    config = {
        "version": 1,
        "min_app_version_code": 1,
        "update_interval_hours": 6,
        "playlists": [
            {
                "name": "Основной автообновляемый лист",
                "url": "./playlist.m3u",
                "is_primary": True,
            }
        ],
        "playlist_url": "./playlist.m3u",
        "playlist_hash": hashlib.sha256(m3u.encode("utf-8")).hexdigest()[:12],
        "epg_url": EPG_URL,
        "channels_count": len(working),
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    with open(OUTPUT_CONFIG, "w", encoding="utf-8") as file:
        json.dump(config, file, ensure_ascii=False, indent=2)
        file.write("\n")

    print(f"Готово: {OUTPUT_M3U}, {OUTPUT_CONFIG}")


if __name__ == "__main__":
    main()
