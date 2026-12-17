"""Downloads the real surface around the Apollo 11 landing site and prepares it for web/moon.html.

Usage: python3 scripts/prepare_moon.py
It asks NASA's archive for only the strips it needs (about 100 MB, not the full 1 GB)
and writes them to the data/moon folder. Needs nothing but Python 3.

Data: NASA / GSFC / Arizona State University, Lunar Reconnaissance Orbiter Camera,
product NAC_DTM_APOLLO11.
"""
import array
import json
import math
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "moon")
BASE = ("https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/"
        "DATA/SDP/NAC_DTM/APOLLO11/")
HEIGHT = "NAC_DTM_APOLLO11_E008N0234.IMG"
WIDE = "NAC_DTM_APOLLO11_M150361817_2M.IMG"
NEAR = "NAC_DTM_APOLLO11_M150361817_50CM.IMG"
LM_LAT, LM_LON, LM_HEIGHT = 0.67416, 23.47314, -1926  # Wagner et al. 2017
M_PER_DEG = 1737400 * math.pi / 180


def fetch(name, start, end, target, quiet=False):
    """Gets bytes start..end (inclusive) of an archive file."""
    size = end - start + 1
    if os.path.exists(target) and os.path.getsize(target) == size:
        return target
    part, whole = target + ".part", os.path.join(OUT, name)
    show = "-sS" if quiet else "-#"
    if not os.path.exists(whole):
        result = subprocess.run(["curl", "-fL", "--retry", "3", "--max-filesize", str(size + 1000), show,
                                 "-r", f"{start}-{end}", "-o", part, BASE + name])
        if result.returncode == 63:  # the server ignored the range, so take the whole file
            print(f"The archive only offers the whole file. Downloading {name}, which is much larger")
            subprocess.run(["curl", "-fL", "--retry", "3", "-C", "-", "-#", "-o", whole + ".part", BASE + name], check=True)
            os.replace(whole + ".part", whole)
        else:
            result.check_returncode()
    if os.path.exists(whole):
        with open(whole, "rb") as source, open(part, "wb") as f:
            source.seek(start)
            left = size
            while left:
                block = source.read(min(left, 1 << 20))
                if not block:
                    break
                f.write(block)
                left -= len(block)
    if os.path.getsize(part) != size:
        raise ValueError(f"{name}: expected {size} bytes but received {os.path.getsize(part)}")
    os.replace(part, target)
    return target


def read_label(name):
    path = fetch(name, 0, 65535, os.path.join(OUT, name + ".label"), quiet=True)
    with open(path, "rb") as f:
        text = f.read().decode("latin-1")
    values = {}
    for m in re.finditer(r"^\s*(\^?[A-Z_0-9:]+)\s*=\s*([^\r\n]+)", text, re.M):
        values.setdefault(m.group(1), m.group(2).strip())

    def number(key):
        if key not in values:
            raise ValueError(f"{name}: the label has no {key}. It begins:\n{text[:1500]}")
        return float(re.match(r"[-+0-9.eE]+", values[key]).group(0))

    pointer = values.get("^IMAGE", "")
    m = re.search(r"(\d+)\s*(<BYTES>)?\s*\)?$", pointer)
    if not m:
        raise ValueError(f"{name}: cannot find where the image starts ({pointer!r})")
    offset = int(m.group(1)) - 1
    if not m.group(2):
        offset *= int(number("RECORD_BYTES"))
    info = {
        "name": name, "offset": offset, "lines": int(number("LINES")),
        "samples": int(number("LINE_SAMPLES")), "bits": int(number("SAMPLE_BITS")),
        "type": values.get("SAMPLE_TYPE", "").strip('"'),
        "west": number("WESTERNMOST_LONGITUDE"), "east": number("EASTERNMOST_LONGITUDE"),
        "north": number("MAXIMUM_LATITUDE"), "south": number("MINIMUM_LATITUDE"),
        "scale": float(re.match(r"[-+0-9.eE]+", values.get("SCALING_FACTOR", "1")).group(0)),
        "add": float(re.match(r"[-+0-9.eE]+", values.get("OFFSET", "0")).group(0)),
    }
    if info["west"] > info["east"]:
        info["west"], info["east"] = info["east"], info["west"]
    info["res"] = (info["east"] - info["west"]) * M_PER_DEG * math.cos(math.radians(LM_LAT)) / info["samples"]
    info["resN"] = (info["north"] - info["south"]) * M_PER_DEG / info["lines"]
    if not (0.2 < info["res"] < 3 and 0.2 < info["resN"] < 3):
        raise ValueError(f"{name}: unexpected pixel size {info['res']:.2f} x {info['resN']:.2f} m")
    info["col"] = (LM_LON - info["west"]) / (info["east"] - info["west"]) * info["samples"]
    info["row"] = (info["north"] - LM_LAT) / (info["north"] - info["south"]) * info["lines"]
    # The corner coordinates may be rounded, so prefer the map projection values when they agree
    try:
        scale = number("MAP_SCALE")
        scale *= 1000 if scale < 0.1 else 1
        lat0 = number("CENTER_LATITUDE")
        x = M_PER_DEG * math.cos(math.radians(lat0)) * ((LM_LON - number("CENTER_LONGITUDE") + 180) % 360 - 180)
        off_c, off_r = number("SAMPLE_PROJECTION_OFFSET"), number("LINE_PROJECTION_OFFSET")
        turn = M_PER_DEG * math.cos(math.radians(lat0)) * 360
        cols = [a * off_c + b * (x + k * turn) / scale for a in (1, -1) for b in (1, -1) for k in (-1, 0, 1)]
        rows = [a * off_r + b * M_PER_DEG * y / scale for a in (1, -1) for b in (1, -1) for y in (LM_LAT, LM_LAT - lat0)]
        col = min(cols, key=lambda c: abs(c - info["col"]))
        row = min(rows, key=lambda r: abs(r - info["row"]))
        if max(abs(col - info["col"]), abs(row - info["row"])) * scale < 350:
            info.update(col=col, row=row, res=scale, resN=scale)
    except ValueError:
        pass
    return info


