# NEURALROT.EXE

*An infinitely hallucinating terminal screensaver.*

One process has a keyboard. One is the machine on the other end. They share the same local model, keep separate memories, and take turns transmitting. The phone line occasionally delivers something neither remembers sending.

## Dial in

```sh
neuralrot
neuralrot --theme kombinat
neuralrot --theme dead-bbs --screensaver
neuralrot --theme siglost --observe
neuralrot --theme demo-rot --model qwen2.5:0.5b
neuralrot --list-themes
neuralrot --list-sessions
neuralrot --replay latest --speed 3
neuralrot --resume latest
neuralrot --config
```

**Eternal** is the default. Press **Q**, **Esc**, or **Ctrl-C** to leave Eternal, Observation, or Replay. **Screensaver** returns to the previous screen on a keystroke. Resize or move the tmux pane at any time. Observation removes signal glitches and the large startup logo. Replay uses the recorded palette, appearance, and gaps between turns. Replay needs only the transcript, so an unloaded or offline model is fine.

With redirected I/O or `--headless` the program prints complete transmissions as plain text. Use `--turns N` for a finite recording. Interrupting a run preserves completed turns.

## Environments

| ID | Connection |
| --- | --- |
| `phosphor` | Green monochrome access to a municipal fibre ring with an unexpected fifth station |
| `dead-bbs` | A deserted dial-up board with an unread private message and a long upload queue |
| `kombinat` | Amber console on an industrial mainframe with a branch missing from the 1992 registry |
| `siglost` | A cyan repeater exchanging packets with stations it can barely hear |
| `demo-rot` | A violet demoscene courier node where an NFO file credits a live process |

Copy a scenario from [themes/](themes/) into `$XDG_CONFIG_HOME/neuralrot/themes/` (by default `~/.config/neuralrot/themes/`). The filename is the theme ID. Edit the opening transmission, role names and prompts, occasional channel events, and three ANSI color indices. Each role can have a short example exchange to establish its format. The renderer carries the colors and labels into the recording.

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
- Adjust sampling with `temperature`, `top_p`, `top_k`, and `repeat_penalty`. The default uses the model's native chat template. Set `format = "completion"` to have it continue a raw I/O log.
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

The automated suite uses a local HTTP fixture to exercise streamed failures, sanitized output, terminal resize and restoration, replay, and resumption. It also tests bounded history, repetition detection, and transcript rotation. Live inference smoke tests use the private Ollama cache.
