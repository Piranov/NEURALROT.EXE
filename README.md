# NEURALROT.EXE / REALITY DECAY

*An infinitely hallucinating terminal screensaver.*

One process has a keyboard. One is the machine on the other end. They share the same local model, keep separate memories, and take turns transmitting. The phone line occasionally delivers something neither remembers sending.

## Dial in

```sh
neuralrot
neuralrot --theme kombinat
neuralrot --theme brainrot-maximum --screensaver
neuralrot --theme brahman-os --observe
neuralrot --theme radio-ministry
neuralrot --random-theme --surrealism 0.8
neuralrot --theme siglost --observe
neuralrot --theme demo-rot --model qwen2.5:0.5b
neuralrot --list-themes
neuralrot --list-sessions
neuralrot --replay latest --speed 3
neuralrot --diagnostics latest
neuralrot --theme liminal --debug --no-art
neuralrot --resume latest
neuralrot --config
```

**Eternal** is the default. Press **Q**, **Esc**, or **Ctrl-C** to leave Eternal, Observation, or Replay. **Screensaver** returns to the previous screen on a keystroke. Resize or move the tmux pane at any time. Observation removes signal glitches and the large startup logo. Press **F** in Eternal or Observation to fracture the scene on the next transmission. The status rail carries the active world's frequencies, sectors, counters, and other fictional readouts. Use `--debug` for the model, token counts when reported, and ROT decisions. Replay uses the recorded palette, appearance, and gaps between turns. Replay needs only the transcript, so an unloaded or offline model is fine.

With redirected I/O or `--headless` the program prints complete transmissions as plain text. Use `--turns N` for a finite recording. Interrupting a run preserves completed turns.

## Environments

| ID | Connection |
| --- | --- |
| `phosphor` | Green monochrome access to a municipal fibre ring with an unexpected fifth station |
| `dead-bbs` | A deserted dial-up board with an unread private message and a long upload queue |
| `kombinat` | Amber console on an industrial mainframe with a branch missing from the 1992 registry |
| `siglost` | A cyan repeater exchanging packets with stations it can barely hear |
| `demo-rot` | A violet demoscene courier node where an NFO file credits a live process |
| `brainrot-maximum` | Broken memes, municipal JPEGs, malformed notices, and anonymous fragments |
| `brahman-os` | A slow, fictional literary dialogue between Shiva and Vishnu across a field of cosmic geometry |
| `vapor-199x` | An after-hours mall that announces lost memories and obsolete products over the PA |
| `liminal` | Two field notebooks that disagree about the dimensions of familiar empty rooms |
| `radio-ministry` | Vesk Domestic Service broadcasts its own corrections, quotas, and contradictory weather |
| `paranoia-net` | Private-board exhibits and competing theories about entirely fictional mysteries |

BRAHMAN.OS is an imagined dialogue inspired by Hindu philosophical traditions. RADIO//MINISTRY is satire set in the invented Republic of Vesk. PARANOIA.NET uses invented groups, people, and incidents.

Copy a scenario from [themes/](themes/) into `$XDG_CONFIG_HOME/neuralrot/themes/` (by default `~/.config/neuralrot/themes/`). The filename is the theme ID. Edit the opening transmission, role prompts and example exchanges, event pools, colors, and `status` rail. Valid rail fields are `$clock`, `$count`, `$hex`, `$node`, `$sector`, `$integrity`, and `$reality`.

The scenario's `presentation` sets its wire format. Choose `terminal`, `radio`, `bbs`, `dialogue`, `intercept`, `research`, `document`, `protocol`, `anonymous`, `announcement`, or `fragments`. Its `[rot].switch` pool can temporarily change both the presentation and the requested format of a transmission. The scenario's `[sampling]` values set its defaults. Explicit user TOML values and CLI options take precedence.

## The ROT ENGINE

ROT watches a short window across both speakers for repeated kinds of social talk, canned assistance, recurring sentence structures or names, and a topic that has stopped gaining details. New evidence and changes in wording or subject influence the detector. Four levels change the model's input.

1. **Disturbance** injects a scene-specific incident while the current exchange continues.
2. **Mutation** changes the next speaker's immediate assumptions, task, or register. It can change the wire format.
3. **Memory corruption** drops the newest exchange from each side's history and supplies a contradictory record or a recovered fragment.
4. **Reality fracture** resets both short histories and starts a fresh incident in the same world. Up to two saved details can reappear in both speakers' inputs.