def crop(info, west_m, east_m, half_height_m):
    """Pixel window around the landing point, and where its corner lies in metres."""
    lm_col, lm_row = info["col"], info["row"]
    c0 = max(0, round(lm_col + west_m / info["res"]))
    c1 = min(info["samples"], round(lm_col + east_m / info["res"]))
    r0 = max(0, round(lm_row - half_height_m / info["resN"]))
    r1 = min(info["lines"], round(lm_row + half_height_m / info["resN"]))
    place = {"w": c1 - c0, "h": r1 - r0, "res": info["res"], "resN": info["resN"],
             "x0": (c0 - lm_col) * info["res"], "y1": (lm_row - r0) * info["resN"]}
    return c0, r0, place


def read_rows(info, c0, r0, w, h):
    size = info["bits"] // 8
    line = info["samples"] * size
    start = info["offset"] + r0 * line
    path = fetch(info["name"], start, start + h * line - 1,
                 os.path.join(OUT, f"{info['name']}.{r0}-{r0 + h}.raw"))
    kind = info["type"]
    real = "REAL" in kind
    code = {(True, 4): "f", (False, 2): "h", (False, 1): "B"}.get((real, size))
    if not code:
        raise ValueError(f"{info['name']}: unexpected number type {kind} {info['bits']}")
    little = kind.startswith(("PC", "LSB", "VAX"))
    swap = size > 1 and little != (sys.byteorder == "little")
    with open(path, "rb") as f:
        for _ in range(h):
            row = array.array(code)
            row.frombytes(f.read(line))
            if swap:
                row.byteswap()
            yield row[c0:c0 + w]


def make_height(info, c0, r0, place):
    out, last = array.array("f"), None
    for row in read_rows(info, c0, r0, place["w"], place["h"]):
        for v in row:
            z = v * info["scale"] + info["add"]
            if -9000 < z < 9000 and v > -32000:  # otherwise a gap: repeat the last good height
                last = z
            out.append(last if last is not None else float(LM_HEIGHT))
    col, r = int(-place["x0"] / place["res"]), int(place["y1"] / place["resN"])
    found = out[r * place["w"] + col]
    print(f"Height at the landing point: {found:.0f} m (published value {LM_HEIGHT} m)")
    if abs(found - LM_HEIGHT) > 40:
        raise ValueError("The height map does not line up with the landing point")
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()


def make_picture(info, c0, r0, place, limits=None):
    """Converts to 8 bits, stretching between the darkest and brightest half percent."""
    rows = list(read_rows(info, c0, r0, place["w"], place["h"]))
    if limits is None:
        sample = sorted(v for row in rows[::7] for v in row[::7] if v > -32000 and v == v and v != 0)
        if len(sample) < 100:
            raise ValueError(f"{info['name']}: the picture is empty here")
        limits = sample[len(sample) // 200], sample[-len(sample) // 200]
    low, high = limits
    low -= (high - low) * 0.04
    span = (high - low) or 1
    if rows[0].typecode == "f":
        convert = lambda v: min(255, max(0, int((v - low) / span * 255))) if v == v else 0
    else:
        table = bytes(min(255, max(0, int((v - low) / span * 255))) for v in range(-32768, 32768))
        convert = lambda v: table[v + 32768]
    return b"".join(bytes(map(convert, row)) for row in rows), limits


def main():
    os.makedirs(OUT, exist_ok=True)
    print("Reading the file descriptions")
    height, wide, near = read_label(HEIGHT), read_label(WIDE), read_label(NEAR)
    meta = {}

    c0, r0, meta["height"] = crop(height, -3200, 1300, 2100)
    print("Height map, about 20 MB")
    height_bytes = make_height(height, c0, r0, meta["height"])
    if (wide["samples"], wide["lines"]) != (height["samples"], height["lines"]):
        raise ValueError("The 2 m picture and the height map have different sizes")
    print("Wide picture, about 10 MB")
    wide_bytes, limits = make_picture(wide, c0, r0, meta["height"])

    c0, r0, meta["near"] = crop(near, -930, 1118, 1024)
    print("Detailed picture, about 70 MB")
    near_bytes, _ = make_picture(near, c0, r0, meta["near"], limits)  # same brightness scale

    for name, data in (("height.bin", height_bytes), ("wide.bin", wide_bytes), ("near.bin", near_bytes),
                       ("meta.json", json.dumps(meta).encode())):
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(data)
    for name in os.listdir(OUT):
        if name.endswith((".raw", ".part", ".label", ".IMG")):
            os.remove(os.path.join(OUT, name))
    print("Done. Reload http://127.0.0.1:8080/moon")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("The download failed. Check your internet connection and run this again.")
    except (OSError, ValueError) as e:
        sys.exit(f"Could not prepare the surface: {e}")
