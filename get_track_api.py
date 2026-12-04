import argparse
import configparser
import hmac
import json
import os
import sys
from functools import wraps
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from flask import Flask, Response, jsonify, request, stream_with_context
from waitress import serve

from Playlist import Playlist
from SC import SC
from YT import YT
from utils import sanitize_file_name

app = Flask(__name__)
yt_instance: YT | None = None
base_dir: str | None = None
api_username: str | None = None
api_password: str | None = None
api_base_url: str | None = None
FORM_PATH = Path(__file__).resolve().parent / "html/track_form.html"


def is_soundcloud_url(url: str) -> bool:
    hostname = urlparse(url).hostname
    if not hostname:
        return False
    hostname = hostname.lower()
    return hostname == "soundcloud.com" or hostname.endswith(".soundcloud.com")


@app.get("/")
def index():
    effective_base_url = api_base_url or request.host_url.rstrip("/")
    html = FORM_PATH.read_text().replace("{{API_BASE_URL}}", effective_base_url)
    return Response(html, mimetype="text/html")


@app.get("/track_form.js")
def track_form_script():
    script_path = FORM_PATH.with_suffix(".js")
    script = script_path.read_text().replace("{{API_BASE_URL}}", api_base_url or request.host_url.rstrip("/"))
    return Response(script, mimetype="application/javascript")


@app.get("/track_form.css")
def track_form_stylesheet():
    stylesheet_path = FORM_PATH.with_suffix(".css")
    stylesheet = stylesheet_path.read_text()
    return Response(stylesheet, mimetype="text/css")


@app.get("/icons/<icon_name>.png")
def track_form_icon(icon_name: str):
    if icon_name not in {"album", "track", "title"}:
        return Response(status=404)
    icon_path = FORM_PATH.parent / "icons" / f"{icon_name}.png"
    return Response(icon_path.read_bytes(), mimetype="image/png")


def load_settings(settings_path: Path) -> tuple[str, str, str, str | None]:
    if not settings_path.is_file():
        sys.exit(f"Settings file not found: {settings_path}.")
    config = configparser.ConfigParser()
    config.read(settings_path)
    if not config.has_option("defaults", "dir"):
        sys.exit(f"{settings_path} must contain a [defaults] section with a 'dir' option.")
    if not config.has_section("api") or not config.has_option("api", "username") or not config.has_option("api", "password"):
        sys.exit(f"{settings_path} must contain an [api] section with 'username' and 'password'.")
    return (
        config.get("defaults", "dir"),
        config.get("api", "username"),
        config.get("api", "password"),
        config.get("api", "base_url", fallback=None),
    )


def add_to_playlists(file_paths: list[str], playlist_names: list[str]):
    for playlist_name in playlist_names:
        playlist = Playlist(base_dir, playlist_name, True)
        for file_path in file_paths:
            playlist.add_song(file_path)
        playlist.write_to_disk()


def include_year_playlist(playlist_names: list[str], year: str | int | None, enabled: bool) -> list[str]:
    if not enabled or not year:
        return playlist_names

    year_name = str(year)[:4]
    year_playlist_exists = os.path.isfile(os.path.join(base_dir, year_name + ".m3u"))
    if year_playlist_exists and year_name not in playlist_names:
        return [*playlist_names, year_name]
    return playlist_names


def require_auth(view):
    @wraps(view)
    def wrapped(*view_args, **view_kwargs):
        assert api_username is not None and api_password is not None
        auth = request.authorization
        valid = (
            auth is not None
            and hmac.compare_digest(auth.username or "", api_username)
            and hmac.compare_digest(auth.password or "", api_password)
        )
        if not valid:
            return (
                jsonify({"error": "Unauthorized"}),
                401,
                {"WWW-Authenticate": 'Basic realm="Outify API"'},
            )
        return view(*view_args, **view_kwargs)

    return wrapped


@app.get("/playlists")
@require_auth
def list_playlists():
    names = [
        entry.removesuffix(".m3u")
        for entry in os.listdir(base_dir)
        if entry.endswith(".m3u") and os.path.isfile(os.path.join(base_dir, entry))
    ]
    return jsonify(sorted(names))


