# Night sky and Apollo 11 viewer

Three interactive pages that run on your own computer:

- **Night sky:** stars, planets, satellites and space stations over Barcelona, live. Click a satellite to see its path
- **Apollo 11 landing:** the full descent, from undocking from Columbia to touchdown, with the guidance computer display. You can watch from outside, or from inside the cabin as Aldrin or Armstrong
- **Apollo 11 docking:** Eagle returning to Columbia in lunar orbit

**On Windows?** Follow the [Windows guide](WINDOWS.md) instead of the steps below. Everything works except AirPods head tracking, which needs a Mac.

## What you need (Mac)

- A Mac with macOS 14 or later, and a current version of Chrome or Safari
- AirPods 3, AirPods 4, any AirPods Pro, or AirPods Max for head tracking
- **Apple's Command Line Tools**, which include the two things this project can't run without: `python3` and the Swift compiler. You don't need the full Xcode app
- An internet connection for the setup, which downloads a few hundred MB

### Install the Command Line Tools

Do this before anything else. Open Terminal and run:

```bash
xcode-select --install
```

Click **Install** in the window that opens and wait for it to finish. If Terminal says the tools are already installed, carry on.

Then check that both are ready:

```bash
python3 --version
xcrun swiftc --version
```

Each command should print a version number. If either one shows an error, the setup below won't work.

## Download

1. On the GitHub page, choose **Code > Download ZIP**.
2. Open your Downloads folder. If you see a ZIP file, double-click it to unzip it.
3. You should now have a folder called `night-sky-apollo-11-main`. Leave it in Downloads, because the commands below expect it there.

If you move or rename the folder, type `cd` and a space, drag the folder into Terminal, and press Return, instead of using the `cd` command below.

## Set up (once)

Open Terminal and run:

```bash
cd ~/Downloads/night-sky-apollo-11-main
bash mac-app/build.sh              # builds the AirPods Sender app
python3 scripts/prepare_moon.py    # real surface at the landing site
python3 scripts/prepare_audio.py   # 1969 recordings for the landing
python3 scripts/prepare_dock.py    # whole Moon for both, recording for the docking
```

## Run it

1. Put your AirPods in and open **AirPods Sender**.
2. In Terminal, run:

   ```bash
   cd ~/Downloads/night-sky-apollo-11-main
   python3 mac_relay.py
   ```

3. Open <http://127.0.0.1:8080>, choose a page, look straight at the screen and press the **space bar**.

Press **Ctrl+C** in Terminal to stop.

## Lying down

Use this to look at a picture projected on the ceiling.

1. In AirPods Sender, choose **Lying down**. An 8-second countdown starts.
2. Lie on your back and look at the middle of the picture. Keep still until you hear the chime.
3. Turn your head from side to side, or nod, to look around.

Click **Centre** to start the countdown again. Choose **Sitting** to go back to normal.

The landing starts on **Auto speed**: real time for the key moments, faster in between. The whole descent takes about 22 minutes that way, and over two and a half hours in real time.

Recordings play only in real time. On the docking page, choose **Real time** to hear them.

## Testing without AirPods

With `mac_relay.py` running, open a second Terminal window in this folder and run:

```bash
python3 scripts/fake_airpods.py 127.0.0.1
```

This sends made-up head movement to the pages.

## What is in this folder

```
mac_relay.py     serves the pages and passes on the head movement (Mac and Windows)
WINDOWS.md       how to set up and run it on Windows
web/             the start page, its background photo and the three viewers
scripts/         downloads the maps and recordings, and sends test movement
mac-app/         source, icon and build script for AirPods Sender (Mac only)
data/            created by the scripts, not part of the repository
```

## How accurate is it?

The landing and docking are reconstructions. Each has a **What is real?** button that shows which parts are measured, calculated, estimated or invented.

## Data and credits

These are downloaded by the scripts and are not included with the code:

- **Landing site maps:** NASA / GSFC / Arizona State University, Lunar Reconnaissance Orbiter Camera
- **Whole-Moon maps:** NASA's Scientific Visualization Studio, CGI Moon Kit. Backup for the surface heights: LOLA science team, MIT
- **1969 recordings:** NASA Public Affairs, from the Apollo Lunar Surface Journal and the Apollo Flight Journal. Clips courtesy of John Stoll, NASA Johnson Space Center
- **Satellite orbits:** CelesTrak

The photo on the start page is included. It shows Eagle returning from the Moon on 21 July 1969, taken by Michael Collins: NASA, AS11-44-6642. It has been rotated and cropped, and its colours adjusted. It is not covered by this project's MIT License.

Star data and two code libraries are built into `web/sky.html`. Their licences are in `THIRD_PARTY_LICENSES.txt`.

This project is not connected with NASA or Apple.

## Licence

The code in this project is under the MIT License. See `LICENSE`. The star data and libraries built into `web/sky.html` keep their own licences, listed in `THIRD_PARTY_LICENSES.txt`.
