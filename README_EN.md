# CAD-Skills CrownBridge

**Give it a few parameters. It builds the parts in the CrownCAD of the Bell platform, assembles them and checks the result.**

The Bell education platform (`v2.bell-lab.com`) embeds the web version of CrownCAD. This project drives it with a local script and a Chrome extension. The parts and assemblies have complete feature trees, so you can keep editing them. It is a companion to [CAD-Skills](https://github.com/MEspeace/CAD-Skills).

[中文](README.md) · The detailed documents are in Chinese.

![Two meshing helical gears in CrownCAD](docs/images/gear-bell.png)

## What it does

- **A pair of helical gears.** One part file per gear, then centre distance and gear mate in an assembly. It turns the pair, checks interference, saves, reopens and checks again.
- **A flange and a rod.** Two part files, mated on one axis with a 13 mm face distance.
- **Drawings.** With `--drawing`, one dimensioned 1:1 sheet per part in Bell's 工程图绘制. A dimension is placed only when the value measured by the page equals the one in the job.

Gears can go to Bell directly, or be built, mated and checked in local SolidWorks first. Only a passed check is handed on.

## Requirements

- Windows and Python 3.10, no extra packages
- Chrome and a Bell account that can create part and assembly files. The Chinese interface is required.
- For the SolidWorks route: SolidWorks 2025 and [CAD-Skills](https://github.com/MEspeace/CAD-Skills) in a folder next to this repository

## Install

```powershell
git clone https://github.com/MEspeace/CAD-Skills-CrownBridge.git
```

```powershell
Set-Location .\CAD-Skills-CrownBridge\CrownBridge
```

```powershell
py -3.10 -X utf8 .\configure.py
```

Open `chrome://extensions`, turn on developer mode, choose "Load unpacked" and select the generated `CrownBridge\extension` folder. It holds a random key for your computer, so do not share it. Then sign in to Bell and refresh the page.

## Use

Keep exactly one Bell tab open, on the 三维设计 (part) list. The number is part of every file name and can be used once.

```powershell
py -3.10 -X utf8 -B -u .\gear_run.py 7001 --teeth 24 --module 3 --helix 15 --width 24 --bore 24
```

Add `--via solidworks` to check the pair in SolidWorks first. Close your own SolidWorks before that. The Bell tab may stay in the background or minimized during a run. A run is complete only when it prints `PASS`, usually after 6 to 10 minutes. To continue a stopped run, return to the part list and use:

```powershell
py -3.10 -X utf8 -B -u .\gear_run.py 7001 --resume
```

Add `--drawing` to either assembly command to draw the parts afterwards. For parts that exist already:

```powershell
py -3.10 -X utf8 -B -u .\drawing_run.py ..\Gear\job-7001.json ..\Flange\benchmark\drawing-7001
```

Tolerances, surface finish, material and technical notes are left to you. Gear teeth are drawn as cut, not in the simplified form of the standard.

Every run creates two parts and one assembly in your Bell account, and two drawings with `--drawing`. The script never deletes files.

## Limits

- Check the result yourself before any production use. Strength, accuracy grade and manufacturability are not covered.
- Bell's helical gear is not an exact helical surface. Judging by volume, the teeth sink by about 0.05 to 0.2 mm in the middle of the width. Use the SolidWorks part when the tooth form matters.
- In Bell the two gears need equal tooth counts, opposite hands and a 20 degree pressure angle.
- Changes to the Bell or CrownCAD pages can break the script.

See [SECURITY.md](SECURITY.md) for what the extension can access.

## Contributors

Developed by **[mespeace](https://github.com/MEspeace)** with assistance from **[Claude](https://github.com/claude)** and **[Codex](https://github.com/codex)**.

A personal project, not affiliated with Bell, CrownCAD or Dassault Systèmes. All names belong to their owners. Follow the terms of the platforms you use.

[MIT license](LICENSE)
