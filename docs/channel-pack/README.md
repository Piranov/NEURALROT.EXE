# The Psychotic Channel Pack

*Zero productivity. Infinite uptime.*

Run these commands from the checkout. The `neuralrot` launcher works too if you installed it on your PATH. Press **Q** to quit, or add `--screensaver` to leave on any key.

| Channel | Launch command | What happens | Captures |
| --- | --- | --- | --- |
| DUNGEON//1983 | `./bin/neuralrot --theme dungeon-1983` | An autonomous player explores the Sunken Keep. Rooms, clues, items, and the vault latch carry across turns. | [Screen](screenshots/dungeon-1983.png) · [Tape](transcripts/dungeon-1983.txt) |
| QUEST//UNHINGED | `./bin/neuralrot --theme quest-unhinged` | An underwater tax office takes edible doorbells and structural divorces seriously. Floors occasionally receive new assignments. | [Screen](screenshots/quest-unhinged.png) · [Tape](transcripts/quest-unhinged.txt) |
| MIDDLE MANAGEMENT FROM HELL | `./bin/neuralrot --theme management-hell` | A manager adds tickets with conflicting deadlines while an employee attempts to account for them. | [Screen](screenshots/management-hell.png) · [Tape](transcripts/management-hell.txt) |
| HOT//PLUG | `./bin/neuralrot --theme hot-plug` | A nervous 486 and an affectionate optical rack exchange private packets and keep a few memories. | [Screen](screenshots/hot-plug.png) · [Tape](transcripts/hot-plug.txt) |
| MEOW.EXE | `./bin/neuralrot --theme meow` | Multilingual meows, expressive purrs, and blinking ASCII cats. | [Screen](screenshots/meow.png) · [Tape](transcripts/meow.txt) |
| CW//ETERNAL | `./bin/neuralrot --theme cw-eternal` | A bare Morse display with fictional call signs, repeated beacons, number groups, and silences. | [Screen](screenshots/cw-eternal.png) · [Tape](transcripts/cw-eternal.txt) |
| IRC WARS | `./bin/neuralrot --theme irc-wars` | Two rivals boast about imaginary software while ChanServ changes modes, kicks nicks, and watches the modem lights. | [Screen](screenshots/irc-wars.png) · [Tape](transcripts/irc-wars.txt) |
| EQUATION//INFINITY | `./bin/neuralrot --theme equation-infinity` | A bare blackboard alternates between symbolic derivations and speculative expressions. | [Screen](screenshots/equation-infinity.png) · [Tape](transcripts/equation-infinity.txt) |
| n00b h4ck3r | `./bin/neuralrot --theme noob-hacker` | A brash operator mistypes commands against a toy disk with a tiny fictional filesystem. | [Screen](screenshots/noob-hacker.png) · [Tape](transcripts/noob-hacker.txt) |
| SPECTRUM//ETERNAL | `./bin/neuralrot --theme spectrum-eternal` | A simulated receiver draws a live spectrum trace and a scrolling, colored waterfall. | [Screen](screenshots/spectrum-eternal.png) · [Tape](transcripts/spectrum-eternal.txt) |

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
