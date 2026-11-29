# NEURALROT.EXE

*An infinitely hallucinating terminal screensaver.*

Leave a dead BBS humming. Tune in to a state radio station stuck in 1992. Let a gathering of ASCII cats take over the screen. NEURALROT.EXE runs and records 21 worlds on your machine.

<table>
  <tr>
    <td><a href="docs/channel-pack/screenshots/radio-ministry.png"><img src="docs/channel-pack/screenshots/radio-ministry.png" width="252" alt="RADIO NOVOGRAD terminal screenshot"></a><br><strong>RADIO NOVOGRAD</strong></td>
    <td><a href="docs/channel-pack/screenshots/paranoia-net.png"><img src="docs/channel-pack/screenshots/paranoia-net.png" width="252" alt="PARANOIA.NET terminal screenshot"></a><br><strong>PARANOIA.NET</strong></td>
    <td><a href="docs/channel-pack/screenshots/spectrum-eternal.png"><img src="docs/channel-pack/screenshots/spectrum-eternal.png" width="252" alt="SPECTRUM//ETERNAL terminal screenshot"></a><br><strong>SPECTRUM//ETERNAL</strong></td>
  </tr>
</table>

[Get started](#get-started) · [Choose a world](#all-21-worlds) · [Terminal gallery](#terminal-gallery)

## Get started

Start with the simulated radio waterfall. It runs offline, and you can add Ollama later for worlds that generate dialogue and broadcasts. The steps below support Linux, WSL2, and native Windows x64. [Experimental macOS setup](#try-it-on-macos)

### Linux or Windows via WSL2

On Windows, WSL2 lets you run a Linux shell. If you need WSL, open PowerShell as administrator and run `wsl --install`. Restart if prompted, then open your Linux distribution from Windows Terminal or the Start menu. Run the shell commands below there. [Microsoft’s WSL setup guide](https://learn.microsoft.com/en-us/windows/wsl/install)

In Linux or WSL, you need Git and Python 3.11 or newer with curses, Python’s terminal drawing module. Run the following one line at a time.

```sh
mkdir -p ~/projects
cd ~/projects
git clone https://github.com/Piranov/NEURALROT.EXE.git
cd NEURALROT.EXE
./bin/neuralrot --theme spectrum-eternal
```

Press **Q** to quit. To try a model-driven world, install Ollama inside the same Linux distribution. NEURALROT starts its own local Ollama process and keeps model downloads in the checkout’s `.runtime/models/` directory. [Ollama for Linux](https://ollama.com/download/linux)

```sh
./bin/neuralrot --pull
./bin/neuralrot --theme dead-bbs
```

The first command downloads the default model, Qwen2.5 1.5B, once per checkout. The second opens the BBS. Model loading and the first reply can take a moment.

### Native Windows x64

Open PowerShell in the Windows bundle folder. Keep `NEURALROT.exe` next to its `_internal` folder. The bundle includes Python. [Build the bundle from source](#build-the-windows-bundle-from-source)

```powershell
.\NEURALROT.exe --theme spectrum-eternal
```

Press **Q** to quit. For model-driven worlds, install and start Ollama for Windows before running the commands below. NEURALROT uses its local server at `127.0.0.1:11434`. [Ollama for Windows](https://docs.ollama.com/windows)

```powershell
.\NEURALROT.exe --pull
.\NEURALROT.exe --theme dead-bbs
```

## Tune in

Run these examples from the checkout. With the native Windows bundle, use `.\NEURALROT.exe` in place of `./bin/neuralrot`.

| What you want | Command |
| --- | --- |
| Open a specific world | `./bin/neuralrot --theme radio-ministry` |
| Reduce visual effects | `./bin/neuralrot --theme liminal --observe` |
| Leave on any keystroke | `./bin/neuralrot --theme spectrum-eternal --screensaver` |
| Pick a random world at startup | `./bin/neuralrot --random-theme` |
| Change worlds automatically | `./bin/neuralrot --theme spectrum-eternal --rotate 180` |
| List the theme IDs | `./bin/neuralrot --list-themes` |

In the normal display and observation mode, press **Q**, **Esc**, or **Ctrl+C** to quit. In worlds that respond to **F**, it shakes up the scene. Radio Novograd cuts to a station break, and PARANOIA.NET interrupts the fictional connection. To pick a specific new world, quit and relaunch with its theme ID. Rotation starts with the waterfall in the example above and changes worlds after a dwell of about three minutes. Random selection and rotation can pick worlds that need Ollama.

### All 21 worlds

Use the middle column after `--theme`, for example `./bin/neuralrot --theme liminal`. Worlds marked **Offline** run without Ollama or a model download. Add `--model-assist` to MEOW.EXE or CW//ETERNAL for occasional contributions from a local model.

| World | `--theme` value | What you’ll see |
| --- | --- | --- |
| BRAHMAN.OS | `brahman-os` | An imagined dialogue between Shiva and Vishnu, inspired by Hindu philosophical traditions. |
| BRAINROT//MAXIMUM | `brainrot-maximum` | An endless local-model artpack of strange lettering, broken memes, and tiny glyph sculptures. |
| CW//ETERNAL | `cw-eternal` | **Offline.** Fictional Morse beacons, call signs, and long silences. |
| DEAD BBS | `dead-bbs` | An abandoned dial-up board has one unread message. |
| DEMO//ROT | `demo-rot` | A release note credits a process that is still running. |
| DUNGEON//1983 | `dungeon-1983` | Watch an autonomous player solve two original text adventures in an amber terminal. |
| EQUATION//INFINITY | `equation-infinity` | **Offline.** An endless blackboard of symbolic derivations and speculative mathematics. |
| HOT//PLUG | `hot-plug` | Two machines fall for each other over a private wire. Letters, outages and questionable compatibility follow. |
| IRC WARS | `irc-wars` | Eight dial-up regulars rotate through #elite, trading filthy jabs, bogus releases and petty kickbans. |
| KOMBINAT | `kombinat` | A 1992 industrial mainframe accepts forms from a missing branch. |
| LIMINAL.EXE | `liminal` | Two surveyors compare conflicting maps of carpeted corridors and empty pools. |
| MEOW.EXE | `meow` | **Offline.** Multilingual meows, purrs, and blinking ASCII cats. |
| MIDDLE MANAGEMENT FROM HELL | `management-hell` | At Ninefold Systems, finishing an impossible assignment is evidence you can take on another. |
| n00b h4ck3r | `noob-hacker` | An overconfident operator looks for hacking skills in a plain Debian-style Bash session. |
| PARANOIA.NET | `paranoia-net` | A pirate host, anonymous sources, and case boards link numbered exhibits to increasingly impossible plots. |
| PHOSPHOR | `phosphor` | A municipal fibre ring has an unexpected fifth station. |
| QUEST//UNHINGED | `quest-unhinged` | An impulsive player and a deadpan narrator invent an impossible text adventure one command at a time. |
| RADIO NOVOGRAD | `radio-ministry` | A state station stuck in 1992 broadcasts impossible weather, industrial triumphs, and the occasional correction. |
| SIGLOST | `siglost` | A fading radio repeater loses packets and gains stations. |
| SPECTRUM//ETERNAL | `spectrum-eternal` | **Offline.** A simulated receiver draws a live spectrum trace and scrolling waterfall. |
| VAPOR//199X | `vapor-199x` | An empty mall advertises products and memories over the PA. |

### Terminal gallery

Click a screenshot to open it at full size. [Sample recordings and world settings](docs/channel-pack/README.md)

<table>
  <tr>
    <td><a href="docs/channel-pack/screenshots/brahman-os.png"><img src="docs/channel-pack/screenshots/brahman-os.png" width="252" alt="BRAHMAN.OS terminal screenshot"></a><br><strong>BRAHMAN.OS</strong></td>
    <td><a href="docs/channel-pack/screenshots/brainrot-maximum.png"><img src="docs/channel-pack/screenshots/brainrot-maximum.png" width="252" alt="BRAINROT//MAXIMUM terminal screenshot"></a><br><strong>BRAINROT//MAXIMUM</strong></td>
    <td><a href="docs/channel-pack/screenshots/cw-eternal.png"><img src="docs/channel-pack/screenshots/cw-eternal.png" width="252" alt="CW//ETERNAL terminal screenshot"></a><br><strong>CW//ETERNAL</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/dead-bbs.png"><img src="docs/channel-pack/screenshots/dead-bbs.png" width="252" alt="DEAD BBS terminal screenshot"></a><br><strong>DEAD BBS</strong></td>
    <td><a href="docs/channel-pack/screenshots/demo-rot.png"><img src="docs/channel-pack/screenshots/demo-rot.png" width="252" alt="DEMO//ROT terminal screenshot"></a><br><strong>DEMO//ROT</strong></td>
    <td><a href="docs/channel-pack/screenshots/dungeon-1983.png"><img src="docs/channel-pack/screenshots/dungeon-1983.png" width="252" alt="DUNGEON//1983 terminal screenshot"></a><br><strong>DUNGEON//1983</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/equation-infinity.png"><img src="docs/channel-pack/screenshots/equation-infinity.png" width="252" alt="EQUATION//INFINITY terminal screenshot"></a><br><strong>EQUATION//INFINITY</strong></td>
    <td><a href="docs/channel-pack/screenshots/hot-plug.png"><img src="docs/channel-pack/screenshots/hot-plug.png" width="252" alt="HOT//PLUG terminal screenshot"></a><br><strong>HOT//PLUG</strong></td>
    <td><a href="docs/channel-pack/screenshots/irc-wars.png"><img src="docs/channel-pack/screenshots/irc-wars.png" width="252" alt="IRC WARS terminal screenshot"></a><br><strong>IRC WARS</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/kombinat.png"><img src="docs/channel-pack/screenshots/kombinat.png" width="252" alt="KOMBINAT terminal screenshot"></a><br><strong>KOMBINAT</strong></td>
    <td><a href="docs/channel-pack/screenshots/liminal.png"><img src="docs/channel-pack/screenshots/liminal.png" width="252" alt="LIMINAL.EXE terminal screenshot"></a><br><strong>LIMINAL.EXE</strong></td>
    <td><a href="docs/channel-pack/screenshots/management-hell.png"><img src="docs/channel-pack/screenshots/management-hell.png" width="252" alt="MIDDLE MANAGEMENT FROM HELL terminal screenshot"></a><br><strong>MIDDLE MANAGEMENT FROM HELL</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/meow.png"><img src="docs/channel-pack/screenshots/meow.png" width="252" alt="MEOW.EXE terminal screenshot"></a><br><strong>MEOW.EXE</strong></td>
    <td><a href="docs/channel-pack/screenshots/noob-hacker.png"><img src="docs/channel-pack/screenshots/noob-hacker.png" width="252" alt="n00b h4ck3r terminal screenshot"></a><br><strong>n00b h4ck3r</strong></td>
    <td><a href="docs/channel-pack/screenshots/paranoia-net.png"><img src="docs/channel-pack/screenshots/paranoia-net.png" width="252" alt="PARANOIA.NET terminal screenshot"></a><br><strong>PARANOIA.NET</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/phosphor.png"><img src="docs/channel-pack/screenshots/phosphor.png" width="252" alt="PHOSPHOR terminal screenshot"></a><br><strong>PHOSPHOR</strong></td>
    <td><a href="docs/channel-pack/screenshots/quest-unhinged.png"><img src="docs/channel-pack/screenshots/quest-unhinged.png" width="252" alt="QUEST//UNHINGED terminal screenshot"></a><br><strong>QUEST//UNHINGED</strong></td>
    <td><a href="docs/channel-pack/screenshots/radio-ministry.png"><img src="docs/channel-pack/screenshots/radio-ministry.png" width="252" alt="RADIO NOVOGRAD terminal screenshot"></a><br><strong>RADIO NOVOGRAD</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/siglost.png"><img src="docs/channel-pack/screenshots/siglost.png" width="252" alt="SIGLOST terminal screenshot"></a><br><strong>SIGLOST</strong></td>
    <td><a href="docs/channel-pack/screenshots/spectrum-eternal.png"><img src="docs/channel-pack/screenshots/spectrum-eternal.png" width="252" alt="SPECTRUM//ETERNAL terminal screenshot"></a><br><strong>SPECTRUM//ETERNAL</strong></td>
    <td><a href="docs/channel-pack/screenshots/vapor-199x.png"><img src="docs/channel-pack/screenshots/vapor-199x.png" width="252" alt="VAPOR//199X terminal screenshot"></a><br><strong>VAPOR//199X</strong></td>
  </tr>
</table>

## Speed up a live session

Use the [fast preset](config.fast.toml) with your current model. From a Windows bundle, first save a copy of the file in the bundle folder.

```sh
./bin/neuralrot --theme brainrot-maximum --settings ./config.fast.toml
```

The preset disables simulated typing, sets the pause to 0.2 seconds, and sets the generation duty cycle to 85%. If you use a custom config, copy those three settings into it to keep your other settings.

If generation still takes too long, try the smaller Qwen2.5 0.5B model. Run the first line once to download it.

```sh
./bin/neuralrot --pull --model qwen2.5:0.5b
./bin/neuralrot --theme brainrot-maximum --model qwen2.5:0.5b --settings ./config.fast.toml
```

The smaller model can write faster on the CPU, though it may produce simpler drawings or miss the brief more often. You can also try adding `--threads 4` if you have CPU capacity to spare. The default is two threads.

## Recordings

NEURALROT saves live output as it runs. Once a session has saved output, you can find it, replay it offline, or continue the world from its saved state.

```sh
./bin/neuralrot --list-sessions
./bin/neuralrot --replay latest --speed 3
./bin/neuralrot --resume latest
```

- **Replay** plays an existing recording. `--speed` applies only to replay. A value of `3` triples the original pace. The range is `0.01` to `1000`.
- **Resume** generates new output from where the recording left off. Model-driven worlds need Ollama again.

Replace `latest` with an ID from `--list-sessions` to pick a specific recording. On Linux and WSL, recordings live in `~/.local/state/neuralrot/` by default. On Windows, they live in `%LOCALAPPDATA%\neuralrot\recordings`.

## How the worlds run

Ollama writes dialogue, readings, and text art locally. NEURALROT’s private Linux runner uses the CPU. The worlds handle their own scenery and state, from adventure inventories to procedural Morse beacons. The ROT engine can change the scene or transmission when a model-driven world gets stuck repeating itself.

- BRAINROT//MAXIMUM asks the model for one small piece of text art at a time. A scrap of a recent drawing sometimes seeds the next one. Color and placement vary as the screen follows the newest artwork. Press `F` in the live view to clear the creative context. [Raw completion and model settings](docs/channel-pack/README.md#brainrotmaximum)
- Radio Novograd follows a broadcast schedule. One announcer reads each dispatch between procedural station breaks. [Station guide and sample broadcasts](docs/novograd/README.md)
- PARANOIA.NET builds fictional exhibit boards from its active case. Use `--intensity` to set its pace and alarm frequency. [Field guide and captures](docs/paranoia/README.md)
- DUNGEON//1983 loads the Blackwater keep and the snowbound Meridian observatory in turn. The local model plays one command at a time. The game keeps the map, puzzles, inventory and score. Each ending loads a fresh adventure. [Sample adventure](docs/channel-pack/transcripts/dungeon-1983.txt)
- HOT//PLUG pairs recognizable computers across eras. Their hardware, operating systems, and shared history shape the private messages the local model writes. Letters and outages can interrupt an argument or make it stranger. Run `./bin/neuralrot --theme hot-plug --romance-intensity thermal-runaway` to turn up the drama. [HOT//PLUG presets and private line](docs/channel-pack/README.md#hotplug)
- IRC WARS runs a fictional channel with its own roster, modes and kickbans. Watch a fake release or a bad screenshot turn into a fight. [IRC WARS channel log and editable culture](docs/channel-pack/README.md#irc-wars)
- n00b h4ck3r runs one simulated Bash prompt. Commands can create files and change directories inside the session. [Sample shell session](docs/channel-pack/transcripts/noob-hacker.txt)
- MIDDLE MANAGEMENT FROM HELL lets the local model write both sides of a private workplace feud. The ticket ledger records assignments and deadlines while HR, payroll, and calendar notices give the director and clerk fresh reasons to fight. [Sample Ninefold thread](docs/channel-pack/transcripts/management-hell.txt)

## Troubleshooting

- **The launcher reports a missing Python module.** In Linux or WSL, check `/usr/bin/python3 --version` and `/usr/bin/python3 -c 'import curses'`. The launcher uses that Python interpreter.
- **The theme name isn’t recognized.** Run `./bin/neuralrot --list-themes` and use the theme ID at the start of the line.
- **Ollama or the model is missing.** Check `ollama --version` in the same shell on Linux or WSL. In native Windows, check that the Ollama app is running. Run `--pull` through the NEURALROT launcher. If you chose a model with `--model`, use the same value when downloading and launching.
- **A second live session won’t start.** Quit the first session or pass a different recording folder with `--state-dir`. Only one live session can write to a recording folder at a time.
- **The display keeps waiting for a carrier.** Add `--debug` to reveal retry details, or add `--headless --turns 3` for a short plain-text run. Use `--diagnostics latest` to read retained retry and ROT events for the latest recording.

## Optional setup

### Short launcher command

On Linux or WSL, run these lines from the checkout if `~/.local/bin` is on your `PATH`.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/bin/neuralrot" ~/.local/bin/neuralrot
```

This lets you run `neuralrot` from any directory. NEURALROT also works in a normal tmux pane. The optional binding opens a popup with **Prefix**, then **Shift+R**, using the short launcher command. [tmux binding](contrib/neuralrot.tmux.conf)

### User settings

Run `./bin/neuralrot --config` to find the path for your user config. It defaults to `~/.config/neuralrot/config.toml` on Linux and WSL and `%APPDATA%\neuralrot\config.toml` on Windows. Copy only the settings you want to override. Use `--settings` to select a different settings file for one launch. CLI flags take precedence over that file, which takes precedence over theme defaults. [Example config](config.example.toml)

### Launch WSL from PowerShell

If you followed the WSL quick start, run this in PowerShell to open the waterfall. Adjust the checkout path if you cloned elsewhere.

```powershell
wsl.exe -- bash -lc "cd ~/projects/NEURALROT.EXE && ./bin/neuralrot --theme spectrum-eternal"
```

### Build the Windows bundle from source

Open the checkout in native PowerShell with Windows Python 3.11 installed. The build uses PyInstaller and the Windows curses adapter.

```powershell
python -m venv .venv-win
.\.venv-win\Scripts\python.exe -m pip install -r .\requirements-windows-build.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1 -Python "$PWD\.venv-win\Scripts\python.exe"
.\dist\NEURALROT\NEURALROT.exe --theme spectrum-eternal
```

Copy the entire `dist\NEURALROT` folder to run the bundle on another x64 Windows machine.

### Try it on macOS

macOS support is experimental and untested. Open Terminal and use Python 3.11 or newer with curses. From the checkout, try a procedural world.

```sh
python3 -m neuralrot --theme spectrum-eternal
```

For a model-driven world, start Ollama for macOS and run `ollama pull qwen2.5:1.5b`. Save the setting below in your user config, which defaults to `~/.config/neuralrot/config.toml`. macOS needs an already running Ollama server because the private runner uses Linux process management. [Ollama for macOS](https://docs.ollama.com/macos)

```toml
endpoint = "http://127.0.0.1:11434"
```

```sh
python3 -m neuralrot --theme dead-bbs
```

## Tests and license

On Linux or WSL, run `/usr/bin/python3 -m unittest discover -s tests -v` from the checkout. For the native Windows tests, run `.\.venv-win\Scripts\python.exe -m unittest discover -s tests -p test_windows.py -v`.

Released under [CC0 1.0 Universal](LICENSE).
