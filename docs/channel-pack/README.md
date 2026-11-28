# Terminal Captures and World Settings

*Zero productivity. Infinite uptime.*

The main README lists every theme ID and shows screenshots of all 21 worlds. The table below links the sessions with sample transcripts. [Full terminal gallery](../../README.md#terminal-gallery)

| World | Screenshot | Transcript |
| --- | --- | --- |
| CW//ETERNAL | [PNG](screenshots/cw-eternal.png) | [Text](transcripts/cw-eternal.txt) |
| DUNGEON//1983 | [PNG](screenshots/dungeon-1983.png) | [Text](transcripts/dungeon-1983.txt) |
| EQUATION//INFINITY | [PNG](screenshots/equation-infinity.png) | [Text](transcripts/equation-infinity.txt) |
| HOT//PLUG | [PNG](screenshots/hot-plug.png) | [Text](transcripts/hot-plug.txt) |
| IRC WARS | [PNG](screenshots/irc-wars.png) | [Text](transcripts/irc-wars.txt) |
| MEOW.EXE | [PNG](screenshots/meow.png) | [Text](transcripts/meow.txt) |
| MIDDLE MANAGEMENT FROM HELL | [PNG](screenshots/management-hell.png) | [Text](transcripts/management-hell.txt) |
| n00b h4ck3r | [PNG](screenshots/noob-hacker.png) | [Text](transcripts/noob-hacker.txt) |
| QUEST//UNHINGED | [PNG](screenshots/quest-unhinged.png) | [Text](transcripts/quest-unhinged.txt) |
| SPECTRUM//ETERNAL | [PNG](screenshots/spectrum-eternal.png) | [Text](transcripts/spectrum-eternal.txt) |

Screens are PNG exports of ANSI terminal cells captured in tmux. They show actual sessions replayed through the app. Tapes are short plain-text captures.

## Pick a pace

The model-driven channels use the local Ollama model. If you have yet to download it, run `./bin/neuralrot --pull`. To speed up live dialogue, add `--settings ./config.fast.toml` and, optionally, `--threads 4`. `--speed` changes replay only.

MEOW, CW, EQUATION, and SPECTRUM run without Ollama. Add `--model-assist` to MEOW or CW for occasional contributions from an installed model. If it is unavailable, the procedural generator keeps going.

## Configure a channel

Copy individual settings from [config.channel-pack.toml](../../config.channel-pack.toml) into your user config, or pass `--settings ./config.channel-pack.toml`.

- **MEOW** uses `cat_intensity` from 1 for sleepy sounds to 5 for dense gatherings.
- **CW** uses `morse_wpm` to vary its pace. Set `morse_timing = true` to reveal marks with the standard 1:3 mark lengths and 1:3:7 gaps. `--debug` reveals the source message. The default display contains only dots, dashes, and whitespace. [International Morse code, ITU-R M.1677](https://www.itu.int/rec/R-REC-M.1677/en)
- **EQUATION** supports `equation_mode = "coherent"`, `"surreal"`, or `"mixed"`. Set `equation_depth` and `equation_width` to change the generated expressions. Coherent mode uses symbolic identities. Long layout rows can be cropped in narrow panes.
- **SPECTRUM** exposes `spectrum_fps`, `spectrum_bandwidth` in kHz, `spectrum_density`, and `spectrum_noise`. The `spectrum_band` presets are `shortwave`, `amateur`, `deep-space`, `cold-war`, `extraterrestrial`, and `industrial`. All signals are simulated.

Theme TOML files can set `chrome` to `full`, `channel`, or `bare`. `performance` selects the performance engine and whether it needs a model. The adventure map and toy disk live in [worlds.py](../../neuralrot/worlds.py). The themes configure style, prompts, events and pacing.

## Automatic rotation

```sh
./bin/neuralrot --random-theme
./bin/neuralrot --theme spectrum-eternal --rotate 180
```

The first command picks one world for the whole session. The second starts with the waterfall and then changes worlds after the configured dwell time. The current generation or transmission can finish before the switch. Each world gets its own recording, and the private model runner closes before the next world starts.

Set `weight` in a theme TOML to change how often it is picked. A weight of zero takes a theme out of automatic selection. Set `dwell_seconds` in a theme to override the rotation interval for that world. Rotation is off by default.

## Record and replay

Use `--list-sessions` to find your tapes, `--replay latest` to play one, and `--resume latest` to continue it. Turn-based channels preserve their committed output. Adventures, office tickets, private memories, and the toy disk resume from their saved state. The adventures and office can insert one in-world recovery turn after repeated rejected model replies. The words generated around that state can still drift, especially with a small model.

The waterfall saves about one checkpoint per second while animating at full speed. Replay shows those checkpoints, and resume continues the saved signals and trace. `--headless --turns N` prints N captured frames for the waterfall or N transmissions for the turn-based channels. The app rotates all recordings according to its storage limits.
