# Spotify Playlist Sorter

Turn one huge Spotify playlist into smaller ones you'll actually play.

## Why

Liked Songs is where every song ends up. After a few years it holds hundreds or thousands of tracks: hype rap next to piano solos next to sad songs. Shuffle rarely fits the moment, and sorting it all by hand takes hours. Any playlist that has grown too big has the same problem.

This tool does the slow parts. It exports the songs to a spreadsheet, you or an AI assistant give each one a playlist, and it builds those playlists in your account.

**Example:** it was first made to sort about 1,280 liked songs into nine playlists, including *Chill Hip Hop*, *Sad / Chill Sunset*, *Beat Switch* and *End Credits*.

```
Liked Songs or any big playlist  →  songs.csv  →  you or an AI sort it  →  new playlists
```

## What you need

- Python 3.8 or newer (nothing else to install)
- Spotify Premium, which Spotify requires for personal developer apps

## Set up (once)

1. Download this repository and open a terminal in its folder.
2. Go to the [Spotify developer dashboard](https://developer.spotify.com/dashboard) and click **Create app**.
3. Add this redirect URI exactly, tick **Web API**, then save:
   ```
   http://127.0.0.1:8888/callback
   ```
4. Copy the **Client ID**. You don't need the client secret.

## How to use it

On Windows, type `py` instead of `python3`.

**1. Export your songs** to `songs.csv`:

```bash
python3 spotify_sorter.py export                              # liked songs
python3 spotify_sorter.py export --playlist "PLAYLIST_LINK"   # any other playlist
```

Paste your Client ID when asked, then approve access in your browser.

**2. Sort them.** Fill in the `playlist` column for every song and save the file as `sorted.csv`. Do it in a spreadsheet app, or attach `songs.csv` to an AI assistant with a prompt like this:

> Fill in the `playlist` column for every song, using only these playlists: Chill, Hype, Sad, Feel Good. Give each song exactly one playlist. Keep the `uri` column unchanged and return a CSV called sorted.csv. Tell me which ones are guesses.

| uri | song | artists | playlist |
|---|---|---|---|
| spotify:track:… | Pink + White | Frank Ocean | Chill |
| spotify:track:… | September | Earth, Wind & Fire | Feel Good |

**3. Build the playlists:**

```bash
python3 spotify_sorter.py build sorted.csv
```

You'll see how many songs are going into each playlist, and nothing changes until you type `y`.

### Adding new songs later

Skip the songs you've already sorted, sort the new ones, then build again. They're added to your existing playlists.

```bash
python3 spotify_sorter.py export --skip sorted.csv --out new.csv
python3 spotify_sorter.py build new_sorted.csv
```

### Export options

| Option | What it does |
|---|---|
| `--playlist LINK` | Reads a playlist instead of your liked songs |
| `--limit N` | Exports only the first N songs |
| `--skip FILE …` | Leaves out songs already in these files |
| `--out FILE` | Saves to a different file name |

## Good to know

- **Your original songs are safe.** The tool never removes anything from Liked Songs or the playlist you export.
- **It's safe to run again.** Songs already in a playlist are skipped.
- **New playlists are created as private.**
- **It can't move or remove songs.** Do that in Spotify.
- **AI sorting isn't perfect.** It goes by what it knows about a song, not by listening, so check the guesses.
- **Your data stays with you.** Your login isn't saved, and CSV files are kept out of Git. If you use an AI assistant, it will see your song list.

## If something goes wrong

| Problem | Fix |
|---|---|
| `Invalid redirect URI` | It must match the address above exactly: `http`, with no slash at the end |
| `CERTIFICATE_VERIFY_FAILED` on Mac | Run `Install Certificates.command` in your Applications → Python folder |
| `Spotify error 403` | Check the account has Premium and owns the developer app. Spotify may also refuse some private playlists that aren't yours |
| `More than one playlist called…` | Rename or delete the extra one, then run it again |

To skip pasting your Client ID each time, set `SPOTIFY_CLIENT_ID` in your terminal.

## Run the tests

```bash
python3 -m unittest
```

The tests use a fake Spotify, so they don't touch your account.

---

Not affiliated with Spotify.