`rot_window`, `rot_cooldown`, and `rot_sensitivity` tune detection and frequency. `rot_max_stage` caps automatic intensity, and `rot_enabled = false` disables staged automation. Manual **F** still produces a fracture. The per-world `[rot]` table sets pressure, extra cooldown, and the `mutate`, `corrupt`, and `fracture` pools. `mutation_every` still controls the ordinary channel incidents. `surrealism` or `--surrealism` adjusts sampling intensity independently.

`artifact_every` controls procedural plates. `artifact_senses` sets the chance a scheduled plate enters the model's input. Memory corruption and fractures can also feed a plate. Each recording keeps the generator and seed so replay can draw the same geometry, maps, waveforms, glyphs, creatures, hex, or other artifacts. Use `--no-art` or `procedural = false` to suppress plates and live sensory input.

Use `--diagnostics SESSION` to export retained decisions, retries, and available counts as JSONL. Diagnostics share the transcript's rotation limits. Old recordings still play and can be resumed.

## Local install

Requires Linux or WSL2, Python 3.11+ with curses, and an Ollama executable on `PATH`. This checkout needs no Python packages, service installation, or GPU. Run these commands from the checkout root.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/bin/neuralrot" ~/.local/bin/neuralrot
neuralrot --pull --model qwen2.5:1.5b
```

The launcher points to this checkout. The one-time model pull uses the Ollama registry. Live generation uses a private listener on a free loopback port and a separate cache at `.runtime/models/`. Ollama receives CPU-only options, with two inference threads by default, and the private server exits with the application. An existing Ollama service can be selected explicitly by setting a loopback `endpoint`; its process lifecycle stays under its existing manager.

## Settings and recordings

Copy [config.example.toml](config.example.toml) to the path reported by `neuralrot --config`, or pass `--settings PATH`. The bundled file is also the source of defaults.

- Set `threads`, `context`, `tokens`, and `explorer_tokens` to budget inference. Set `pause` and `duty_cycle` to budget active time. At a duty cycle of 0.4, a four-second response is followed by at least six seconds outside inference, including the time spent finishing the on-screen typing.
- Adjust sampling with `temperature`, `top_p`, `top_k`, and `repeat_penalty`. The default uses the model's native chat template. Set `format = "completion"` to have it continue a raw I/O log. This setting selects the inference template independently of the scenario's wire format.
- `history_pairs` and `history_chars` bound each side's context. Empty and looping responses retune the channel, and repeated failures can clear one side's memory. When the inference backend drops, the same turn is retried with a delay. The other entity's last accepted response remains the next input.
- `typing_ms`, `glitch_chance`, and `mutation_every` control how the terminal and world change. All commands are fictional text. The model receives dialogue only, and the renderer strips control sequences before displaying or recording it.
- Recordings are JSONL under `$XDG_STATE_HOME/neuralrot/`, normally `~/.local/state/neuralrot/`. Older segments rotate out according to `segment_kib`, `storage_mib`, and `max_segments`. Each retained segment carries the original labels and palette. Resumption rebuilds both memories from the retained tail. Leave `auto_resume` off for a new session on each launch.
- One live writer uses a state directory at a time. Set a different `--state-dir` for independent experiments. A replay can run while a live session records.

## tmux

The proposed binding assigns **Prefix, Shift-r** to a full-size popup that dismisses on a key. Review [contrib/neuralrot.tmux.conf](contrib/neuralrot.tmux.conf) and load it with `tmux source-file PATH/TO/contrib/neuralrot.tmux.conf` if desired. Manual activation works in an ordinary pane too. Idle activation is left to the host setup because tmux inactivity and lock settings can affect unrelated attached clients.

## Tests

```sh
/usr/bin/python3 -m unittest discover -s tests -v
neuralrot --headless --theme kombinat --turns 8
```

The automated suite exercises streamed failures, sanitization, terminal resize and restoration, old and new replay data, resumption, and rotation. ROT regression tests cover paraphrased politeness, agreement, recurring names, intentional repetition, cooldowns, and the input actually sent after an intervention. Live inference uses the private Ollama cache.