@app.get("/track/metadata")
@require_auth
def get_track_metadata():
    url = request.args.get("url")
    if not url:
        return jsonify({"error": "Missing required field: url"}), 400

    if is_soundcloud_url(url):
        return jsonify({"error": "Metadata retrieval is only supported for YouTube URLs"}), 400

    downloader = YT(base_dir, 10, True, None)
    metadata = downloader.get_metadata(url)

    if metadata is None:
        return jsonify({"error": "Metadata not found"}), 404

    return jsonify(metadata)


@app.post("/album")
@require_auth
def download_album():
    body = request.get_json(silent=True) or {}
    url = body.get("url")
    if not url:
        return jsonify({"error": "Missing required field: url"}), 400
    add_to_playlist = body.get("add_to_playlist", [])
    if not isinstance(add_to_playlist, list):
        return jsonify({"error": "add_to_playlist must be a list of playlist file names"}), 400
    auto_add_to_year_playlist = body.get("auto_add_to_year_playlist", False)
    if not isinstance(auto_add_to_year_playlist, bool):
        return jsonify({"error": "auto_add_to_year_playlist must be a boolean"}), 400

    parsed_url = urlparse(url)
    playlist_id = parse_qs(parsed_url.query).get("list", [None])[0]
    if parsed_url.hostname not in {"music.youtube.com", "www.youtube.com", "youtube.com"} or not playlist_id:
        return jsonify({"error": "Please provide a YouTube Music or YouTube playlist URL"}), 400

    downloader = YT(base_dir, 10, True, body.get("cookies_from_browser"))
    try:
        playlist = downloader.ytmusic.get_playlist(playlist_id, limit=None)
    except Exception as error:
        app.logger.exception("Could not retrieve YouTube Music playlist")
        return jsonify({"error": f"Could not retrieve playlist: {error}"}), 400

    tracks = [track for track in playlist.get("tracks", []) if track.get("videoId")]
    if not tracks:
        return jsonify({"error": "No downloadable tracks found in this playlist"}), 404

    playlist_album = playlist.get("title") or body.get("album") or "Unknown album"
    artist_override = body.get("artist", "").strip()
    album_override = body.get("album", "").strip()
    artist = artist_override or (tracks[0].get("artists") or [{}])[0].get("name") or "Unknown artist"
    album = album_override or playlist_album
    year = body.get("year") or tracks[0].get("year")
    if not year:
        first_track_url = "https://music.youtube.com/watch?v=" + tracks[0]["videoId"]
        try:
            first_track_metadata = downloader.get_metadata(first_track_url)
            if first_track_metadata:
                year = first_track_metadata.get("year")
        except Exception:
            app.logger.exception("Could not retrieve year from the first album track")
    cover = body.get("cover") or ((tracks[0].get("thumbnails") or [{}])[-1].get("url"))

    if body.get("stream"):
        def progress_events():
            downloaded = []
            existing = []
            failed = []
            downloaded_years = []
            total = len(tracks)
            yield json.dumps({"type": "start", "album": album, "artist": artist, "total": total}) + "\n"

            for index, track in enumerate(tracks, start=1):
                title = track.get("title") or f"Track {index}"
                track_url = "https://music.youtube.com/watch?v=" + track["videoId"]
                track_year = track.get("year") or year
                track_cover = ((track.get("thumbnails") or [{}])[-1].get("url")) or cover
                artist_dir = os.path.join(base_dir, sanitize_file_name(artist))
                album_dir = os.path.join(artist_dir, sanitize_file_name(album))
                filename = f"{index:02d} {sanitize_file_name(title)}.mp3"
                expected_path = os.path.join(album_dir, filename)
                existed_before = os.path.isfile(expected_path)
                path = downloader.try_download(track_url, [artist], album, index, title, track_year, track_cover, False)
                if path is None:
                    failed.append({"track": index, "title": title, "status": "failed"})
                    status = "failed"
                else:
                    downloaded_years.append(track_year)
                    if existed_before:
                        existing.append(path)
                        status = "existing"
                    else:
                        downloaded.append(path)
                        status = "downloaded"

                yield json.dumps({
                    "type": "progress", "completed": index, "total": total,
                    "track": index, "title": title, "status": status,
                    "file_path": path,
                }) + "\n"

            for path, track_year in zip(downloaded, downloaded_years):
                track_playlists = include_year_playlist(add_to_playlist, track_year, auto_add_to_year_playlist)
                add_to_playlists([path], track_playlists)

            yield json.dumps({
                "type": "complete", "album": album, "artist": artist,
                "downloaded": [path for path in downloaded if path not in existing],
                "existing": existing, "failed": failed,
            }) + "\n"

        return Response(stream_with_context(progress_events()), mimetype="application/x-ndjson")

    downloaded = []
    downloaded_years = []
    failed = []
    existing = []
    for index, track in enumerate(tracks, start=1):
        title = track.get("title") or f"Track {index}"
        track_url = "https://music.youtube.com/watch?v=" + track["videoId"]
        track_year = track.get("year") or year
        track_cover = ((track.get("thumbnails") or [{}])[-1].get("url")) or cover
        artist_dir = os.path.join(base_dir, sanitize_file_name(artist))
        album_dir = os.path.join(artist_dir, sanitize_file_name(album))
        filename = f"{index:02d} {sanitize_file_name(title)}.mp3"
        existed_before = os.path.isfile(os.path.join(album_dir, filename))
        path = downloader.try_download(track_url, [artist], album, index, title, track_year, track_cover, False)
        if path is None:
            failed.append({"track": index, "title": title, "status": "failed"})
            continue

        downloaded.append(path)
        downloaded_years.append(track_year)
        if existed_before:
            existing.append(path)

    for path, track_year in zip(downloaded, downloaded_years):
        track_playlists = include_year_playlist(add_to_playlist, track_year, auto_add_to_year_playlist)
        add_to_playlists([path], track_playlists)

    return jsonify({
        "album": album,
        "artist": artist,
        "downloaded": [path for path in downloaded if path not in existing],
        "existing": existing,
        "failed": failed,
    }), (200 if downloaded else 500)


