"""Downloads the real Moon maps and the 1969 recording for web/dock.html.

Usage: python3 scripts/prepare_dock.py
It fetches about 100 MB and writes to the data/dock folder.

Moon maps: NASA's Scientific Visualization Studio, CGI Moon Kit (LROC and LOLA data).
Backup for the surface heights: LOLA science team's archive at MIT, product LDEM_16.
Recording: NASA Public Affairs loop, from the Apollo Flight Journal,
clips courtesy of John Stoll, NASA Johnson Space Center.
"""
import array
import glob
import json
import os
import shutil
import struct
import subprocess
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "dock")
MOON = "https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720/"
HEIGHTS_BACKUP = "https://imbrium.mit.edu/DATA/LOLA_GDR/CYLINDRICAL/IMG/LDEM_16.IMG"
SOUND = "https://apollojournals.org/afj/ap11fj/audio/"
# file name, first second and last second to keep (counted from 127:36:00 mission time)
CLIPS = (("a11_1275000.mp3", 840, 1490), ("a11_1280050.mp3", 1490, 1790))


def fetch(url, name, *options):
    path = os.path.join(OUT, name)
    print("Downloading", name)
    subprocess.run(["curl", "-fL", "--retry", "2", "-#", *options, "-o", path, url], check=True)
    return path


def fetch_tiff(url, name):
    """NASA's server sometimes sends a small JPEG preview instead of the TIFF, so this checks what arrived."""
    path = fetch(url, name, "-H", "Accept: image/tiff")
    with open(path, "rb") as f:
        head = f.read(4)
    if head not in (b"II*\0", b"MM\0*"):
        os.remove(path)
        raise ValueError("the server sent something other than the full-size TIFF")
    return path


def to_jpeg(tif, jpg):
    """Uses sips, which is part of macOS, or the Pillow library on other computers."""
    if shutil.which("sips"):
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "88", tif, "--out", jpg],
                       check=True, stdout=subprocess.DEVNULL)
        return True
    try:
        from PIL import Image
    except ImportError:
        return False
    Image.MAX_IMAGE_PIXELS = None
    Image.open(tif).convert("RGB").save(jpg, quality=88)
    return True


def colour_map():
    jpg = os.path.join(OUT, "moon.jpg")
    try:
        tif = fetch_tiff(MOON + "lroc_color_poles_8k.tif", "colour.tif")
        done = to_jpeg(tif, jpg)
        os.remove(tif)
        if done and os.path.getsize(jpg) > 100000:
            return
        print("The large map could not be converted here, so using a smaller one")
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print(f"The large map did not work ({e}), so using a smaller one")
    fetch(MOON + "lroc_color_2k.jpg", "moon.jpg")
    with open(jpg, "rb") as f:
        if f.read(2) != b"\xff\xd8":
            raise ValueError("the Moon map is not a picture. The page may have moved")


def height_map():
    """Surface heights in half metres, from NASA's Moon Kit or, if that fails, from MIT."""
    try:
        return height_from_tiff()
    except (OSError, ValueError, KeyError, struct.error, subprocess.CalledProcessError) as e:
        print(f"The first source did not work ({e}), so using the backup")
        return height_from_mit()


