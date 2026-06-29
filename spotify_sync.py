#!/usr/bin/env python3
"""
spotify_sync.py — Automated Spotify playlist → local library sync

Downloads missing tracks via spotDL. Fully idempotent (safe to re-run).
Skips tracks that already exist locally. Never overwrites or duplicates.
"""

import os
import sys
import logging
import subprocess
import unicodedata
import re
from pathlib import Path
from datetime import datetime

import yaml
import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Load .env from the same directory as this script
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
load_dotenv(SCRIPT_DIR / ".env")

SPOTDL_BIN = SCRIPT_DIR / "venv" / "bin" / "spotdl"


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def setup_logging(log_file: str) -> logging.Logger:
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("spotify_sync")
    logger.setLevel(logging.INFO)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    file_handler = logging.FileHandler(log_path)
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    return logger


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def load_config(config_path: Path) -> dict:
    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    cfg["client_id"] = os.environ.get("SPOTIFY_CLIENT_ID", "")
    cfg["client_secret"] = os.environ.get("SPOTIFY_CLIENT_SECRET", "")

    if not cfg["client_id"] or not cfg["client_secret"]:
        raise EnvironmentError(
            "SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET must be set in .env"
        )
    return cfg


# ---------------------------------------------------------------------------
# Spotify API
# ---------------------------------------------------------------------------
def get_spotify_token(client_id: str, client_secret: str) -> str:
    """Get a Client Credentials token — no user login required."""
    resp = requests.post(
        "https://accounts.spotify.com/api/token",
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_playlist_tracks(playlist_url: str, token: str, logger: logging.Logger) -> list[dict]:
    """
    Fetch all tracks from a Spotify playlist URL.
    Returns a list of dicts: {spotify_id, title, artist, album}
    Handles Spotify's pagination automatically.
    """
    match = re.search(r"playlist/([A-Za-z0-9]+)", playlist_url)
    if not match:
        raise ValueError(f"Cannot parse playlist ID from URL: {playlist_url}")
    playlist_id = match.group(1)

    headers = {"Authorization": f"Bearer {token}"}
    tracks = []
    url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks"
    params = {"limit": 100, "fields": "items(track(id,name,artists,album)),next"}

    while url:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("items", []):
            track = item.get("track")
            if not track or not track.get("id"):
                continue  # skip unavailable or local tracks
            tracks.append({
                "spotify_id": track["id"],
                "title": track["name"],
                "artist": track["artists"][0]["name"] if track["artists"] else "Unknown Artist",
                "album": track["album"]["name"],
            })

        url = data.get("next")
        params = {}  # pagination URL already includes params

    logger.info(f"  Fetched {len(tracks)} tracks from playlist {playlist_id}")
    return tracks


# ---------------------------------------------------------------------------
# Local library index
# ---------------------------------------------------------------------------
def slugify(text: str) -> str:
    """Normalize text for fuzzy matching — lowercase, ASCII, no punctuation."""
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_local_index(music_dir: Path, logger: logging.Logger) -> set[str]:
    """
    Walk the music directory and build a set of normalized slugs.
    Format per entry: "artist_slug|title_slug"
    Catches duplicates even with minor naming differences.
    """
    index = set()
    audio_extensions = {".mp3", ".flac", ".m4a", ".opus", ".ogg", ".wav"}

    for f in music_dir.rglob("*"):
        if f.suffix.lower() in audio_extensions:
            title_slug = slugify(f.stem)
            parts = f.relative_to(music_dir).parts
            # Structure: Artist / Album / Song — artist is parts[0]
            artist_slug = slugify(parts[0]) if len(parts) >= 3 else ""
            index.add(f"{artist_slug}|{title_slug}")

    logger.info(f"  Local library: {len(index)} tracks indexed in {music_dir}")
    return index


def is_already_downloaded(track: dict, local_index: set[str]) -> bool:
    """Return True if the track likely already exists in the local library."""
    key = f"{slugify(track['artist'])}|{slugify(track['title'])}"
    return key in local_index


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def download_track(track: dict, cfg: dict, logger: logging.Logger) -> bool:
    """
    Download a single track using spotDL.
    Returns True on success, False on failure.
    Uses --overwrite skip so existing files are never touched.
    """
    spotify_url = f"https://open.spotify.com/track/{track['spotify_id']}"
    output_dir = cfg["download_dir"]
    output_fmt = cfg.get("output_format", "{artist}/{album}/{title}.{output-ext}")
    audio_fmt = cfg.get("audio_format", "opus")
    bitrate = cfg.get("bitrate", "320k")

    cmd = [
        str(SPOTDL_BIN),
        "download",
        spotify_url,
        "--output", f"{output_dir}/{output_fmt}",
        "--format", audio_fmt,
        "--bitrate", bitrate,
        "--overwrite", "skip",  # never overwrite existing files
    ]

    logger.info(f"  Downloading: {track['artist']} — {track['title']}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,  # 5 minutes max per track
        )
        if result.returncode == 0:
            logger.info(f"  ✓ Done: {track['title']}")
            return True
        else:
            logger.warning(
                f"  ✗ Failed: {track['title']}\n"
                f"    {result.stderr.strip()[-300:]}"
            )
            return False
    except subprocess.TimeoutExpired:
        logger.error(f"  ✗ Timed out: {track['title']}")
        return False
    except FileNotFoundError:
        logger.error(f"  ✗ spotdl not found at {SPOTDL_BIN}")
        logger.error("    Run the installer again or: pip install spotdl")
        raise


# ---------------------------------------------------------------------------
# Sync loop
# ---------------------------------------------------------------------------
def sync_playlist(playlist_url: str, cfg: dict, token: str, logger: logging.Logger) -> dict:
    """Sync one playlist. Returns a stats dict."""
    logger.info(f"── Playlist: {playlist_url}")
    stats = {"total": 0, "skipped": 0, "downloaded": 0, "failed": 0}

    try:
        tracks = fetch_playlist_tracks(playlist_url, token, logger)
    except Exception as e:
        logger.error(f"  Could not fetch playlist: {e}")
        return stats

    stats["total"] = len(tracks)
    music_dir = Path(cfg["download_dir"])
    music_dir.mkdir(parents=True, exist_ok=True)

    local_index = build_local_index(music_dir, logger)

    for track in tracks:
        if is_already_downloaded(track, local_index):
            logger.debug(f"  SKIP: {track['artist']} — {track['title']}")
            stats["skipped"] += 1
            continue

        try:
            if download_track(track, cfg, logger):
                stats["downloaded"] += 1
                # Add to index in case the same song appears twice in the playlist
                local_index.add(f"{slugify(track['artist'])}|{slugify(track['title'])}")
            else:
                stats["failed"] += 1
        except FileNotFoundError:
            raise  # spotdl missing — abort entirely
        except Exception as e:
            logger.error(f"  Unexpected error on '{track['title']}': {e}")
            stats["failed"] += 1

    return stats


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    config_path = SCRIPT_DIR / "config.yaml"
    if not config_path.exists():
        print(f"ERROR: config.yaml not found at {config_path}")
        sys.exit(1)

    cfg = load_config(config_path)
    logger = setup_logging(cfg.get("log_file", "/opt/spotify-sync/logs/sync.log"))

    logger.info("=" * 60)
    logger.info(f"Spotify Sync — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    try:
        token = get_spotify_token(cfg["client_id"], cfg["client_secret"])
        logger.info("✓ Spotify API token obtained")
    except Exception as e:
        logger.error(f"Failed to authenticate with Spotify: {e}")
        sys.exit(1)

    playlists = cfg.get("playlists", [])
    if not playlists:
        logger.warning("No playlists defined in config.yaml — nothing to do.")
        sys.exit(0)

    totals = {"total": 0, "skipped": 0, "downloaded": 0, "failed": 0}

    for url in playlists:
        url = url.strip()
        if not url or url.startswith("#"):
            continue
        stats = sync_playlist(url, cfg, token, logger)
        for k in totals:
            totals[k] += stats[k]

    logger.info("=" * 60)
    logger.info("SYNC COMPLETE")
    logger.info(f"  Tracks in playlists : {totals['total']}")
    logger.info(f"  Already existed     : {totals['skipped']}")
    logger.info(f"  Newly downloaded    : {totals['downloaded']}")
    logger.info(f"  Failed              : {totals['failed']}")
    logger.info("=" * 60)

    if totals["failed"] > 0:
        sys.exit(2)  # partial failure exit code — useful for monitoring


if __name__ == "__main__":
    main()
