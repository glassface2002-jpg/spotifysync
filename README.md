# 🎵 spotify-sync

Automatically sync Spotify playlists to a self-hosted music library. Built for Linux home servers running [Navidrome](https://www.navidrome.org/), but works with any local music setup.

- Fetches tracks from any public Spotify playlist
- Downloads only **missing** songs — never duplicates
- Organizes files as `Artist/Album/Song.opus`
- Runs automatically every day via cron
- Safe to re-run indefinitely

---

## How It Works

```
cron (3 AM daily)
    │
    ▼
run_sync.sh  ──── lock file (prevents overlapping runs)
    │
    ▼
spotify_sync.py
    │
    ├─► Spotify API ──► fetch playlist tracks
    ├─► Scan music folder ──► build local index
    ├─► Compare: which tracks are missing?
    └─► spotDL ──► download missing tracks only
                        │
                        ▼
              /your/music/folder/
              └── Artist/
                  └── Album/
                      └── Song.opus
```

---

## Requirements

- Linux server (tested on ZimaOS / Debian-based systems)
- Python 3.9+
- FFmpeg with Ogg/Vorbis support (standard on most distros)
- Internet access from the server
- A free [Spotify Developer](https://developer.spotify.com/dashboard) account

> **Note:** This uses Spotify's Client Credentials flow — no Spotify account login required, but playlists must be **public**.

---

## Setup

### 1. Get Spotify API Credentials

1. Go to [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)
2. Click **Create App**
3. Fill in any name/description, set redirect URI to `http://localhost`
4. Copy your **Client ID** and **Client Secret**

### 2. Transfer Files to Your Server

From your local machine:
```bash
scp -r spotify-sync root@YOUR_SERVER_IP:/tmp/spotify-sync
```

### 3. Configure

On the server, open the config file:
```bash
nano /tmp/spotify-sync/config.yaml
```

Set your music directory and add your playlist URLs:
```yaml
download_dir: /your/music/folder

playlists:
  - https://open.spotify.com/playlist/YOUR_PLAYLIST_ID
```

Then add your Spotify credentials:
```bash
nano /tmp/spotify-sync/.env
```
```
SPOTIFY_CLIENT_ID=your_client_id_here
SPOTIFY_CLIENT_SECRET=your_client_secret_here
```

### 4. Install

```bash
chmod +x /tmp/spotify-sync/install.sh
bash /tmp/spotify-sync/install.sh
```

The installer will:
- Create `/opt/spotify-sync/` with all files
- Set up a Python virtual environment
- Install all dependencies including spotDL
- Download Deno (required by spotDL for some tracks)
- Add a daily 3 AM cron job

### 5. Run Your First Sync

```bash
# Run in foreground to watch progress
/opt/spotify-sync/run_sync.sh

# OR run in background (safe to close SSH after)
nohup /opt/spotify-sync/run_sync.sh &

# Watch the log from anywhere
tail -f /opt/spotify-sync/logs/sync.log
```

---

## Adding Playlists Later

```bash
nano /opt/spotify-sync/config.yaml
```

Add a new line under `playlists:`:
```yaml
playlists:
  - https://open.spotify.com/playlist/existing_playlist
  - https://open.spotify.com/playlist/new_playlist_here
```

The next sync will pick it up automatically.

---

## File Structure

```
/opt/spotify-sync/
├── .env                 ← Spotify credentials (chmod 600)
├── config.yaml          ← Playlist URLs and settings
├── spotify_sync.py      ← Main sync script
├── run_sync.sh          ← Cron wrapper with lock file
├── requirements.txt     ← Python dependencies
├── venv/                ← Python virtual environment
└── logs/
    ├── sync.log         ← Detailed sync log
    └── cron.log         ← Cron execution log
```

---

## Using with Navidrome

If you're running Navidrome, point it at the same music folder used in `config.yaml`. Navidrome auto-scans on a schedule and will pick up new downloads without any extra steps.

To check what folder your Navidrome container is using:
```bash
docker inspect navidrome | grep -A20 "Mounts"
```

Use that path as your `download_dir` in `config.yaml`.

---

## Cron Schedule

Default is 3:00 AM daily. To change it:
```bash
crontab -e
```

| Schedule | Cron expression |
|---|---|
| Daily at 3 AM | `0 3 * * *` |
| Daily at midnight | `0 0 * * *` |
| Every 6 hours | `0 */6 * * *` |
| Every Sunday at 2 AM | `0 2 * * 0` |

---

## Troubleshooting

**`SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET must be set`**
→ Check your `.env` file: `cat /opt/spotify-sync/.env`

**`HTTP 401` from Spotify**
→ Your credentials are wrong or expired. Regenerate them at the Spotify Developer Dashboard.

**`spotdl not found`**
→ Use the full path: `/opt/spotify-sync/venv/bin/spotdl --version`

**FFmpeg MP3 encoding error**
→ Your FFmpeg may not support MP3 encoding. Switch to opus in `config.yaml`:
```yaml
audio_format: opus
```

**Songs downloading but no audio files appearing**
→ Run: `/opt/spotify-sync/venv/bin/spotdl --download-deno` then retry.

**Cron not running**
→ Check: `systemctl status cron` and `crontab -l`

**Permission denied on music folder**
→ `sudo chown -R $USER:$USER /your/music/folder`

---

## Updating spotDL

```bash
/opt/spotify-sync/venv/bin/pip install --upgrade spotdl
```

---

## Uninstall

```bash
# Remove cron job
crontab -l | grep -v "run_sync.sh" | crontab -

# Remove install directory (music files are NOT affected)
rm -rf /opt/spotify-sync
```

---

## License

MIT — do whatever you want with it.
