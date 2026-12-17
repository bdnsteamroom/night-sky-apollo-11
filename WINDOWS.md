# Set up on Windows

Run the night sky, the Apollo 11 landing and the docking in your browser on a Windows PC.

**Head tracking with AirPods works only on a Mac.** On Windows, look around with the arrow keys or by dragging. You can still listen through any headphones.

## What you need

- Windows 10 or 11, with a current version of Chrome or Edge
- **Python 3**, which this project can't run without. The steps below show how to check for it and install it
- An internet connection for the setup, which downloads a few hundred MB

You don't need Xcode or the `mac-app` folder. They are only for the Mac.

## 1. Install Python 3

Press the Windows key, type `PowerShell` and press Enter. Use a normal window, not **Run as administrator**. Then run:

```powershell
py --version
```

If you see `Python 3` followed by more numbers, go to step 2. If you are asked whether to install Python, type `Y` and press Enter.

If you get an error instead:

1. Go to <https://www.python.org/downloads/> and click the download button for Windows.
2. Open the downloaded file and follow the steps to install it.
3. Close PowerShell, open it again, and repeat the check.

## 2. Download the project

1. On the GitHub page, choose **Code > Download ZIP**.
2. In Downloads, right-click `night-sky-apollo-11-main.zip`, choose **Extract All**, then **Extract**.
3. Open the extracted folder. If it only contains another folder called `night-sky-apollo-11-main`, open that one too. You are in the right place when you can see `mac_relay.py`.

## 3. Open PowerShell in that folder

In the File Explorer window that shows `mac_relay.py`, click the address bar, type `powershell` and press Enter.

Use this PowerShell window for all the commands below.

## 4. Set up (once)

Install two helpers, which convert the maps and recordings:

```powershell
py -m pip install pillow
winget install Gyan.FFmpeg
```

If you are asked to agree to terms, type `Y` and press Enter.

Then download the real Moon maps and the 1969 recordings:

```powershell
py scripts/prepare_moon.py
py scripts/prepare_audio.py
py scripts/prepare_dock.py
```

You can skip this whole step. The night sky works without it, and the landing and docking then show an invented Moon with no recordings.

## 5. Run it

```powershell
py mac_relay.py
```

Despite its name, `mac_relay.py` runs on Windows too. Leave the window open, go to <http://127.0.0.1:8080> and choose a page.

Press **Ctrl+C** in PowerShell to stop. To run it again another day, repeat steps 3 and 5.

## Controls

| Control | What it does |
| --- | --- |
| Arrow keys, or drag | Look around |
| Scroll | Zoom |
| P | Play or pause (landing and docking) |
| Click | Read about what is in the ring (night sky) |

Recordings play only in real time. On the docking page, choose **Real time** to hear them.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| `can't open file ... mac_relay.py` | PowerShell is in the wrong folder. Repeat step 3 |
| `No audio converter was found` | Run `winget install Gyan.FFmpeg`, then the `prepare` command again |
| `Only one usage of each socket address` | It is already running in another window. Press Ctrl+C there, then try again |
| `Placeholder Moon` | The maps are missing. Repeat step 4 |
| `No head data` | This is normal on Windows |
| `Using the backup` or `using a smaller one` | Nothing is wrong. The script found another source for the map |
