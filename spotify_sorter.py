"""Sort a big Spotify playlist, or your liked songs, into smaller playlists.

  python3 spotify_sorter.py export                      liked songs -> songs.csv
  python3 spotify_sorter.py export --playlist LINK      a playlist  -> songs.csv
  python3 spotify_sorter.py build sorted.csv            sorted.csv  -> Spotify playlists

Needs only Python 3.8+. The songs you export from are never changed.
"""
import argparse
import base64
import csv
import hashlib
import http.server
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

REDIRECT = "http://127.0.0.1:8888/callback"
SCOPES = "user-library-read playlist-read-private playlist-modify-private playlist-modify-public"
API = "https://api.spotify.com/v1"


def login():
    client_id = (os.environ.get("SPOTIFY_CLIENT_ID")
                 or input("Paste your Spotify app's Client ID: ")).strip()
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path == "/callback":
                result.update(urllib.parse.parse_qsl(url.query))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and go back to the terminal.")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 8888), Handler)
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": REDIRECT,
        "scope": SCOPES, "state": state,
        "code_challenge_method": "S256", "code_challenge": challenge,
    })
    print("Opening Spotify in your browser. If nothing opens, go to:\n" + url)
    webbrowser.open(url)
    while not result:
        server.handle_request()
    server.server_close()
    if result.get("state") != state or "code" not in result:
        sys.exit("Login failed: " + result.get("error", "unexpected response"))

    body = urllib.parse.urlencode({
        "grant_type": "authorization_code", "code": result["code"],
        "redirect_uri": REDIRECT, "client_id": client_id, "code_verifier": verifier,
    }).encode()
    with urllib.request.urlopen("https://accounts.spotify.com/api/token", body) as r:
        return json.load(r)["access_token"]


def call(token, method, path, body=None):
    while True:
        req = urllib.request.Request(
            API + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After", 5)) + 1
                print(f"Spotify asked us to slow down, waiting {wait}s")
                time.sleep(wait)
                continue
            sys.exit(f"Spotify error {e.code} on {method} {path}: {e.read().decode()}")


def pages(token, path):
    offset = 0
    while True:
        page = call(token, "GET", f"{path}?limit=50&offset={offset}")
        yield from page["items"]
        offset += 50
        if not page.get("next"):
            return


def playlist_id(link):
    match = re.search(r"(?:playlist[/:])?([A-Za-z0-9]{22})(?:\?|$)", link.strip())
    if not match:
        sys.exit(f"That doesn't look like a Spotify playlist link: {link}")
    return match.group(1)


def export(playlist=None, limit=None, skip=(), out="songs.csv"):
    source = f"/playlists/{playlist_id(playlist)}/items" if playlist else "/me/tracks"
    done = set()
    for path in skip:
        with open(path, newline="", encoding="utf-8-sig") as f:
            done |= {r["uri"].strip() for r in csv.DictReader(f)}
    token = login()
    rows = []
    for entry in pages(token, source):
        if limit is not None and len(rows) >= limit:
            break
        t = entry.get("item") or entry.get("track")
        # Podcast episodes and local files can't be sorted, so only keep tracks.
        if not t or not (t.get("uri") or "").startswith("spotify:track:") or t["uri"] in done:
            continue
        done.add(t["uri"])
        rows.append([t["uri"], t["name"], ", ".join(a["name"] for a in t["artists"]),
                     t["album"]["name"], (t["album"].get("release_date") or "")[:4], ""])
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["uri", "song", "artists", "album", "released", "playlist"])
        w.writerows(rows)
    print(f"Saved {len(rows)} songs to {out}")


def build(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if not {"uri", "playlist"} <= set(reader.fieldnames or []):
        sys.exit('The file needs "uri" and "playlist" columns. Nothing was changed.')
    groups, seen = {}, set()
    for r in rows:
        uri, name = r["uri"].strip(), (r["playlist"] or "").strip()
        if not name:
            sys.exit(f"No playlist given for {uri}. Nothing was changed.")
        if uri in seen:
            sys.exit(f"{uri} is listed twice. Nothing was changed.")
        seen.add(uri)
        groups.setdefault(name, []).append(uri)

    token = login()
    me = call(token, "GET", "/me")["id"]
    mine = {}
    for p in pages(token, "/me/playlists"):
        if p and p["name"] in groups and p["owner"]["id"] == me:
            mine.setdefault(p["name"], []).append(p["id"])
    twice = [n for n, ids in mine.items() if len(ids) > 1]
    if twice:
        sys.exit("You have more than one playlist called: " + ", ".join(twice)
                 + ". Delete or rename the extra, then run this again. Nothing was changed.")

    plan = []
    for name, uris in groups.items():
        pid = mine[name][0] if name in mine else None
        have = set()
        if pid:
            for x in pages(token, f"/playlists/{pid}/items"):
                t = x.get("item") or x.get("track")
                if t:
                    have.add(t["uri"])
        new = [u for u in uris if u not in have]
        plan.append((name, pid, new))
        print(f"{len(new):4} to add  {name}  "
              + (f"(existing, has {len(have)})" if pid else "(NEW playlist)"))
    if input("Go ahead? (y/n) ").strip().lower() != "y":
        sys.exit("Cancelled. Nothing was changed.")
    for name, pid, uris in plan:
        if not pid:
            pid = call(token, "POST", "/me/playlists", {"name": name, "public": False})["id"]
        for i in range(0, len(uris), 100):
            call(token, "POST", f"/playlists/{pid}/items", {"uris": uris[i:i + 100]})
        print(f"Added {len(uris)} songs to {name}")


def main():
    parser = argparse.ArgumentParser(description="Sort a big Spotify playlist into smaller ones.")
    commands = parser.add_subparsers(dest="command", required=True)
    e = commands.add_parser("export", help="save songs to a CSV file")
    e.add_argument("--playlist", metavar="LINK", help="playlist to read (default: liked songs)")
    e.add_argument("--limit", type=int, metavar="N", help="only export the first N songs")
    e.add_argument("--skip", nargs="+", default=[], metavar="CSV",
                   help="leave out songs already in these files")
    e.add_argument("--out", default="songs.csv", metavar="CSV", help="default: songs.csv")
    b = commands.add_parser("build", help="create or add to playlists from a sorted CSV")
    b.add_argument("file", metavar="CSV")
    args = parser.parse_args()
    if args.command == "export":
        export(args.playlist, args.limit, args.skip, args.out)
    else:
        build(args.file)


if __name__ == "__main__":
    main()