@app.post("/track")
@require_auth
def download_track():
    body = request.get_json(silent=True) or {}

    missing = [field for field in ("artist", "album", "title", "url") if not body.get(field)]
    if missing:
        return jsonify({"error": f"Missing required field(s): {', '.join(missing)}"}), 400

    artist = body["artist"]
    album = body["album"]
    title = body["title"]
    url = body["url"]
    year = body.get("year")
    track = int(body.get("track", 0))
    cover = body.get("cover")
    add_to_playlist = body.get("add_to_playlist", [])
    auto_add_to_year_playlist = body.get("auto_add_to_year_playlist", False)
    cookies_from_browser = body.get("cookies_from_browser")

    if not isinstance(auto_add_to_year_playlist, bool):
        return jsonify({"error": "auto_add_to_year_playlist must be a boolean"}), 400
    if add_to_playlist is not None and not isinstance(add_to_playlist, list):
        return jsonify({"error": "add_to_playlist must be a list of playlist file names"}), 400

    if is_soundcloud_url(url):
        downloader = SC(base_dir)
    else:
        downloader = YT(base_dir, 10, True, cookies_from_browser)
        if auto_add_to_year_playlist and not year:
            try:
                metadata = downloader.get_metadata(url)
                if metadata:
                    year = metadata.get("year")
            except Exception:
                app.logger.exception("Could not retrieve year from track metadata")
    downloaded_file_path = downloader.download(url, [artist], album, track, title, year, cover, False)

    if downloaded_file_path is None:
        return jsonify({"error": "Download failed"}), 500

    playlist_names = include_year_playlist(add_to_playlist or [], year, auto_add_to_year_playlist)
    add_to_playlists([downloaded_file_path], playlist_names)

    return jsonify({"file_path": downloaded_file_path})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Outify API")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--settings", default=str(Path(__file__).resolve().parent / "settings.ini"))
    args = parser.parse_args()

    base_dir, api_username, api_password, api_base_url = load_settings(Path(args.settings))

    serve(app, host=args.host, port=args.port)
