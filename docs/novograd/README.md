# Radio Novograd
*The Voice of the Motherland*

The Domestic Service broadcasts from Novograd in 1992. An adjustable schedule covers news, transport, housing, industry, weather, science, and the occasional official correction. The station clock advances five fictional minutes per segment. The terminal plays a text broadcast with no audio stream.

```sh
neuralrot --theme radio-ministry
neuralrot --theme radio-ministry --observe
neuralrot --theme radio-ministry --headless --turns 12
```

The existing `radio-ministry` ID still opens the station. A local Ollama model reads each news dispatch. The program director writes the briefs, schedules recurring stories and cuts in with station identifications. **F** inserts a station break during a live run. **Q** exits.

![Radio Novograd's ceremonial emblem and opening slogan](station-opening.png)

The large emblem appears at sign-on. Smaller versions fit tighter panes. The station occasionally adds a local plate, such as a factory, signal meter, tram, or civil defense sign. [Compact ASCII screenshot](compact-ascii.png) · [Actual 36-segment sample broadcast](broadcast.txt)

## Edit the schedule and artwork

The [station file](../../themes/novograd/station.toml) holds weighted programs, dispatch templates, stories, and slogans. Each `[[programs]]` entry has a weight and a pool of briefs. Fields such as `{districts}` draw from the corresponding terminology lists. The director excludes the last three program categories from ordinary selection and gives rare programs a longer cooldown. Story fixtures keep chosen details across follow-ups.

`[canon]` lists names checked against the Novograd1992 Current Vision, Style Bible, City Map and Kombinat Director’s Handbook. `[radio_lore]` contains new locations and institutions for this station. The dispatch incidents and radio schedule are standalone additions.

You can override the schedule with `~/.config/neuralrot/novograd.toml` in WSL, or the `XDG_CONFIG_HOME` equivalent. The `[station]`, `[canon]`, and `[radio_lore]` tables merge by key. The program, story, and slogan lists can be replaced as complete lists. Here is a minimal override for a compact terminal:

```toml
[station]
ascii = true
```

The [art file](../../themes/novograd/art.toml) holds the three Novograd emblems, fallback glyphs, and themed plates. The VU meter, carrier trace, and interval bars animate in the terminal. Use `--no-art` for a text feed with station slogans and program titles.

## Replay and continuity

`--replay latest` replays recorded broadcasts without calling the model. `--resume latest` restores the schedule, active stories, and station identification cooldown. Older RADIO//MINISTRY tapes retain their original headings; continuing one starts the new programme schedule at its next file number. `--turns` counts station inserts and news segments. `--debug` shows inference details, while `--diagnostics latest` shows the retained retune and local wire-copy events.

When a reading loses its dispatch or repeats recent copy, the director tries a different program and supplies a new brief. The station can read the scheduled wire copy while its local voice is unavailable. Slogans and station breaks are procedural and sit outside the repetition detector.
