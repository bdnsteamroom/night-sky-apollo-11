"""Downloads NASA's original recordings of the Apollo 11 descent for web/moon.html.

Usage: python3 scripts/prepare_audio.py
It writes the parts needed into the data/moon folder.

Recordings: NASA Public Affairs loop, from the Apollo Lunar Surface Journal and the
Apollo Flight Journal, clips courtesy of John Stoll, NASA Johnson Space Center.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "moon")
SURFACE = ("https://www.nasa.gov/wp-content/uploads/static/history/alsj/a11/", "https://apollojournals.org/alsj/a11/")
FLIGHT = ("https://www.apollojournals.org/afj/ap11fj/audio/", "https://apollojournals.org/afj/ap11fj/audio/")


def mission_time(h, m, s):
    """Seconds after 102:42:00 mission time."""
    return (h - 102) * 3600 + (m - 42) * 60 + s


# file, where to find it, and the mission time when it begins (approximate)
CLIPS = (
    ("a11_1001400.mp3", FLIGHT, mission_time(100, 14, 0)),
    ("a11_1002902.mp3", FLIGHT, mission_time(100, 29, 2)),
    ("a11_1013500.mp3", FLIGHT, mission_time(101, 35, 0)),
    ("a11a1021133-3114.mp3", SURFACE, mission_time(102, 11, 33)),
    ("a11a1023114-4746.mp3", SURFACE, mission_time(102, 31, 14)),
)
LANDING_END = 290  # keep the last recording until shortly after touchdown
RATE = 16000


def find_ffmpeg():
    """FFmpeg's location, including where winget puts it on Windows before PATH is refreshed."""
    found = shutil.which("ffmpeg")
    base = os.environ.get("LOCALAPPDATA")
    if not found and base:
        places = glob.glob(os.path.join(base, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "ffmpeg.exe"),
                           recursive=True)
        found = places[0] if places else None
    return found


def download(name, places, target):
    for place in places:
        print("Downloading", name, "from", place.split("/")[2])
        if subprocess.run(["curl", "-fL", "--retry", "2", "-#", "-o", target, place + name]).returncode == 0:
            with open(target, "rb") as f:
                head = f.read(3)
            if head == b"ID3" or head[:1] == b"\xff":
                return True
            print("That was not an MP3 file")
    return False


def main():
    os.makedirs(OUT, exist_ok=True)
    ffmpeg = find_ffmpeg()
    if not shutil.which("afconvert") and not ffmpeg:
        sys.exit("No audio converter was found. Install FFmpeg, then run this again.")
    mp3, whole = os.path.join(OUT, "download.mp3"), os.path.join(OUT, "whole.wav")
    kept, missing = [], []
    for number, (name, places, start) in enumerate(CLIPS, 1):
        last = number == len(CLIPS)
        if not download(name, places, mp3):
            if last:
                sys.exit("The landing recording could not be downloaded. Check your internet connection and try again.")
            missing.append(name)
            continue
        if shutil.which("afconvert"):  # part of macOS
            command = ["afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1", mp3, whole]
        else:
            command = [ffmpeg, "-loglevel", "error", "-y", "-i", mp3, "-ar", str(RATE), "-ac", "1", whole]
        subprocess.run(command, check=True)
        limit = (LANDING_END if last else CLIPS[number][2]) - start  # stop where the next one begins
        with wave.open(whole) as source:
            frames = min(source.getnframes(), limit * source.getframerate())
            seconds = frames / source.getframerate()
            if last and seconds < 860:
                sys.exit("The recording is shorter than expected, so the landing is not in it.")
            with wave.open(os.path.join(OUT, f"clip{number}.wav"), "wb") as target:
                target.setparams(source.getparams())
                target.writeframes(source.readframes(frames))
        kept.append({"file": f"clip{number}.wav", "start": start, "end": start + seconds})
        print(f"Kept {seconds / 60:.1f} minutes")
        os.remove(whole)
    with open(os.path.join(OUT, "audio.json"), "w") as f:
        json.dump(kept, f)
    for old in (mp3, os.path.join(OUT, "audio.wav")):  # audio.wav is from an earlier version
        if os.path.exists(old):
            os.remove(old)
    if missing:
        print("Not available, so those moments will be silent:", ", ".join(missing))
    print("Done. Reload http://127.0.0.1:8080/moon")


if __name__ == "__main__":
    try:
        main()
    except (OSError, wave.Error, subprocess.CalledProcessError) as e:
        sys.exit(f"Could not prepare the recording: {e}")
