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

Theme TOML files can set `chrome` to `full`, `channel`, or `bare`. `performance` selects the performance engine and whether it needs a model. The themes configure style, prompts, events and pacing. [DUNGEON//1983 rooms and puzzles](../../neuralrot/dungeon_content.py) · [Simulated Bash commands](../../neuralrot/shell_session.py)

## DUNGEON//1983

Run `./bin/neuralrot --theme dungeon-1983` after installing Ollama and downloading the model. Watch the player explore, talk, trade and try its inventory while the status line tracks location, score and moves. One tape begins at the tide line below Blackwater Keep. The other begins at a snowbound observatory. The session seed selects the first tape and varies the route and pauses. Each new tape starts a fresh character.

The game resolves every command before writing its response. The model sees the player's discoveries and can choose an atmospheric line already written for the room. Press **F** in a live run to have the player reconsider its surroundings. The game can do this on its own when the player starts repeating actions. [Live transcript excerpt](transcripts/dungeon-1983.txt)

## HOT//PLUG

Run `./bin/neuralrot --theme hot-plug` after installing Ollama and downloading the model. Each new session selects two fictional computers from the cast. Their hardware, voices, and private nicknames persist while they trade letters, leave messages during outages, and work through misunderstandings. Timestamps and line notices belong to the fiction. Press **F** to steer the next exchange toward fresh material. `--no-art` hides the plates, and `--observe` holds their animation still.

| `--romance-intensity` | Tone |
| --- | --- |
| `soft-connection` | Shy admissions, nostalgia and small favors. |
| `hot-plug` | Playful, intimate and suggestive. This is the default. |
| `thermal-runaway` | Bigger declarations, sharper jealousy and hotter conversations. |

The cast, vocabulary, episode weights and line notices live in one TOML file. Copy the entire file to `~/.config/neuralrot/hot-plug.toml` on Linux or WSL to edit your own lineup. `neuralrot --config` shows where to find your config directory. [Editable HOT//PLUG catalog](../../themes/hot-plug/line.toml) · [Live transcript excerpt](transcripts/hot-plug.txt)

## IRC WARS

Run `./bin/neuralrot --theme irc-wars` after installing Ollama and downloading the model. The fictional #elite channel starts with five of its eight regulars. They drift between arguments, post fake evidence, and lose their privileges. A kicked nick stays out until it rejoins. Press **F** to change the argument. A wide terminal shows the nicklist, and `--no-art` hides the handmade pastes. Server names, lag and DCC offers are simulated locally.

The catalog contains the fictional participants, typing styles, 22 arguments and a vocabulary pool. To edit your own channel, copy the entire file to `~/.config/neuralrot/irc-wars.toml` on Linux or WSL. `neuralrot --config` shows where to find your config directory. [Editable channel catalog](../../themes/irc-wars/channel.toml) · [Live channel excerpts](transcripts/irc-wars.txt)

## Automatic rotation

```sh
./bin/neuralrot --random-theme
./bin/neuralrot --theme spectrum-eternal --rotate 180
```

The first command picks one world for the whole session. The second starts with the waterfall and then changes worlds after the configured dwell time. The current generation or transmission can finish before the switch. Each world gets its own recording, and the private model runner closes before the next world starts.

Set `weight` in a theme TOML to change how often it is picked. A weight of zero takes a theme out of automatic selection. Set `dwell_seconds` in a theme to override the rotation interval for that world. Rotation is off by default.

## Record and replay

Use `--list-sessions` to find your tapes, `--replay latest` to play one, and `--resume latest` to continue it. Turn-based channels preserve their committed output. DUNGEON//1983 stores each command and response together with a game checkpoint. Its earlier Sun Keeper recordings still replay in their original format. Resuming a Sun Keeper recording starts a separate new tape. QUEST//UNHINGED also resumes from saved state.

HOT//PLUG retains the pairing, the chosen preset and its shared memories when you resume. Older NODE_01/NODE_02 tapes still replay in their original format. Resuming one starts a separate private line with a new pairing.

IRC WARS resumes the current argument, membership, nicknames, mode and pending returns. Older IRC WARS recordings replay in their original format. Resuming one opens a separate channel session.

n00b h4ck3r resumes its working directory, files, permissions, and current obsession. Its commands and output come from an in-memory simulation. Older Toy OS recordings replay in their original format. Resuming one opens a separate Bash session.

MIDDLE MANAGEMENT FROM HELL gives the local model a short character brief and recent messages from the private chat. Tickets, deadlines, and workplace notices come from the ledger. The two characters decide where the conversation goes. Press **F** in a live terminal to introduce a fresh workplace notice. **`--debug --headless`** shows model drafts, accepted text, and retry reasons on stderr. The tape retains a bounded sample of drafts from debug runs for `--diagnostics SESSION`. An inference failure pauses the thread until the model can generate a reply.

Resuming keeps the recent chat, active ticket and deadline, open and overdue counts, and recent notifications. The ledger retains eight recent ticket entries. Older ledger tapes still resume. Pre-ledger tapes replay in their original format and open a fresh thread on resume.

The waterfall saves about one checkpoint per second while animating at full speed. Replay shows those checkpoints, and resume continues the saved signals and trace. `--headless --turns N` prints N captured frames for the waterfall or N transmissions for the turn-based channels. The app rotates all recordings according to its storage limits.
