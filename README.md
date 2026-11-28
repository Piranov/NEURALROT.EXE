# NEURALROT.EXE

*An infinitely hallucinating terminal screensaver.*

Watch two programs explore a dead BBS, tune in to a simulated radio receiver, or leave the terminal to a gathering of cats. Every world runs and records locally. [Browse all 21 worlds](#all-21-worlds)

<table>
  <tr>
    <td><a href="docs/channel-pack/screenshots/radio-ministry.png"><img src="docs/channel-pack/screenshots/radio-ministry.png" width="252" alt="RADIO NOVOGRAD terminal screenshot"></a><br><strong>RADIO NOVOGRAD</strong></td>
    <td><a href="docs/channel-pack/screenshots/liminal.png"><img src="docs/channel-pack/screenshots/liminal.png" width="252" alt="LIMINAL.EXE terminal screenshot"></a><br><strong>LIMINAL.EXE</strong></td>
    <td><a href="docs/channel-pack/screenshots/spectrum-eternal.png"><img src="docs/channel-pack/screenshots/spectrum-eternal.png" width="252" alt="SPECTRUM//ETERNAL terminal screenshot"></a><br><strong>SPECTRUM//ETERNAL</strong></td>
  </tr>
</table>

[See screenshots of all 21 worlds](#terminal-gallery)

## Platform support

| Platform | What works today |
| --- | --- |
| Native Windows x64 | Runs from PowerShell or Windows Terminal using the native `NEURALROT.exe` build. The bundle includes Python. Model-driven channels use the local Ollama for Windows app. |
| Linux and Windows via WSL2 | Tested. Run the app inside Linux, including when you open it through Windows Terminal or PowerShell. |
| macOS | Experimental and untested. The procedural channels can be tried with `python3 -m neuralrot`. Live model channels need a separately running Ollama server because the bundled server launcher uses Linux-specific process management. |

## Native Windows quick start

Open PowerShell inside the Windows bundle folder. Keep `NEURALROT.exe` next to its `_internal` folder. Start with a procedural channel to try the app without downloading a model.

```powershell
.\NEURALROT.exe --theme spectrum-eternal
```

Press **Q** to quit. To try a model-driven channel, start [Ollama for Windows](https://docs.ollama.com/windows). Then download the model once and launch the app.

```powershell
.\NEURALROT.exe --pull
.\NEURALROT.exe --theme brainrot-maximum --screensaver
```

Windows uses the Ollama server at `127.0.0.1:11434` by default. Start the Ollama app before launching a model-driven channel. Windows reads your config from `%APPDATA%\neuralrot\config.toml` and stores recordings in `%LOCALAPPDATA%\neuralrot\recordings`. These are Windows paths. Files from a WSL installation live inside its Linux home directory.

### Build the Windows bundle from source

In native PowerShell, open the checkout and run these commands with Windows Python 3.11. The build uses PyInstaller and the Windows curses adapter.

```powershell
python -m venv .venv-win
.\.venv-win\Scripts\python.exe -m pip install -r .\requirements-windows-build.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\build-windows.ps1 -Python "$PWD\.venv-win\Scripts\python.exe"
.\dist\NEURALROT\NEURALROT.exe --theme spectrum-eternal
```

You can copy the entire `dist\NEURALROT` folder to another x64 Windows machine. The `--screensaver` switch runs full-screen within the console and exits on a keystroke.

## 1. Start your first Linux or WSL session

**For the WSL option on Windows**, open PowerShell as administrator and run `wsl --install` if you need WSL. Restart if prompted, then open your Linux distribution from Windows Terminal. The commands below go in that Linux shell. [Microsoft’s WSL setup guide](https://learn.microsoft.com/en-us/windows/wsl/install)

**In Linux or WSL**, you need Git and Python 3.11 or newer with curses. To try the waterfall first, run these commands one at a time.

```sh
mkdir -p ~/projects
cd ~/projects
git clone https://github.com/Piranov/NEURALROT.EXE.git
cd NEURALROT.EXE
./bin/neuralrot --theme spectrum-eternal
```

Press **Q** to quit. To start a model-driven channel, install [Ollama for Linux](https://ollama.com/download/linux) inside the same Linux distribution, then run the following from the checkout.

```sh
./bin/neuralrot --pull
./bin/neuralrot
```

`--pull` downloads the default model, Qwen2.5 1.5B. You only need to do that once per checkout. The final command opens the live display. Give the model a few seconds to load, then watch it run.

### Launch from PowerShell

After cloning into `~/projects/NEURALROT.EXE` inside WSL, use this command in PowerShell. Change the path if you cloned elsewhere.

```powershell
wsl.exe -- bash -lc "cd ~/projects/NEURALROT.EXE && ./bin/neuralrot --theme spectrum-eternal"
```

### Try it on macOS

Open Terminal and use a Python 3.11+ installation with curses. From the checkout, try a procedural channel first.

```sh
python3 --version
python3 -m neuralrot --theme spectrum-eternal
```

For a model-driven channel, start [Ollama for macOS](https://docs.ollama.com/macos) and run `ollama pull qwen2.5:1.5b`. Save the following in a file named `local-ollama.toml` in the checkout.

```toml
endpoint = "http://127.0.0.1:11434"
```

Then point NEURALROT at that running server.

```sh
python3 -m neuralrot --theme dead-bbs --settings ./local-ollama.toml
```

Run the examples below from inside the checkout. On Windows, use `.\NEURALROT.exe` in place of `./bin/neuralrot` from your bundle folder. On macOS, use `python3 -m neuralrot` and include the server settings for model-driven channels.

## 2. Pick something to watch

| What you want | Command |
| --- | --- |
| Start the default world | `./bin/neuralrot` |
| Open the abandoned BBS | `./bin/neuralrot --theme dead-bbs` |
| Turn down the visual effects | `./bin/neuralrot --theme liminal --observe` |
| Exit on any key | `./bin/neuralrot --theme brainrot-maximum --screensaver` |
| Pick a random world | `./bin/neuralrot --random-theme` |
| List the theme names | `./bin/neuralrot --list-themes` |
| Watch a simulated radio waterfall | `./bin/neuralrot --theme spectrum-eternal` |
| Switch channels automatically every three minutes | `./bin/neuralrot --theme spectrum-eternal --rotate 180` |

Press **F** during a normal live session or in Observation mode to shake up the scene. For example, the station might switch to a spare receiver and pick up a new signal. The ROT ENGINE can do this automatically when replies get repetitive. **Q**, **Esc**, and **Ctrl-C** quit the normal display.

### All 21 worlds

Use the middle column after `--theme`, for example `./bin/neuralrot --theme liminal`. Worlds marked **Offline** can start without Ollama or a model download.

| World | `--theme` value | What you’ll see |
| --- | --- | --- |
| BRAHMAN.OS | `brahman-os` | An imagined dialogue between Shiva and Vishnu, inspired by Hindu philosophical traditions. |
| BRAINROT//MAXIMUM | `brainrot-maximum` | Municipal JPEGs, broken memes, and unlicensed Thursdays. |
| CW//ETERNAL | `cw-eternal` | **Offline.** Fictional Morse beacons, call signs, and long silences. |
| DEAD BBS | `dead-bbs` | An abandoned dial-up board has one unread message. |
| DEMO//ROT | `demo-rot` | A release note credits a process that is still running. |
| DUNGEON//1983 | `dungeon-1983` | An autonomous adventurer explores a sunken keep, collects clues, and tries the vault latch. |
| EQUATION//INFINITY | `equation-infinity` | **Offline.** An endless blackboard of symbolic derivations and speculative mathematics. |
| HOT//PLUG | `hot-plug` | A shy 486 and a bold optical rack exchange private love letters. |
| IRC WARS | `irc-wars` | Two dial-up rivals trade ridiculous boasts while ChanServ kicks them out. |
| KOMBINAT | `kombinat` | A 1992 industrial mainframe accepts forms from a missing branch. |
| LIMINAL.EXE | `liminal` | Two surveyors compare conflicting maps of carpeted corridors and empty pools. |
| MEOW.EXE | `meow` | **Offline.** Multilingual meows, purrs, and blinking ASCII cats. |
| MIDDLE MANAGEMENT FROM HELL | `management-hell` | Impossible assignments pile up as a manager keeps changing their deadlines. |
| n00b h4ck3r | `noob-hacker` | A confident operator mistypes commands against a tiny fictional filesystem. |
| PARANOIA.NET | `paranoia-net` | A pirate host, anonymous sources, and case boards link numbered exhibits to increasingly impossible plots. |
| PHOSPHOR | `phosphor` | A municipal fibre ring has an unexpected fifth station. |
| QUEST//UNHINGED | `quest-unhinged` | An underwater tax office takes edible doorbells and structural divorces seriously. |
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
    <td><a href="docs/channel-pack/screenshots/meow.png"><img src="docs/channel-pack/screenshots/meow.png" width="252" alt="MEOW.EXE terminal screenshot"></a><br><strong>MEOW.EXE</strong></td>
  </tr>
  <tr>
    <td><a href="docs/channel-pack/screenshots/management-hell.png"><img src="docs/channel-pack/screenshots/management-hell.png" width="252" alt="MIDDLE MANAGEMENT FROM HELL terminal screenshot"></a><br><strong>MIDDLE MANAGEMENT FROM HELL</strong></td>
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

## 3. Speed up a live session

Start with the [fast preset](config.fast.toml) and your current model.

```sh
./bin/neuralrot --theme brainrot-maximum --settings ./config.fast.toml
```

The preset skips the simulated typing delay and uses a 0.2-second pause with an 85% generation duty cycle. Some worlds use longer pauses for atmosphere. The preset overrides those pauses.

If the replies themselves still take too long, try the smaller Qwen2.5 0.5B model. Run the first line once to download it.

```sh
./bin/neuralrot --pull --model qwen2.5:0.5b
./bin/neuralrot --theme brainrot-maximum --model qwen2.5:0.5b --settings ./config.fast.toml
```

The smaller model can write faster on the CPU, though it may lose the thread more often. You can also try adding `--threads 4` if you have CPU capacity to spare. The default is two threads.

## 4. Watch an old session

Once you’ve run a live session long enough for a reply, you can revisit it.

```sh
./bin/neuralrot --list-sessions
./bin/neuralrot --replay latest --speed 3
./bin/neuralrot --resume latest
```

- **Replay** plays an existing recording. In the example, `--speed 3` plays it at three times the original pace. The speed range is `0.01` to `1000`.
- **Resume** starts generating new replies from where that recording left off.
- **`--speed` only changes replay.** Use the fast preset above for a live session.

Replace `latest` with an ID from `--list-sessions` to pick a specific recording. On Linux and WSL, recordings live in `~/.local/state/neuralrot/` by default. On Windows, they live in `%LOCALAPPDATA%\neuralrot\recordings`. Replay runs offline.

## How it works

A local Ollama process writes the text on your CPU. Many worlds run as a dialogue, and adventures also track rooms and inventory. Radio Novograd uses a program schedule and one announcer. The procedural worlds generate their own signals, formulas, or cat sounds. ROT can inject an event, change the transmission format, or reset part of a conversation when it stalls. [Radio Novograd station guide and sample broadcasts](docs/novograd/README.md)

PARANOIA.NET tracks escalating cases and renders its own warnings and evidence boards. [PARANOIA.NET field guide and captures](docs/paranoia/README.md)

## If something looks stuck

- **The theme name isn’t recognized.** Run `./bin/neuralrot --list-themes` and use the name from the left column.
- **The model is missing.** Run `./bin/neuralrot --pull`. If you picked another model, use the same `--model` value on the download and launch commands.
- **A second session won’t start.** Quit the live session in your other terminal or tmux pane. Only one live session can write to the default recording folder at a time.
- **The display keeps waiting for a carrier.** Add `--debug` to your launch command to reveal retry details. Add `--headless --turns 3` to try a short plain-text run.

## Optional setup

To use the shorter `neuralrot` command from any directory, run these lines once from inside the checkout. They assume `~/.local/bin` is on your PATH.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/bin/neuralrot" ~/.local/bin/neuralrot
```

Run `./bin/neuralrot --config` to find your config path. For a permanent fast setup, copy the three values from [config.fast.toml](config.fast.toml) into your user config. `--settings` selects a different config file for that launch. The [full example config](config.example.toml) lists the other options.

NEURALROT works in a normal tmux pane. The optional [tmux binding](contrib/neuralrot.tmux.conf) uses **Prefix, Shift-R** to open a full-size popup. It uses the shorter launcher command above.

## Tests and license

On Linux or WSL, run `/usr/bin/python3 -m unittest discover -s tests -v` from the checkout. For the native Windows tests, run `.\.venv-win\Scripts\python.exe -m unittest discover -s tests -p test_windows.py -v`.

Released under [CC0 1.0 Universal](LICENSE).
