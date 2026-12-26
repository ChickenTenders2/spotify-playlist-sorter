import contextlib
import csv
import io
import os
import re
import tempfile
import unittest
from unittest import mock

import spotify_sorter as s

PID = "37i9dQZF1F5p3rmiWPIYgZ"


def track(n):
    return {"uri": f"spotify:track:{n}", "name": f"Sóng {n}", "artists": [{"name": "A"}, {"name": "B"}],
            "album": {"name": "X", "release_date": "2020-01-01"}}


class FakeSpotify:
    """Stands in for the Spotify API. playlists: id -> [name, owner, uris]"""

    def __init__(self):
        self.liked = [{"track": track(n)} for n in range(120)]
        self.source = [{"item": track(1)}, {"item": track(1)}, {"item": None},
                       {"item": {"uri": "spotify:episode:9", "name": "Podcast"}}, {"item": track(2)}]
        self.playlists = {}

    def call(self, token, method, path, body=None):
        if path == "/me":
            return {"id": "me"}
        if method == "POST" and path == "/me/playlists":
            pid = f"p{len(self.playlists)}"
            self.playlists[pid] = [body["name"], "me", []]
            return {"id": pid}
        if method == "POST":
            assert len(body["uris"]) <= 100
            self.playlists[path.split("/")[2]][2].extend(body["uris"])
            return {}
        base, offset = re.fullmatch(r"(.*)\?limit=50&offset=(\d+)", path).groups()
        if base == "/me/tracks":
            items = self.liked
        elif base == "/me/playlists":
            items = [{"id": k, "name": v[0], "owner": {"id": v[1]}} for k, v in self.playlists.items()]
        elif base == f"/playlists/{PID}/items":
            items = self.source
        else:
            items = [{"item": {"uri": u}} for u in self.playlists[base.split("/")[2]][2]]
        start = int(offset)
        return {"items": items[start:start + 50], "next": start + 50 < len(items)}


class SorterTest(unittest.TestCase):
    def setUp(self):
        self.api = FakeSpotify()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        for target, value in ((s, "call"), (s, "login")):
            fake = self.api.call if value == "call" else (lambda: "token")
            patch = mock.patch.object(target, value, fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.answer("y")
        out = contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def answer(self, text):
        patch = mock.patch("builtins.input", lambda *_: text)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, rows):
        with open(name, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([["uri", "playlist"], *rows])

    def read(self, name="songs.csv"):
        with open(name, newline="", encoding="utf-8-sig") as f:
            return [r["uri"] for r in csv.DictReader(f)]

    def test_exports_all_liked_songs(self):
        s.export()
        self.assertEqual(self.read(), [f"spotify:track:{n}" for n in range(120)])

    def test_limit_and_skip(self):
        s.export(limit=70, out="first.csv")
        s.export(skip=["first.csv"])
        self.assertEqual((len(self.read("first.csv")), len(self.read())), (70, 50))

    def test_playlist_export_drops_repeats_and_podcasts(self):
        s.export(playlist=f"https://open.spotify.com/playlist/{PID}?si=abc")
        self.assertEqual(self.read(), ["spotify:track:1", "spotify:track:2"])

    def test_playlist_links(self):
        for link in (PID, f"spotify:playlist:{PID}", f"https://open.spotify.com/playlist/{PID}"):
            self.assertEqual(s.playlist_id(link), PID)
        with self.assertRaises(SystemExit):
            s.playlist_id("https://example.com")

    def test_build_creates_then_adds_without_duplicates(self):
        self.write("a.csv", [[f"spotify:track:{n}", "Chill"] for n in range(150)])
        s.build("a.csv")
        self.write("b.csv", [[f"spotify:track:{n}", "Chill"] for n in range(100, 160)])
        s.build("b.csv")
        self.assertEqual(len(self.api.playlists), 1)
        self.assertEqual(self.api.playlists["p0"][2], [f"spotify:track:{n}" for n in range(160)])

    def test_build_ignores_other_peoples_playlists(self):
        self.api.playlists["other"] = ["Chill", "someone", []]
        self.write("a.csv", [["spotify:track:1", "Chill"]])
        s.build("a.csv")
        self.assertEqual(self.api.playlists["other"][2], [])

    def test_build_stops_before_changing_anything(self):
        bad = {"blank": [["spotify:track:1", ""]],
               "repeat": [["spotify:track:1", "A"], ["spotify:track:1", "B"]]}
        for name, rows in bad.items():
            with self.subTest(name), self.assertRaises(SystemExit):
                self.write("bad.csv", rows)
                s.build("bad.csv")
        self.answer("n")
        self.write("ok.csv", [["spotify:track:1", "A"]])
        with self.assertRaises(SystemExit):
            s.build("ok.csv")
        self.assertEqual(self.api.playlists, {})


if __name__ == "__main__":
    unittest.main()
