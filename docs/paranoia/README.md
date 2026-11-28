# PARANOIA.NET

**Unauthorized broadcast // Mirror 07**

A pirate host spins sideways evidence into citywide schemes. The informant leaks documents, callers challenge the count, and a denial can become the final exhibit. Every case starts with new fictional ingredients. Surviving case files can return when the same number appears somewhere it shouldn't.

```sh
neuralrot --theme paranoia-net
neuralrot --theme paranoia-net --intensity total-meltdown
neuralrot --theme paranoia-net --observe
```

**Q** leaves the feed. **F** requests a fictional connection interruption. Use `--screensaver` to exit on a keystroke. **Observation mode** keeps the notices in the scrollback and steadies the interference plates. `--no-art` keeps the text feed and disables the plates and full-screen alarm.

![A case board and escalating pirate broadcast in PARANOIA.NET](../channel-pack/screenshots/paranoia-net.png)

[Full-screen warning capture](warning.png) · [Compact terminal capture](compact.png) · [Sample session transcript](broadcast.txt)

## Intensity

| Preset | What changes |
| --- | --- |
| `suspicious` | Quieter case pacing and longer gaps between inserts. |
| `paranoid` | Escalating accusations, source cut-ins, and intermittent warnings. This is the default. |
| `total-meltdown` | Shorter interruption cooldowns, more alarms, and a higher ceiling for long host readings. Your configured token limit still applies. |

To make a preset permanent, save the following in `~/.config/neuralrot/paranoia.toml` or its `XDG_CONFIG_HOME` equivalent.

```toml
[network]
intensity = "suspicious"
```

## Case files and artwork

The scheduler picks an object, a second object, a location, a strange phenomenon, two invented organizations, a document, a year, a recurring number, and an objective. Readings progress through eight levels from the initial observation to contradictory evidence. The model sees a short exhibit brief and a role for that reading. It can add texture or misread a detail. The numbered exhibits and diagrams use the scheduler's case data.

The [network configuration](../../themes/paranoia/network.toml) contains the editable ingredient pools, warning messages, and weighted banners. A user override merges individual keys under `[network]`, `[pools]`, and `[warnings]`. A `[[banners]]` override replaces the full banner list. The [art catalog](../../themes/paranoia/art.toml) holds the hand-set plates. Case boards, calculations, maps, timelines, interference, and machine readouts build their rows from fictional data at render time.

The theme uses the configured local Ollama model. When a reading drifts into troubleshooting, drops a key linkage, or repeats an accusation, the scheduler can change the exhibit and sometimes the source. It can air its own exhibit copy if neither reading fits. Banners and alerts come from the scheduler and stay out of the repetition check. Apparent observers, compromised links, and intercepted traffic are fictional display events.

## Tapes

`--replay SESSION` reads saved scenes and text without contacting the model. `--resume SESSION` restores the active case, the three most recent closed cases, and the interruption cooldown. Pass the same `--intensity` on resume to keep a one-off preset. Older PARANOIA.NET tapes still play in their original format. Resuming an old tape starts a fresh case at the next tape item. `--turns` counts both readings and procedural inserts. `--debug` reveals model details and `--diagnostics latest` lists recorded retunes.