def height_from_mit():
    """Reads 16-bit signed values, low byte first, with no header. Longitudes run from 0 to 360 degrees."""
    w, h = 5760, 2880
    path = fetch(HEIGHTS_BACKUP, "height.img")
    with open(path, "rb") as f:
        data = f.read()
    os.remove(path)
    if len(data) != w * h * 2:
        raise ValueError(f"the backup height map has {len(data)} bytes instead of {w * h * 2}")
    values = array.array("h")
    values.frombytes(data)
    if sys.byteorder != "little":
        values.byteswap()
    if min(values) < -20000 or max(values) > 25000:
        raise ValueError("the backup height map has impossible heights")
    # The pages expect longitude 0 in the middle and, like the Moon Kit, 20,000 added to every value
    out = array.array("H")
    for row in range(0, w * h, w):
        for part in (values[row + w // 2:row + w], values[row:row + w // 2]):
            out.extend(v + 20000 for v in part)
    if sys.byteorder != "little":
        out.byteswap()
    with open(os.path.join(OUT, "height.bin"), "wb") as f:
        f.write(out.tobytes())
    return {"w": w, "h": h, "km": 0.0005}


def height_from_tiff():
    """Reads a plain 16-bit TIFF."""
    path = fetch_tiff(MOON + "ldem_16_uint.tif", "height.tif")
    with open(path, "rb") as f:
        data = f.read()
    os.remove(path)
    order = {b"II": "<", b"MM": ">"}.get(data[:2])
    if not order or struct.unpack_from(order + "H", data, 2)[0] != 42:
        raise ValueError("the height map is not a plain TIFF file")
    at = struct.unpack_from(order + "I", data, 4)[0]
    tags = {}
    for i in range(struct.unpack_from(order + "H", data, at)[0]):
        tag, kind, count = struct.unpack_from(order + "HHI", data, at + 2 + i * 12)
        code, size = {3: ("H", 2), 4: ("I", 4)}.get(kind, (None, 0))
        if code:
            where = at + 10 + i * 12
            if size * count > 4:
                where = struct.unpack_from(order + "I", data, where)[0]
            tags[tag] = struct.unpack_from(order + str(count) + code, data, where)
    w, h = tags[256][0], tags[257][0]
    if tags.get(259, (1,))[0] != 1 or tags[258][0] != 16 or 273 not in tags or 279 not in tags:
        raise ValueError("the height map is stored in a way this script cannot read")
    raw = b"".join(data[o:o + n] for o, n in zip(tags[273], tags[279]))[:w * h * 2]
    if len(raw) != w * h * 2:
        raise ValueError("the height map is incomplete")
    values = array.array("H")
    values.frombytes(raw)
    if (order == "<") != (sys.byteorder == "little"):
        values.byteswap()
    if sys.byteorder != "little":
        values.byteswap()
    with open(os.path.join(OUT, "height.bin"), "wb") as f:
        f.write(values.tobytes())
    return {"w": w, "h": h, "km": 0.0005}


def find_ffmpeg():
    """FFmpeg's location, including where winget puts it on Windows before PATH is refreshed."""
    found = shutil.which("ffmpeg")
    base = os.environ.get("LOCALAPPDATA")
    if not found and base:
        places = glob.glob(os.path.join(base, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "ffmpeg.exe"),
                           recursive=True)
        found = places[0] if places else None
    return found


def recording():
    kept = []
    for number, (name, first, last) in enumerate(CLIPS, 1):
        digits = name[4:11]  # for example 1275000 is 127:50:00
        start = int(digits[:3]) * 3600 + int(digits[3:5]) * 60 + int(digits[5:]) - (127 * 3600 + 36 * 60)
        mp3 = fetch(SOUND + name, name)
        with open(mp3, "rb") as f:
            head = f.read(3)
        if not (head == b"ID3" or head[:1] == b"\xff"):
            raise ValueError(f"{name} is not an MP3 file. The page may have moved")
        whole, out = os.path.join(OUT, "whole.wav"), f"clip{number}.wav"
        if shutil.which("afconvert"):  # part of macOS
            command = ["afconvert", "-f", "WAVE", "-d", "LEI16@22050", "-c", "1", mp3, whole]
        elif find_ffmpeg():
            command = [find_ffmpeg(), "-loglevel", "error", "-y", "-i", mp3, "-ar", "22050", "-ac", "1", whole]
        else:
            raise ValueError("no audio converter was found. On Windows or Linux, install ffmpeg")
        subprocess.run(command, check=True)
        with wave.open(whole) as source:
            rate = source.getframerate()
            begin = max(0, first - start)
            end = min(source.getnframes(), (last - start) * rate)
            source.setpos(min(begin * rate, end))
            data = source.readframes(max(0, end - begin * rate))
            with wave.open(os.path.join(OUT, out), "wb") as target:
                target.setparams(source.getparams())
                target.writeframes(data)
        os.remove(whole)
        os.remove(mp3)
        seconds = len(data) / 2 / rate
        if seconds > 1:
            kept.append({"file": out, "start": start + begin, "end": start + begin + seconds})
            print(f"Kept {seconds / 60:.1f} minutes of sound")
    with open(os.path.join(OUT, "audio.json"), "w") as f:
        json.dump(kept, f)


def main():
    os.makedirs(OUT, exist_ok=True)
    problems = []
    meta = {}
    try:  # keep maps that an earlier run already prepared
        with open(os.path.join(OUT, "meta.json")) as f:
            old = json.load(f).get("height")
        if old and os.path.getsize(os.path.join(OUT, "height.bin")) == old["w"] * old["h"] * 2:
            meta["height"] = old
    except (OSError, ValueError, KeyError):
        pass
    picture = os.path.join(OUT, "moon.jpg")
    if os.path.exists(picture) and os.path.getsize(picture) > 1000000:
        print("The Moon map is already here")
    else:
        colour_map()
    jobs = [("recording", recording)]
    if "height" in meta:
        print("The surface heights are already here")
    else:
        jobs.insert(0, ("surface heights", height_map))
    for what, job in jobs:
        try:
            result = job()
            if what == "surface heights":
                meta["height"] = result
        except (OSError, ValueError, KeyError, struct.error, wave.Error, subprocess.CalledProcessError) as e:
            problems.append(f"The {what} could not be added: {e}")
    with open(os.path.join(OUT, "meta.json"), "w") as f:
        json.dump(meta, f)
    print("\n".join(problems + ["Done. Reload http://127.0.0.1:8080/dock"]))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit(f"The Moon map could not be downloaded: {e}")
