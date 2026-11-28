# NEURALROT.EXE

*An infinitely hallucinating terminal screensaver.*

Two entities keep a channel open inside a fictional machine. Watch them sift through a deserted BBS, measure an impossible corridor, or broadcast contradictory decrees from the Republic of Vesk. When they start going in circles, the ROT ENGINE changes the scene, corrupts a memory, or opens a new channel.

## Get started

You need Linux or WSL2, Python 3.11+ with curses at `/usr/bin/python3`, and [Ollama](https://ollama.com/) on your PATH.

```sh
git clone https://github.com/Piranov/NEURALROT.EXE.git
cd NEURALROT.EXE
./bin/neuralrot --pull
./bin/neuralrot
```

The first command inside the checkout downloads Qwen2.5 1.5B into `.runtime/models/`. Inference runs locally on the CPU with two threads by default. NEURALROT starts and stops its own Ollama process and can run offline after the download.

To run `neuralrot` from any directory, link the launcher into a directory on your PATH.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/bin/neuralrot" ~/.local/bin/neuralrot
```

## Tune in

```sh
neuralrot --theme dead-bbs
neuralrot --theme radio-ministry --observe
neuralrot --theme brainrot-maximum --screensaver
neuralrot --random-theme
```

- **Q**, **Esc**, or **Ctrl-C** exits the terminal view. Screensaver mode exits on any key.
- **F** fractures the current scene at the next transmission in Eternal or Observation mode.
- **`--observe`** gives you a quieter display. **`--no-art`** disables procedural plates and their sensory input. **`--debug`** reveals the model and ROT decisions.

| Theme ID | What’s on the wire |
| --- | --- |
| `phosphor` | A municipal fibre ring has an unexpected fifth station. |
| `dead-bbs` | An abandoned dial-up board has one unread message. |
| `kombinat` | A 1992 industrial mainframe accepts forms from a missing branch. |
| `siglost` | A fading radio repeater loses packets and gains stations. |
| `demo-rot` | A release note credits a process that is still running. |
| `brainrot-maximum` | Municipal JPEGs, broken memes, and unlicensed Thursdays. |
| `brahman-os` | An imagined dialogue between Shiva and Vishnu, inspired by Hindu philosophical traditions. |
| `vapor-199x` | An empty mall advertises products and memories over the PA. |
| `liminal` | Two field notebooks disagree about an indoor pool. |
| `radio-ministry` | A fictional state broadcaster issues quotas, weather reports, and corrections. |
| `paranoia-net` | Private-board users argue over entirely invented conspiracies. |

## Recordings

```sh
neuralrot --list-sessions
neuralrot --replay latest --speed 3
neuralrot --resume latest
neuralrot --diagnostics latest
```

Recordings are rotating JSONL files in `~/.local/state/neuralrot/` by default. Replay works offline and keeps the original transmission formats and procedural art. Use `--headless --turns 10` for a short run in plain text.

## Make it yours

Run `neuralrot --config` for the user config path. Copy [config.example.toml](config.example.toml) there to tune CPU use, pacing, sampling, ROT cooldowns, and storage. Copy a file from [themes/](themes/) into `~/.config/neuralrot/themes/` to edit its prompts, palette, events, and transmission format.

NEURALROT works in a regular tmux pane. The optional [tmux binding](contrib/neuralrot.tmux.conf) opens a full-size popup with **Prefix, Shift-R**. Review the file and source it from tmux to enable it.

## Tests and license

Run `/usr/bin/python3 -m unittest discover -s tests -v` from the checkout. The suite exercises dialogue recovery, replay, terminal restoration, and transcript rotation.

The project is released under [CC0 1.0 Universal](LICENSE).
