# CableBox 42 — guide for Claude Code sessions

CableBox 42 (`script.cablebox42`) is a Kodi 21 (Omega) program add-on that turns the
user's own Kodi library into live retro cable TV: real-clock channels, commercial
breaks, bumps, station IDs, a guide channel, a weather channel, a weekly planner,
CRT effects and turn-on/turn-off effects. Everything plays through Kodi's own player.
Inspired by FieldStation42, but a separate Kodi-native implementation.
License MPL-2.0. Maintainer: Seadog McGrog (GitHub `SeadogMcGrog`).

The maintainer's main test box is **CoreELEC 21.3 on an ODROID N2** (HDMI, 7.1 PCM
output `surround71`, passthrough off since about 21 Dec 2026 by choice (don't change it), refresh rate
"On start/stop"). Always think about CoreELEC and other low-power boxes.

## Where things are

The repository root **is** the add-on folder.

| Path | What |
|---|---|
| `default.py` → `resources/lib/main.py` | Script entry (main menu, `RunScript(script.cablebox42,watch,7)` etc.) |
| `service.py` → `resources/lib/service_main.py` | Background service |
| `resources/lib/tv.py` | The TV window: playback, channel changes, banner, static, turn-on/off, `GuiSounds` |
| `resources/lib/scheduler.py` | Real-time rolling schedules, slot filling, breaks, pinned shows |
| `resources/lib/manager.py` | Channel manager, lineup wizard, menus, Help text, channel editor (`_editor_rows` / `_edit_group`: Identity, Programming, Breaks & clips, Schedule), folder tools |
| `resources/lib/channels.py` | Channel model and `channels.json` persistence, automatic lineup |
| `resources/lib/assign.py` | Home-channel assignment and scoring (`compute(..., explain=True)` for the Finder) |
| `resources/lib/finder.py` | "Shows without a good channel" |
| `resources/lib/stations.py` | Built-in stations, branding by time of day, station folders |
| `resources/lib/captions.py` | Closed captions |
| `resources/lib/library.py` | Kodi library queries (JSON-RPC); music videos for Boombox (library + folder files, background measuring into `musicvideos.json`) |
| `resources/lib/musicvideos.py` | Boombox, no Kodi imports: "Artist - Title (Year)" names, caption lines (library > file tags > name), frame-rate groups, rotation |
| `resources/lib/music.py` | Music channels (type `music`, DMX-style, opt-in from *Add a channel* only): sources `mgenre` / `mdecade` / `martist` / `malbum` / `mplaylist` / `mfolder` -> compact song items (`songs_for`, 30-min cache; folder files not in the library: `Files.GetFileDetails`, cached by date+size in `musicfiles.json`), tag cleanup with "Artist - Title" file-name fallback, info-panel pages (tags first, then artist/album facts trimmed to one sentence), `RATE_GROUPS` (sample-rate groups, off) |
| `resources/lib/musictv.py` | Music channel in the TV window: `MusicScreen` keeps the planned songs `AHEAD` in Kodi's music playlist (windowed; Kodi moves on gaplessly), tune-in at the clock's point (`StartOffset`, seek fallback), restarts only when Kodi stopped or is more than a song off the plan; screen props `mu_*` for skin group 170 (fades, panel every 20 s, burn-in drift every 180 s). Scheduler: `_music_block` (songs back to back past the next full hour, Boombox rotation via `musicvideos.next_video`, entries `k: song`) and `_music_hour` (one guide block per clock hour, its artists) |
| `.claude/make-promo-art.py` | Rebuilds the 90s promo art (`media/promo90s/`: Bebas Neue letter pictures, bands, shapes). Not shipped |
| `resources/lib/ads.py` | Retro ads in house breaks: data (`resources/ads/ads.json`), picking (time of day, season, Ad flavour, 2-hour no-repeat), card layout lettered with DejaVu letter pictures (`media/retroads`) into skin slots 3000-3399 / 3400-3539 (countdown 3600-3615); placed by `scheduler._retro_block`, shown by `tv.start_retro`; `RunScript(script.cablebox42,preview_ad,P01)` shows one. Jingles: mono 22.05 kHz WAV (`tools/retro-ads/to_wav.py`), never cut short: a card lasts its jingle + 0.45 s, late tune-in = silent card. Video-themed ads (`video` cards, ads with `"theme": "video"`): one a break, not in two breaks in a row (`scheduler._prev_break_video`; a back-to-back run is one break), at most 1 in 6 of a General channel's retro ads in 6 h (1 in 3 Movies, 1 in 4 others; `ads.video_ok`). Two retro ads a house break (4 Movies; `ads.per_break`), 3 in a back-to-back run (4 Movies; `ads.per_run`). A local spot's phone number is left off on kids' channels (`ads.card(e, kids=True)`; `check_ads.py`: no other number on a K ad). A programme-end gap over `GAP_SPLIT` (240 s) is a series of ~150 s breaks (`_house_fill`), each ending on a station ID card with `"sep": 1`; the walk-backs (`_retro_block`, `_prev_break_video`) stop there, and each such break gets up to `ads.per_gap_break` (10) in all, at most `GAP_PROMOS` (3) promos, each system ad once in the gap (`_run_so_far`). Gap variety when promos are named (`_resolve_promos` → `_gap_avoid`; on air `tv.promo_subject` → `gap_avoid`): the same target (show title, own or other channel) once in `GAP_PROMO_SPACING` (600 s) and at most `GAP_PROMO_MAX` (3) times a gap; nothing fresh → `_gap_filler`: a retro ad (`_gap_retro`: long gap, `per_gap_break`, 2-hour rule also for the ads it moves; the house break's ID card takes up the length difference) → a system ad the gap hasn't run → station ID (`pt` 0). Before off-air the next show after it (`_signon`) at most `OFFAIR_PROMOS` (2): the first slot that names it and the gap's last promo slot (`_signon_slot`). Every layout fills breaks through `_breaks(ads)` (house breaks where the channel runs them). Blocks carry `"cf"` (`planning_code()`): a refresh keeps the on-air block as an earlier build planned it. Schedule state `retro_stats` counts the planner's retro turns (placed / none / long / repeat) for retro_check. `ads.station_card` is the station ID card (`tv.station_id`, mode `station`, layers in `media/station`; `preview_ad,station:N`). `ads.signoff_card` is its sign-off variant ("This concludes our broadcast day", "We return at ..."): a 25 s `signoff` entry (`r` = window end) that `scheduler._offair` puts at the real start of off-air hours (`channels.signoff_mode`: card default / none / folder; a folder clip wins, an empty folder falls back to the card), shown by `tv.signoff` in mode `station`; `preview_ad,signoff:N`. Off-air `bars_tone`: `tv.tone_start` plays `media/offair_tone.wav` on the music playlist with `PlayerControl(RepeatOne)`; `tone_off` (RepeatOff) runs before anything else plays, `tone_tick` asks again if Kodi dropped the request. `ads.upnext_card` is the end-of-show Up next card (`tv.up_next`, mode `upnext`, layers in `media/upnext`, countdown relettered each second by `tv.upnext_tick`; `preview_ad,upnext:N[:K]`). Chapter breaks: `probe.chapters` (MKV Chapters, MP4 Nero chpl) read by `library.ChapterReader` in the service's own thread (pace from measured read times: ~1/s to start, up to 5/s idle, backs off at once on a slow read, pauses on /proc/loadavg over 0.9 per CPU; TV on: planned episodes airing in the next 6 h first, at most 1/s, never within 4 s of the TV opening a file (home property `cablebox42.play_at`), the rest never from the playing share; paused while anything else plays or a tool runs; one summary log line a minute; Settings `chapters_status` shows X of Y; Check chapters' *Read now* = `chapters_read_all`; `Chapters.save` merges with the file; the main loop re-plans (`refresh_now`) when planned episodes got chapters, at most every 10 min) into `chapters.json`; `chapters.py` (no Kodi imports) gives act / dense / auto / none and the credits start; `scheduler._chapter_points` uses cached chapters only, `_credits_at` puts `"cr"` (file time) on an episode's last part. `chapter_shows.json`: per-show Always/Never (Check chapters). Squeezed credits: `tv.squeeze_tick` sets the window property `squeeze` when the playing file reaches the last part's `"cr"` (mode stays `video`); the skin draws `media/squeeze/sq_base.jpg` *behind* the video window (id 10), zooms the video window (Conditional zoom 58.33 % about 168,360 → 70,150 1120×630) and slides in the panel (`ads.squeeze_card`, letter slots, countdown in the clock slots); `tv.unsqueeze` on every new item and channel change; captions' full-screen player is left while squeezed (`fs_wanted`). No chapters (or not read yet): `_credits_at` squeezes the final 30 s of a TV episode of 15 min or more that plays to its natural end; `tv.squeeze_tick` never squeezes before an off-air block. `scheduler._skip_short` drops TV episodes under *Skip episodes shorter than* from automatic pools (not short-form series, unknown lengths, singles or pinned slots); skipped files go to `skipped.json` (*Tools → Check skipped episodes*) |
| `tools/retro-ads/` | Scripts that make the retro-ad backgrounds, jingles, letter pictures, station ID, Up next and squeeze layers (`make_station_layers.py`, `make_upnext_layers.py`, `make_squeeze_layers.py`) and skin slots; `check_ads.py` checks the ad data. Not shipped (build_zip/release zip exclude `tools/`) |
| `resources/lib/promos.py` | Schedule promos: artwork/plot/theme/Extras lookup (read-only); slots are placed in `scheduler._fill`, shown by `tv.start_promo` |
| `resources/lib/specials.py` | Holidays and specials (`calendar.json` in the profile), no Kodi imports: date rules worked out per year (a date, n-th / last weekday of a month, Easter ± days, a shift), block hours, `at()` / `next_change()` / `next_date()`. Never name a module `calendar.py`: it hides Python's own for scripts with `resources/lib` on their path. `scheduler._block` asks `_special_at` first (over pins, off-air, seasons, reruns, automatic); a special's start and end are programme boundaries (`_special_edge`), during one pins are not. `_pick_special`: orders `continue` / `first` / `random`, bookmark `event:<id>|tv:<title>` in the channel's own state (never shared, like `rule:`); a programme only starts if it ends by the special's end, a leftover of a slot or less is a Station Break, more goes to automatic programming. Source `{"type": "holiday", "season": ...}` = the channel's own holiday episodes (`_holiday_pool`, `seasons.items()`); none: normal programming. A holiday-episodes block airs none twice in one special day (state `hd:<id>` = `{"s0": start, "p": [paths]}`, with undo; shorts packed into the slot count): when all have aired, `_sp_spent` makes `_special_block` return `(None, False)` = the channel's normal programming (pins, off-air) for the rest of the hours. Movies in a special (`_special_movies`): features (over `short_limit()`, 12 min) take the main picks; shorts only when nothing else fits the time left, unless picked by name (`movie` source) or the special has no feature at all. `_busy` keeps a special's shows off other channels. Blocks carry `"sp"` (the special's name: guide cell detail). The channel hash includes its specials (`_specials_hash`), so a changed `calendar.json` cuts after what's on air. Hidden test setting `specials_today` (YYYY-MM-DD): today counts as that date for specials. Editor: `specials_editor.py` (main menu *Holidays & events*, tool `specials` for old shortcuts; no Settings row since ~all10; the channel editor's Schedule row opens the same list for that channel): the list is a menu, adding is step-by-step ending on Cancel / Add special; `checks()` asks before a block is saved (no holiday episodes: info; holiday episodes shorter than the hours: Cancel / OK with how much they cover, `length_text`; overlap on the channel: Cancel / Replace; same show on another channel's special: Cancel / Keep both; shows pinned elsewhere: one question per save listing every clash, Cancel / Keep all, `pinned_elsewhere` collects, `ask_pinned` asks, `checks_all` for several blocks). Order: a This year only special has no *continue* (`ask_order(once=)`); a single movie (`single_movie`) asks no order and shows none. `save()` writes calendar.json and returns at once: it leaves `specials_replan.json` (channels + special ids) and the service (`service_main.specials_pending`, every second, also during its start-up pause; not while another tool's TOOL_BUSY is set) runs `run_pending`: the special's channels and the channels that had its shows planned in its hours (`kept_off`, `replan`: cut after what's on air, all first, then plan); the tool is in `NO_REFRESH` and calendar.json is not in `schedule_inputs`. Deleting a channel by hand takes its blocks (`drop_channel`); a block whose channel is gone any other way (Build my lineup > Replace: new ids) is never dropped: it airs nowhere, reads 'channel removed', and selecting it offers Choose a channel / Remove (`lost`, `lost_special`, `lost_block`). Start over removes calendar.json. Weekly planner (`planner.load_marks`): this week's specials on the channel (week of `specials_today`) show as `planner_special.png` blocks over the grid, a star and the name in the day's header (skin properties `S0`-`S6`, `N0`-`N6`); OK on one: Edit this special / Cancel; pins and the planner's overlap check are untouched. The planner steps through weeks (`week`, `step_week`, `show_week`: Right past Sunday / Left past Monday, title 'This week' / 'Week of 23 Nov', always opens on this week, a past week is view only via `past()`); pins draw the same in every week, only `load_marks` runs on a step. **Priority on a channel, highest first:** special → pinned show → off-air hours → holiday seasons / summer reruns → automatic; a show *pinned* on another channel still airs there during a special with the same show. **Promos for specials** (`scheduler._special_promo`, called from `_resolve_promos`): a share of the promo slots (`SPECIAL_PROMO_RATES`: on the day, the day before, earlier) on the special's channel, and of cross-channel promos for it (house breaks' `xc` slots; and, so it never depends on House breaks, a plain promo slot on a channel with no special coming names another channel's at `SPECIAL_CROSS_SHARE` of the rate, setting `xc` and `xs`: `cut()` drops an `xs` slot's `xc` again), name a special that starts within `SPECIAL_PROMO_DAYS` (6); the entry gets `sp` (id), `pe` (end), `t` (its name), `sub` (what it airs), `pp` (a programme of it, for the picture); never the 'Up next' break, the sign-off slot, a name in the gap's `avoid`, or a special with nothing to air; `cut()` clears them like any promo's target. On air `tv.special_still_on` checks the calendar (else a station ID), `promos.card(..., special=)` puts the name as the title (never a show's logo) and `promos.special_phrase` says 'Thursday, all day' / 'Tonight at 6:00 PM'. No calendar.json: `_special_promo` returns at once and plans are as before. **Month calendar** (`specials_editor.Calendar`, skin `script-cablebox42-calendar.xml` written by `.claude/tools/gen_calendar_xml.py`: 42 cells, properties `B<i>` / `N<i>` / `L<i>`, `cur`, `today`): `open_specials` opens the calendar or the list, whichever was used last (`specials_view` in state.json; Menu > Show as a list, the list's Month calendar row); the cursor is a date, a month's specials are worked out once (`on_days`: each special on its own date); keys never queue: `onAction` only moves the target (`want`) and a drawing thread draws the latest one (`settle`; OK settles first), so a held CH+ stops where it's let go; OK on a day: its specials and Add a special on this day (`ask_day_rule` / `rules_for`: n-th weekday, last weekday, Easter rules that fit, the date, this year only; `add_special(picked=)` skips When? and How often?); past days view only. the scheduler is unchanged by the pinned-show question |
| `resources/lib/seasons.py` | Holiday seasons (the automatic kind): each season's window from rules (`from` = first big day as a specials rule, `days` 1-14, `run_up` None / `{"type": "before", "days": N}` / a rule; `RULES` reproduce the old hard-coded dates). `seasons.json` in the profile (`{"builtin": {name: overrides}, "custom": [seasons in list order]}`, `clean`, `apply_file` from `kodiutil.seasons_cfg`): no file = the config exactly as before (no extra keys, no needless refresh). `phase`: a big day of any season first (list order), then the run-up whose big days come first (Festivus inside Christmas's), then list order. Holds: `held()` (built-ins: Settings' hold or their own override; yours: off unless set), `holiday_of(item, cfg, names)`. Hidden test setting `seasons_today` (YYYY-MM-DD) moves the seasons' clock (`shift`). The 15 per-holiday Settings rows are hidden storage; `seasons_editor.py` (main menu *Holidays & events → Holiday seasons*, tool `seasons` for old shortcuts, `refresh_if_changed` after; no Settings row since ~all10) edits them and the file. The `years` rule (`specials.py`, dates typed per year) is shared with specials. Specials and seasons share one holiday list (`specials_editor.holidays`, *When? → A holiday from my list*, holiday episodes for any season via `_holiday_pool(sid)`); the calendar shades seasons through `B<i>` (`calendar_season_big/run.png`). Checks: `seasons_check.py` (every day 2020-2035 against a git ref's seasons.py, plus the new cases), `seasons_ab.sh` (no seasons.json plans like the reference, on pretend dates), `seasons_cases.sh ZIP stage1|stage2` with `seasons_rig.py` cases (genre Western = holiday material in the rig) |
| `resources/lib/waiting.py` | Wait for me: the mode and list (`wait_for_me.json`), which bookmark keys wait, `Airings` (seconds on screen per airing, read off the player's position). Planning: `scheduler._wait_last` / `follow_waiting`; measuring: `tv.wait_tick`; list: `manager.wait_list` |
| Others | `planner.py`, `weather.py`, `progress.py`, `presets.py`, `probe.py`, `logos.py`, `widget.py`, `kodiutil.py` |
| `resources/language/resource.language.en_gb/strings.po` | All UI strings |
| `resources/settings.xml` | Add-on settings |
| `README.md` (reference), `HOWTO.md` (step-by-step guide), `changelog.txt` | User docs |
| `.github/` | Discussions/issue forms. Not shipped. |
| `.claude/` | This guide and the test-rig script. Not shipped. |

The maintainer keeps private notes and task briefs **outside the repo** in
`G:\CableBox42\briefs\` (next to this repo at `G:\CableBox42\script.cablebox42\`).
A task often starts as "implement `briefs\<name>.md`".

## House rules

- Kodi 21 / Python 3 only; `xbmc`, `xbmcgui`, `xbmcaddon`, `xbmcvfs`, JSON-RPC.
- Remote-friendly: Kodi dialogs (`select` with `useDetails`, `yesno`, `textviewer`),
  arrows/OK/Back. No mouse-only UI.
- Keep the live-TV feel: real clock, leftover time becomes breaks, series advance in
  order, no show on two channels at once by default.
- Small, focused changes; keep the existing structure; no new top-level files unless needed.
- Manual assignments and exclusions always win over automatic ones. Never break
  existing `channels.json` or schedules.
- Every user-visible string goes through `_("...")` **and** must exist in `strings.po`
  (exact text). New ids continue after the highest id in the file (ids above 32999
  are fine). Remove entries nothing uses any more.
- No login, API key or IPTV path in the log or on the screen: a path that is shown goes through `K.no_login(path)` (the
  whole path) or `K.shown_name(path)` (its last part, never `os.path.basename`), and only the shown text changes.
  `K.log` masks every line, but a web address hides the rest of its line: mask the path first when text follows it.
- Never delete or overwrite the user's own files (station folders, clips, logos).
  Folder renames refuse when the target exists.
- Every screen is one of five kinds, and each kind always works the same way
  (helpers in `manager.py`: `done_select`, `ask`, `confirm`, `confirm_remove`):
  - **Menu** (you come back to it after each change): changes save as you go;
    bottom row **Done** (= Back).
  - **Step-by-step** (several screens that create one thing: Build my lineup,
    Add a channel, Pin a show, Add a time block, Add off-air hours): Back on any
    step cancels the whole thing, nothing saved. Ends with an OK / Cancel screen
    when it replaces something or has more than ~4 steps; otherwise a short
    notification says what was added.
  - **Question**: buttons say what they do ("Rename folder" / "Leave it"), never
    plain Yes/No. Back = Cancel, never an answer that does something; three-way
    questions use `yesnocustom` (Back returns -1) via `ask(..., cancel=...)`.
  - **Remove / replace**: always asks first, buttons *Cancel* / *Remove* (or
    Delete, Replace, Clear) via `confirm_remove`. Lists of choices get a Cancel row.
  - **Info** (textviewer): never a dead end in the middle of a flow; if something
    can be done next, offer it after the viewer closes it.
- Docs: user-facing wording is plain and short; `README.md` = reference,
  `HOWTO.md` = task walkthroughs. Update both when menus or behaviour change.

## Hard-won lessons (do not regress)

- **Never change an audio setting during playback.** In Kodi 21 changing
  `audiooutput.guisoundmode` (and the other settings in `ActiveAESettings.cpp`)
  rebuilds the whole audio output. Toggling it on every channel change made sound
  sputter and wedged CoreELEC HDMI audio ("CAESinkALSA::Initialize - Unable to open
  the requested channel layout", every 0.5 s until Kodi restarts).
- **Never change a Kodi setting, not even for a moment or to put it back** (Kodi repository
  review of 1.2.0, 29 Nov). No `Settings.SetSettingValue` anywhere in `resources/lib`; reading
  (`GetSettingValue`) is fine. 1.1.1-1.2.0 set *Play GUI sounds* to Always while the TV was on and
  switched off *Pause when searching for subtitles* during a search. Since 1.2.1 `GuiSounds` only
  reads *Play GUI sounds* once at TV start: `tv.static_how` = quick (Always) / clip / silent (clip
  would blank: refresh switching), `power_off_how` = quick unless Never (the sound plays after the
  stop). `tv.note_sound_fallback` -> state `gui_hint_due`, said once in the menu (`manager.gui_sounds_hint`).
  1.2.0's leftovers (`gui_sounds.json` "active", `gui_sounds_orig`, `cc_pause_orig`) are never put
  back: `manager.kodi_settings_leftovers` says once what changed and deletes them.
- **DTS passthrough: never open a DTS file at an offset** (N2, 18 Nov). Kodi 21's passthrough
  parser can misread the first DTS-HD MA frame after a StartOffset open ('SyncDTS - dts stream
  detected (6 channels ... syncword: 0x5b48fc8e ... framesize 3612)'; Planet Earth II S01E03 at
  19:05-19:07 every time, Kodi's own player too); ALSA then fails 'Unable to open the requested
  channel layout' every 0.5 s until Kodi restarts, the player blocks (frozen picture, slow starts,
  Kodi's own player OOM-crashed in 3 min and once jammed the NTFS drive). Passthrough off/on and an
  output-device switch while stuck do NOT clear it. Opened at 0 and seeked to the same spots it never
  stuck (the stream is already DTS-HD; the seek's misread keeps the type): `tv.dts_risky` /
  `seek_dts` (library audio codec via Files.GetFileDetails). Safety net `audiowatch.py` (service
  thread, tails kodi.log): asks *Restart Kodi* / *Not now* (TV on or off, since 1.2.1); TV on + yes ->
  `resume_tv`, then RestartApp. With *DTS-HD capable
  receiver* off the same misread reads as 'dtsHD (core)' and plays (19 Nov): the wedge needs DTS-HD on. Tools:
  `.claude/tools/n2/dts_probe.py`, `dts_wedge.py`, `flip_test.py`.
- **state.json: only `K.update_state()` writes it** (lock, fresh read, only its keys, own temp file,
  never over an unreadable file); `K.load_state()` reads. The old shared `state.json.tmp` + read-
  modify-write lost cc_on / last_channel / gui_sounds_orig when two saves met (TV start);
  `.claude/tools/state_race.py` proves it (old code FAIL, new PASS).
- **Never change Kodi's volume from the add-on** (it shows the volume bar, changes the
  viewer's own volume, and stays wrong if anything fails). No `Application.SetVolume` /
  `SetMute` and no volume-step fades: promo themes play at the file's own level and are
  cut with the card; the built-in tune has its level and fade baked into the file.
  Kodi already handles the remote's Volume/Mute keys while CableBox's windows are open
  (verified in Kodi 21.3: the window receives the action *and* Kodi changes the volume),
  so passing them on as well made each press count twice and made Mute cancel itself.
- **Kodi 21 script add-ons can't ship fonts.** A `Font.xml` in the add-on's skin folder is
  ignored (labels fall back to the default font); only the active skin's fonts work. The 90s
  promo lettering is therefore pictures of letters (`media/promo90s/glyphs`) placed by
  `promos.apply_card` into fixed image slots in the skin XML (ids 1300-1527).
- **Channel names are never cut off** (no "..."): Kodi labels can't shrink text, so each
  name label has a variant per skin font plus a two-line one, and Python picks one with
  `promos.fit_font(text, width, ladder, two)` (Noto Sans widths, `promos._px`), setting a
  property the variants' `<visible>` test (`promo_kicker_f90` / `_fm`, `ch_name_fsb` /
  `_foa`, the guide's `nfit`, `sid_label_fit`). A new place that shows a channel name
  needs the same. Fonts are Estuary's; other skins' sizes may differ.
- **An image slot emptied with `setImage("")` while its group is hidden keeps showing its old
  picture** when the group shows again (Kodi 21): the squeeze and a break's first card after a
  programme are lettered while their group is hidden. Letter slots are emptied *and*
  `setVisible(False)`, and `setVisible(True)` when used (`ads.Slots.fill`, `promos._fill`).
- **Never open a file just as the static clip ends:** Kodi's end-of-playlist handling for
  the clip then closes the file just opened (0.35 s of playback, `CVideoPlayer::OnExit`, then
  black until the watchdog). The clip is 2.5 s long so the 0.55 s hold always ends well before
  it. A file that stops within `EARLY_STOP` s of opening is reopened at once (`tv.early_stop`),
  a second stop gets the stand-in (not marked unplayable). EDL files' "Error adding mute"
  warnings are harmless (rig: 9 mid-file starts around overlapping cuts and mutes all played).
- **Tuning in mid-programme:** Kodi takes a moment to open and seek (2-3 s in the rig), and starts
  at the keyframe before the asked position when that's more than ~16 s back (the rig's
  25-second-GOP test media; real encodes have keyframes every 0.5-10 s). `tv.play` adds a learned
  start delay (`start_lag`: median of the last 10 tune-ins' open + seek time, 0-3 s; a sample
  more than 1.5 s off is a keyframe landing and is left out unless 3 in a row agree); the
  keyframe part is Kodi's. Only real tune-ins get it: CableBox's own start of a part after a
  break (`PART_START`) starts exactly at the mark.
- **The black cover (`tv.set_cover`) at every start partway in:** a tune-in keeps it until
  the first captions check has run (`Captions.checked_at`) and, with CC off, until Kodi
  reports its remembered subtitles off (1.5 s at most); a part after a break keeps it until
  the picture reaches the mark. Never trust `getTime()` before AV start: Kodi reports the
  position it was asked for (then the old file's). The cover is mirrored to the Home
  property `cablebox42.cover` for `cc_off_check.py`, which fails a round on any subtitle
  sample not under it. Run `cc_off_check.py setup` before every run: each CC-off round makes
  Kodi save "subtitles off" in the film's per-file memory, and a worn fixture turns the
  re-show test into a viewer's choice (CableBox then rightly switches CC on).
- **The CC setting (`state.json` cc_on) changes only through CableBox's own CC controls**
  (`Captions.switch` / `set_track` / `set_off` / `load_file`). What `_watch` sees from
  outside - Kodi re-applying its per-file "subtitles on", a phone remote, Kodi's menu - is
  for that programme only (`allowed` / `muted` sets), never the setting: Kodi's own re-show
  used to switch CC on for good (the Godfather setup). `cc_off_check.py` fails a round when
  the CC setting has changed. **A cc_on never set (no key) is Off** (`Captions.on` is True/False only):
  it used to mean "leave Kodi alone" while the menu said Off, so Kodi's per-file "subtitles on"
  showed and went captions mode (full screen, 23.98 Hz) on the N2 (20 Nov).
- **guide_check.py switches the TV off with the Stop key first:** in captions mode (Kodi's
  full-screen player under CableBox's overlay dialog) Kodi refuses ActivateWindow(home)
  ("active modal dialogs") and the guide never comes up.
- **House promos never name the show the promo before named:** on a marathon channel the
  only show for hours is also the next one; `_resolve_promos` turns it into another
  channel's promo (`_house_cross_for`) or, failing that, the station ID card (`pt` 0).
- **A part ending mid-file (chapter mark or timed break) ends by the picture, not the clock**
  (`tv.end_at_mark`): the switch to the break is asked for when `getTime()` reaches the mark
  less `SWITCH_LEAD` (Kodi's switch time, measured in the rig), and `early_to` keeps the clock
  from bringing the part back until its slot ends. Without it the picture ran a few tenths
  ahead of the clock and ~0.5 s of the next act showed before the break. Rig check:
  `break_frames.py` films the screen around each break of the colour-act episodes
  (`rig/mkacts.sh`, `lineup-acts.json`): no frame of the wrong act on either side.
- **Image controls added from Python are unreliable**: `addControls` + a visible condition +
  entrance animations drew nothing until something else was added later. Use controls
  declared in the skin XML and fill them from Python (`setImage`, `setPosition`).
  Python's `colorDiffuse` is `0xAARRGGBB` (the XML's `AARRGGBB`).
- **`background="true"` textures load after the control is visible.** The promo card's
  title used to show only while `promo_logo` was empty, so it showed through while a logo
  loaded. Now `promos.card` sets *either* `promo_logo` *or* `promo_title` (logo only when
  `logo_ready`: the file exists and is in Kodi's texture cache), each control keys off its
  own property, and `tv.prefetch_promo` preloads the next logo via the skin's
  `promo_preload` image during the item before the card.
- **`Addons.ExecuteAddon` / `RunScript` split parameters at commas**; pass lists with `|`.
- **Still windows screenshot stale**: Kodi only redraws what changes, so `TakeScreenshot` of
  a window that has stopped moving can return an old frame. The contact sheet turns dirty
  regions off (`<algorithmdirtyregions>0`) in its portable profile.
- **Interface sounds need a playing stream or no stream.** `xbmc.playSFX` stalls while
  a programme is merely paused. The turn-off path pauses (instant silence), stops the
  programme (`release_audio()`), waits ~250 ms, then plays the sound.
- **An empty sound skin, or GUI sound volume 0, silences CableBox's own sounds too**
  (`CGUIAudioManager::Enable`, `PlayPythonSound` uses the GUI volume).
- **Station folders match exactly** (name, call letters, `N`, `Channel N`, `CH N`;
  case/punctuation ignored). Only time-block folders may match by "ends with". The old
  ends-with rule made "Disney Showcase 13" pass for channel 3.
- **Breaks are planned hours ahead**, so new clips appear in breaks planned later;
  a refresh (on closing Settings / the Channel manager / a tool, or *Tools → Refresh
  schedules*) uses them from each channel's next programme. Don't promise "from the
  next break".
- **Never throw a plan away to apply a change: cut it** (`ChannelSchedule.cut`). A
  wipe replans from the half hour, replacing what's on air and skipping every episode
  already planned (bookmarks move when an episode is *planned*). Every bookmark change
  while planning goes in the schedule's undo log; cut() puts them back. A show's
  bookmark is shared (series.json) only on its home channel; channels' hashes include
  their home shows so the old home is cut when a show moves.
- **Library caches live in each Kodi process** (TV, service, menus; 30 min). After a
  library change call `library.new_generation()` (refresh() does) so the others drop
  theirs too, and re-read `assign.json` before treating a channel as changed, or the
  TV and the service undo each other's home channels.
- **Planned black + one file at a time = 1.5-2 s gaps between spots.** `_fill` used to
  spread leftover seconds as black after each spot, and each spot ending on its own made
  Kodi close the player and the audio device and open the next file (~0.5 s in the rig,
  slower with passthrough). Now breaks are filled completely and the next item waits in
  Kodi's video playlist (`tv.queue_next`/`take_queued`): Kodi moves on in ~0.12 s with no
  black frame. Don't `playnext()` an item in its last ~1.5 s: it crosses Kodi's own move
  and leaves the player stopped (12 s of black until the watchdog). Rig: 1.3-1.7 s black
  per switch before, 0-0.12 s after (2026-11-12).
- **A control keeps drawing while its `Visible` animation runs**, even after its condition
  turns false (Kodi 21). The Modern promo background zooms for 16 s; a house break's
  next card (8-15 s later) without a picture still showed the old one. Long `Visible`
  animations need a short `Hidden` animation. Setting the property empty doesn't help.
- **Never hand Kodi a planned file without checking it exists** (`tv.file_missing`):
  for a missing file Kodi shows its own "Playback failed" box, which stays over the TV
  until someone presses OK, and `onPlayBackError` doesn't come for it (12 s of black).
- **Anything that changes what schedules are planned from must end in
  `manager.refresh_if_changed()`** (settings, lineup, station clips; applied.json
  remembers what the last refresh used), holding `TOOL_BUSY` like any tool.
  But only after something was saved: `planner.open_planner` returns True when it saved,
  `manager()` when the lineup differs from when it opened (or a station-folder screen ran,
  `_FOLDERS_TOUCHED`); the main menu skips the check otherwise. Working out home channels
  (`refresh_assignments`) took 14.3 s on the N2 on every Channel manager exit with no edit
  (first in a menu session; ~all4, 18 Nov); ~all5 with no edit: 0.4 s. `Lineup.refresh` works
  them out itself.
- **Kodi caches an add-on's strings until Kodi restarts.** After editing `strings.po`,
  restart Kodi before testing: `_()` finds the id in the new file but Kodi returns the
  old text for it (a changed `%s` count then raises "not enough arguments").
- **Kodi's yes/no dialog text box shows 4 lines** (Estuary, 720p and 1080p); more
  scrolls the top lines out of sight. Put a long question in the dialog's heading.
  `yesnocustom` buttons read yes / no / custom from left to right, focus on *no*.
- **A library path whose case differs from the file on disk doesn't open through `xbmcvfs.File`** (Windows,
  Kodi 21: size 0, no bytes) although Python's `open()` and ffprobe read it. Happens when a file is renamed
  ('9 to 5' -> '9 To 5') after the library scan. Music videos use the name found on disk (`musicvideo_files`).
- **Vertical `grouplist` + `<align>right</align>` sits its items on the bottom edge** (Boombox caption):
  hidden lines close up and the block keeps one baseline.
- **This add-on's `settings.xml` is the old format, which has no setting levels**: Kodi 21 ignores a
  `level="3"` attribute (the setting shows at Standard). Expert-only settings need the new format.
- **Anything started from a Settings button must set `manager.TOOL_BUSY`** while it runs (tools via
  `run_tool`, Preview promo itself): `open_settings` waits only 2 s for it, then the CableBox menu
  opens again - over whatever is on screen.
- **`manager.Busy` is Kodi's centred, non-cancellable progress box** (`DialogProgress`: *Updating your
  channels*, the stage, *The menu comes back when this is done.*) for the refresh the viewer waits on;
  quiet (the service) or the TV on (`cablebox42.running`): no box. Shown by its own thread after 0.5 s
  (creating a DialogProgress from a thread works, rig); `open_settings` arms it only after its 2 s tool
  wait (`later=True`, `go()`), so OK with nothing changed shows no box. Kodi 21 after Cancel or Back
  (rig, 20 Nov): the box stays open, the heading gains ' : Cancelling...', the button doesn't grey, and
  `iscanceled()` stays True until the box has really closed (a new DialogProgress opened at once still
  says True). So each press closes the box, waits until `Window.IsVisible(progressdialog)` is false
  (~0.3 s) and opens a new one (re-armed for the next press) with *Almost done - this can't be stopped*
  for 3 s; after `STALL` (60 s) with no change of stage or percentage the press turns it into Kodi's
  corner bar (*Still working - the menu comes back when it's done*) instead, so a stuck refresh never
  holds the screen. Never stop a refresh halfway (channels cut but not planned again).
- **Kodi's music player (PAPlayer) overlaps short files at a repeat or playlist step:** a 2 s or 4 s
  WAV on repeat-one (or the same file queued 4 times) starts each repeat 0.4 s before the previous
  one ends - two copies at once, +6 dB for 0.4 s every loop (plain Kodi 21.3 in the rig, crossfade
  off). 6, 8 and 10 s files repeat seamlessly. The off-air tone (`media/offair_tone.wav`) is therefore
  10 s (10,000 whole cycles). Check a loop with a recording, not by ear in the log.
- **The guide crawl** (`tv.crawl_loop`): list 50 is a `wraplist` with `<scrolltime tween="linear">3200`,
  moved by `Control.Move(50,1)` from its own thread every step (3.0 / 2.5 / 1.7 s). A linear scroll
  restarts from where it is, so a move arriving mid-scroll keeps the speed at exactly one row a
  step - the scroll time must stay above the slowest step and below twice the fastest (the list
  is 8 rows tall so Kodi's jump correction, `itemsPerPage / 4` rows, never fires). The 5-minute
  refresh changes the rows in place (`getListItem(i).setProperty`); `reset()` would jump.
  Rig: `rec F.mp4 40 "RunScript(script.cablebox42,watch,2)"`, then `.claude/tools/crawl_speed.py F.mp4`
  (in the rig) measures the grid's motion: a constant 35 px/s at 1080p (Normal), no still frames.
- **Skin conditions group with `[ ]`, not `( )`**, and `String.EndsWith(...,2)` also matches
  `font12`: the guide's cells use the value `two` for their two-line variant.
- **A `grouplist` clips its children to its own rectangle** (Kodi 21, verified in the rig): the weather
  map's tiles (`media/wxmap`, slots 4101-4112) sit in a group inside a grouplist and are moved with
  `setPosition` relative to it; a plain `group` would let them spill over the header and ticker.
- **The skin folder is `resources/skins/Default`** (capital D): a path built as `.../default/...` works
  on Windows and fails on Linux/CoreELEC (the weather map's `index.json` did).
- **Weather map and cities** come from Natural Earth (public domain) via `G:/CableBox42/rig/wx_prerender.py`
  (not shipped; the GeoJSON sources are in `G:/CableBox42/rig/naturalearth/`): `resources/weather/places.json`
  (places of 50,000+) and the 32768-px equirectangular world in 1024-px tiles (~1.9 MB, ocean-only
  tiles left out). `.claude/tools/gen_weather_xml.py` writes the two pages into the TV skin.
- **Music channels, Step 0 (Windows, Kodi 21.3, 2026-11-15; N2 still to do).** Songs in Kodi's
  *music* playlist played `windowed=True` under the TV window (PAPlayer): Kodi's visualisation window
  never opened (also not in Kodi's own player started from a script: it stayed on Home), the dim
  screensaver (3 min) never came on in 5 min of songs (the TV's `InhibitScreensaver`), the player never
  stopped between songs and the estimated silence at each change was 0.02-0.09 s, the same as Kodi's
  own player - including 44.1 kHz stereo <-> 48 kHz 5.1 changes (`onQueueNextItem`, then the next
  song). That box's output is DirectSound fixed at 48 kHz and refresh switching is off, so whether a
  rate change reopens the output (and blackouts video <-> music) is the N2's question: until then
  `music.RATE_GROUPS` stays off. `MusicPlayer.SampleRate/Codec/Channels/BitsPerSample` are filled for
  PAPlayer; `Player.Process(audio...)` is not. `System.IdleTime` needs a parameter.
- **On this PC, 127.0.0.1:9090 is the WSL rig's Kodi** (`wslrelay` forwards it): JSON-RPC sent there
  drives the rig, not the Windows Kodi (whose own TCP JSON-RPC can't bind, and whose web server has a
  password). Reach the Windows Kodi through its event server: `python G:/CableBox42/rig/kodisend.py
  "RunScript(...)"` (UDP 9777, what `kodi-send` does). Start Kodi as a normal app, not from a tool's
  shell: Kodi started with `Start-Process` from a tool closes when that shell ends.
- **One videowindow per window, ever.** A second `videowindow` control in the TV skin (guide stage 3's
  top-half frame), even hidden, made Kodi redraw the TV window at half the display rate while video
  played (N2, 2026-11-18: 29.8 fps at 60 Hz, 11.7-12.2 at 23.98 Hz; 1.1.1 and 1.2.0 with one: 59.6).
  On the N2 a video frame reaches the screen only on a redraw, so at 23.98 Hz every other film frame
  was skipped (~12/s, Kodi's skip counter): stop motion. Found by elimination on the N2: dev's code
  with 1.2.0's skin = 60, dev's skin without the guide's videowindow = 59.5; the tick loop, the retro /
  promo groups and the videowindow's squeeze animation made no difference. Moving control 10 into the
  guide's frame instead failed on the N2: its hardware video layer doesn't follow a zoom on the video
  control (absolute-rectangle or percentage: a black band, the picture too big and cropped; fine in the
  rig, which draws video in software), and Kodi's Python can't get a videowindow at all ("Unknown
  control type for python"). So the guide's top-half video was dropped (18 Nov): text and music, as in
  1.2.0; the `guide_top` setting, `guide_top.json` and the service's TopReader went with it. Squeezed
  credits zoom control 10 too: check them on the N2. The Windows rig can't show any of this (no vsync:
  plain Kodi 365 fps, any window over video ~160): measure on the N2 (`System.FPS`, Kodi's skip counter).
- **The TV skin needs one always-running animation to keep drawing** (N2, 10 Dec): 1.2.1's channel-number
  group had a `condition="true" pulse="true"` fade that kept Kodi redrawing the window every frame
  (System.FPS 59.5-60.5). Build 4 removed it with the number's flicker and the N2 fell to 13-16 fps
  (System.FPS stuck, GUI not redrawing: on the N2 a video frame reaches the screen only on a redraw).
  The "redraw heartbeat" (a 1 px, almost invisible image with the same pulse, last control in both
  skins) restores 60. Never remove it; measure `n2 info System.FPS` on the N2 (video playing) after any
  skin change. `n2 key` refuses volume actions, so the volume keys are tried by hand.
- **Captions mode only on CableBox's settled choice** (`Captions.showing_settled`): right after a start
  Kodi still reports the file's remembered "subtitles on" (late on CoreELEC), so `fs_wanted` read
  `cc.showing` with CC off and went full screen - which switches the display to the film's rate
  (refresh "On start/stop") and left it at 23.98 Hz for the TV window afterwards.
- **A changed default in `settings.xml` does not reach a row the profile already stores** (Kodi 21.3, rig,
  19 Nov): Kodi reads the stored value even when the row is marked `default="true"`, and the mark only
  means "value equals the default" (picking Off under an Off default writes it too). After the next save
  the mark drops and the old value looks user-set for good. Only a row the profile doesn't have (new
  setting, fresh profile, *Start over* with settings) gets the new default. 1.2.0's four new defaults
  (`promos_on`, `house_breaks` 1, `promo_extras`, `summer_reruns` 1) reach 1.1.1 users because 1.1.1 had
  none of those rows; profiles saved by a 1.2.0 test build keep the old values. Changing an existing
  setting's default needs a one-time step in the add-on, or it changes nothing for existing users.
- **Never write a setting through a long-lived `xbmcaddon.Addon` object** (the service's `K.ADDON`): in another
  process it still holds the values from when it was made, and `setSetting` writes them all back (rig, 19 Nov:
  a script's old object wrote `chapters_status` and Promo look went back to Early-90s after the viewer's OK).
  Write with `K.set_setting` (a fresh object each time); read with `K.setting`.
- **Waits in loops use `K.closing(secs)`** (`xbmc.Monitor().waitForAbort` per thread, a plain sleep
  outside Kodi), never `xbmc.sleep` / `time.sleep`, and stop when it returns True: the kodi-review bot
  flags `py.sleep-loop`, and a long loop must not hold up Kodi's exit.
- **CableBox never reads the drive alongside Kodi's library scan** (N2, 20 Nov and 16 Dec twice): Kodi's
  scan (start-up *Update library on startup*, or any other) plus a CableBox refresh jammed the N2's USB drive:
  the NTFS driver (ntfs-3g, one thread) deadlocked on itself (`fuse_dev_write -> kern_path -> fuse_permission ->
  request_wait_answer`, after a FUSE canonical-path request from an `open()`), every reader waited for good, only
  a reboot cleared it (`G:\CableBox42\briefs\refresh-during-library-scan.md`). `manager.refresh_now` waits for
  `library.kodi_scanning()` first (the box says *Waiting for Kodi's library scan to finish...*, at most
  `SCAN_WAIT_MAX`); the service's `ScanHold` holds its refreshes, top-ups, clip measuring and specials re-plans
  while Kodi scans and for `STARTUP_SCAN_GRACE` after Kodi starts when Kodi's start-up scan is due; the chapter
  reader pauses. The TV goes on with what's planned. Never start or stop Kodi's scans from CableBox.
- **AV1: read the Amlogic driver's codec list by entry** (`probe.av1_hardware`). The N2's
  `/sys/class/amstream/vcodec_profile` lists `av1_unsupport:;` and an empty `mav1:;`; the old test
  `"av1" in text` read that as support (1.0.0-1.2.3 beta), so AV1 commercials were planned and Kodi's software
  decoder (dav1d) froze the N2 and segfaulted in `CRendererAML::Reset()` (28 Oct, 16 Dec). The decision is logged
  once a Kodi session (`AV1 videos: ...`, Home property `cablebox42.av1`); `tv.av1_skip` refuses an AV1 file at
  play time on such a box (planned earlier, the programme on air at an update). Checks:
  `.claude/tools/av1_check.py` (the N2's real list in `fixtures/`), `av1_gate_check.py` (offline, real AV1 files
  from `G:/CableBox42/rig/av1`: commercials, Extras promos, Behind the scenes in every mode).
- **A block's first entry can be a movie's intro** (`briefs\preshow-intros.md`, 1.2.3): `scheduler._intro` puts a
  `"clip"` entry with `"in": 1` (the movie's title in `t`) at a movie block's start, the movie right after it, the
  break after the movie shorter by its length; the block (guide, banner, What's on now) is the movie's. Its folder: a special block's own `intro_path` (its movies)
  > the channel's `intro_path` (channel manager) > the station folder's `intros/` (`stations.KIND_NAMES["intros"]`,
  `clip_folder`: a branding block's folder first); the manager's row says "station folder (N clips)" then. Code that
  wants a block's programme uses `sched.first_entry(b)` / `tv.block_entry` / `_block_path`, never
  `entry_at(b["s"])`. A channel with no `intro_path` (and no special block with one) must plan exactly as before:
  `ab.sh` with `lineup-gaps.json` (0 differ) and `intro_check.py` (rig, `lineup-intros.json`). Before a fixed start
  every pick goes through `_fits(t, room)`: a movie needs its intro's length too (the slot's clip is known from t,
  `_intro_clip`), except one picked by name for a pin or special: `_program` airs it without the intro when both don't
  fit (log: "intro skipped for room"); `intro_room_check.py` (rig, `lineup-introroom.json`). The banner's text is
  refreshed at an intro's start too (`kind == "show" or e.get("in")`). N2, 17 Dec (`n2\intros-session-2026-12-17.md`):
  a queued intro -> movie still logs `CVideoPlayer::OnExit` and ~0.5 s to the movie's OpenFile - Kodi reopens its
  player when the format changes (a plain Kodi playlist of the same two files: 0.50-0.64 s), no refresh-rate switch
  in the TV window, DTS-HD MA after a stereo intro fine. **Open:** `queue_next` checks the next file
  (`file_missing`) in the tick thread; when the movies' USB drive sleeps (intros on another drive, the TV turned on
  mid-intro) that check blocks for the spin-up (9-19 s on the N2's Elements drive) and the movie starts that late.
  Not fixed in 1.2.3 (README/HOWTO tip: intros on the movies' drive); parked in `briefs\parked\stalled-drive.md`
  (second case) with the fix: wake the drive at the intro's start, check files off the tick thread.
- **The watchdog leaves a queued move alone** (`tv.watchdog`, rig 17 Dec): when the item before runs into the next
  slot (it started late), `take_queued` waits for Kodi's own move (`awaiting`, deadline 2.5 s, `check_awaiting`).
  The player is not playing for a moment during that move; the watchdog used to read it as an early stop and
  reopen the file, cutting across Kodi's move ("PlayFile: Ignored 1 playback thread messages" at debug level,
  ~1.5 s of black before a movie after its intro). The N2's four "opening it again" lines in the hour on ch 5 of
  16 Dec are other cases, not this: an AV1 file refused at play time, a DTS-HD episode opened (not queued) just as
  the item before ended, a stop read as -29.3 s, a video right after a promo with a theme.
- **A key no control takes goes on to Kodi's player** (`briefs\keyboard-digits.md`, Kodi 21.3 source and rig, 19 Dec):
  a Python window's `onAction` can't consume a key; `CSeekHandler` then reads `Number0-9` / `JumpSMS2-9` as a time to
  jump to (`Player.SeekNumeric`, 2.5 s; Estuary's seek bar over the full-screen player; OK jumps). So both skins have
  an invisible spin control (9000, the default control: takes `Number0-9`) and a list (9001: takes `JumpSMS2-9`), and
  `tv.focus_digits` keeps the focus on the one this viewer's keys need (`sms_keys` in state.json). No control takes
  both, and none may take everything: volume and the rest must still reach Kodi. Never an edit control: with one
  focused Kodi bypasses the keymap for every printable key. `tv.digit_of` reads the key's button code, so a digit
  key mapped to anything else is still channel entry (not `PlayPause`: Kodi drops the code). Checks:
  `.claude/tools/digits_check.py` (offline) and `keyboard_digits.py` (rig, real X11 key events; `lineup-digits.json`,
  `power_effect=false`, a music folder for Guide and Weather, else nothing plays there).
- **Wait for me** (`waiting.py`, 1.2.4): planning never moves a waiting show's bookmark (`_bm_set` returns early), only
  `tv.wait_watched` does. Every airing in the plan assumes "not watched", so an airing that ends unwatched needs no
  re-plan; only a moved bookmark makes blocks stale (block `w` = series, `wa` = the bookmark it was planned after,
  `behind`). `_replan_airing` plans one block aside (`copy.copy(self)`) and swaps it in; another slot count or no room
  before a pin: `_plan_from`. The service must never run `follow_waiting` with the TV on (two writers); it runs inside
  `ensure_all`. Runs of a channel's own follow the shared bookmark (`wk` in the schedule's state) and rejoin it when the show stops
  waiting. Nothing waiting = `fingerprint` '' = hashes, plans and `applied.json` exactly as before. `search_pick(bulk=True)`:
  Select all / Clear all act on the names shown. Two channels pinned to one show is the way to test a "second
  channel": unpinned, the clash rule keeps it off one of them.
- **Between shows** (`briefs\between-shows.md`, 1.2.4): channel key `between` (`"id"` / `"break"`, no key = Off, never in
  `channels.DEFAULTS`: the hash must not change), used only by `scheduler._between()` = slot 0 and `PROGRAM_TYPES`.
  Everything hangs on that test, so Off and clocked channels plan as before (`between_ab.py OLD_ZIP`: 0 differ). The break belongs
  to the programme before it: `_program` adds `_between_after` to the no-clock end and fills with `_between_fill` (no midroll).
  After a run of shorts it can't be known which one is last, so `_between_before` adds it when the next programme (or off-air,
  `_offair`) is planned, and moves that block's mark, undo and `_plan_t` along; `_no_programme` starts with it. A pinned slot
  whose programmes would run into the next fixed start only because of the breaks is planned again without them
  (`_between_undo`, `_tight`). `cut()` may replace `data["marks"]` / `["undo"]` during planning: never hold on to those lists.
  **No-clock block starts aren't whole milliseconds, entries are:** `cut()` at a mark could keep the next programme's first entry
  and block (`e["s"]` rounded to a hair below the mark), under the new plan: `entry_at` found the new one, `next_block` and
  `blocks_between` (banner, guide) the leftover first. Compare with `near` (c less a millisecond), never `e["s"] < c`. Builds up to
  668a7a0: 1 refresh in 6 with lengths to a hundredth (files CableBox measured), none with whole seconds (Kodi's library, and so
  the rig's: `real.py`'s `-hundredths` cases). `between_ab.py` counts them.
  `_house_fill` puts the station ID clip first whenever a programme-end gap fits it (clocked house-break channels too).
- `kodi-addon-checker` rejects `<news>` over 1500 characters. Keep the newest release
  notes there and the full history in `changelog.txt`.

## Testing

- `python3 -m pyflakes resources/lib/*.py` and `python3 -m py_compile resources/lib/*.py`.
- Check `strings.po` covers every `_("...")` literal and has no stale entries.
- Real Kodi: the test rig (next section). Audio timing there is not hardware-accurate;
  the N2 has the final word.
- Promo cards: `python .claude/promo-contact-sheet.py --kodi G:/Kodi` renders every
  library show's promo at 1080p and 720p in a portable *copy* of Kodi (own profile; the
  user's library DB and CableBox data are copied in, never written) and writes
  `G:/CableBox42/promo-contact-sheet/index.html`. Windows only; Kodi must be closed
  (one copy at a time). Cards come from `promo_preview.card_for_show`, the same code as
  *Settings → Breaks → Preview a promo*.
- **N2 over the network** (`.claude/tools/n2/`, `briefs/n2-remote-testing.md`): `bash .claude/tools/n2/n2 preflight`
  first (TV on, media drive awake), then `install ZIP`, `key`, `goto`, `shot`, `log`, `audio`, `set`, `time run`,
  `snap`/`compare`, `restore`, `drive` (a refresh or the drive seems stuck: record it before anything restarts),
  `bool` (Kodi booleans such as `Window.IsVisible(...)`; `info` reads labels and gets them empty). Address and
  login in `G:\CableBox42\n2\n2.conf` (not in the repo); files under `G:\CableBox42\n2\`. Ask the maintainer
  before every session; never change audio or Kodi's own settings. **CoreELEC's busybox has no `timeout`**
  (exit 127 at once): `timeout 60 ls X || echo hung` reports a hang that isn't one (20 Nov, which led to a
  reboot on a wrong reading). Time remote commands on the PC side (`n2.ssh(..., timeout=)`, `n2 drive`).
- Hardware: the maintainer tests on the N2. On CoreELEC, `pastekodi` uploads the log;
  BusyBox tools (`ps`, `sed`) have fewer options than GNU.

## Test rig (Kodi 21, already built: run `ensure`, never rebuild)

- **Where:** a WSL distro of its own, **`CableBoxRig`** (Ubuntu 26.04, Kodi 21.3, Xvfb,
  PulseAudio null sink you can record). Its disk is
  `G:\WSL\CableBoxRig\ext4.vhdx` (moved from the SSD to G:, a USB hard
  disk, in Dec 2026: timings measured earlier on the SSD may now read slower; a cold Kodi start there took 20 s);
  snapshots go in `G:\CableBox42\rig\snapshots\`.
  Outside the repo; it survives
  sessions, reboots and `wsl --shutdown`. Inside: Kodi profile `/root/.kodi`, test
  library `/root/library/tv` (Seinfeld, Friends, Mr. Bean, Star Trek TNG), outputs
  `/root/test`. The repo is at `/mnt/g/CableBox42/script.cablebox42`.
- **Start of every session:** `bash .claude/kodi21-test-vm.sh ensure` (Git Bash). It
  reuses the rig and starts Kodi in seconds; it builds only if the distro is missing or
  broken (from the newest snapshot if there is one, otherwise ~10 min of debootstrap in
  the `Ubuntu` distro). **Never run `setup` on Windows** and never make a second rig.
- **Install a build:** `bash .claude/kodi21-test-vm.sh install ../test-builds/<zip>`
  (enables it in Kodi's database and restarts Kodi). `lineup [FILE.json]` writes the
  3-channel test lineup (or yours), turns on the test commercials (`/root/library/ads`)
  and starts schedules afresh; `setting ID=VALUE...` sets CableBox settings (Kodi is
  stopped around it, or it writes its own copy back); `status` says what's installed
  and running.
- **Kodi 21's add-on settings dialog: Back cancels, only OK saves.** From a list item
  it's `Right Right Select` (the scrollbar takes the first Right).
- **Kodi repository checker:** `bash .claude/kodi21-test-vm.sh check ../test-builds/<zip>` runs
  `kodi-addon-checker --branch omega` on the unzipped build (installed in the rig in its own
  venv `/opt/kac`, on PATH; `ensure` and `setup` install it if it's missing). Expected result:
  0 problems and 1 warning, *403 Forbidden for url: https://forum.kodi.tv/...*: Kodi's forum
  blocks the checker's request, so it can't check the `<forum>` link (1.1.1 had it too).
  Only file endings on its whitelist pass: sounds ship as `.wav` (not mp3/ogg), clips as `.mp4`.
  *ERROR: 'Repository' object has no attribute 'addons'* (1 problem) means it couldn't
  download Kodi's omega repository index for the dependency check: run it again.
- **Drive it:** `send Down Select 2 Back` (numbers are pauses), `shot FILE.png`,
  `rec FILE.mp4 SECS [actions]` (picture + sound), `log [N]`, `sh 'CMD'`, `zap`, `stop`.
- **Break gaps** (`.claude/tools/`): `gaps.py [HOURS] [-v]` (inside the rig:
  `sh 'python3 /mnt/g/CableBox42/script.cablebox42/.claude/tools/gaps.py 6'`) lists every
  break's length, what its clips really play (ffprobe) and the leftover, flags a clip in a
  longer slot and spot repeats, and ends PASS/FAIL. `gaps_user.py ADDON_DATA HOURS` does
  the same read-only on a real Kodi's schedules (Windows Python, durations.json lengths).
  `notes.py SECS OUT` logs Kodi's player events with times (switch = OnStop -> next
  OnAVStart); `queue.py` plays three spots in a plain Kodi playlist as a reference.
  `recbreak.sh CH_ID CH_NUM` records the channel's next break and lists every switch,
  black frame and silence; `queue_test.py zap|back|refresh` checks the queued item never
  plays on the wrong channel, after Back, or after a replan; `breaks.py CH_ID [N]` prints
  breaks item by item. `lineup-gaps.json` is the 4-channel lineup with the movie channel.
  `ab.sh run` pins `promos_on`, `house_breaks`, `promo_extras`, `summer_reruns` to their pre-1.2.0~defaults1
  values (a run's own ID=VALUE wins; `AB_NEW_DEFAULTS=1` skips it); `plan_check.sh` and `hol_cases.sh` set them too.
  On Windows: `fill_replay.py ADDON_DATA [HOURS]` replays a real Kodi's breaks through
  this repo's `_fill` offline; `build_zip.py OUT.zip` builds a test zip (Git Bash has no zip).
  House breaks: `house_check.py [HOURS]` (rig; `CB_DATA=DIR` reads another addon_data read-only) checks cross-channel promos against the
  other schedule, repeats and system-ad availability, and per gap: a promo target not twice in 10 min nor over 3 times, each system / retro ad once,
  'tomorrow' before off-air at most twice (`lineup-gapvariety.json` with `SHORTS=2`: Shorties TV's 22-min gaps and its 04:00-07:00 off-air, Beacon off-air 02:00-06:00); `ab.sh save|run|diff` plans two
  builds from the same saved state and compares them entry by entry; `shots_at.sh`
  screenshots at given times; `check_strings.py` checks every `_()` text is in strings.po.
  Retro ads: `retro_check.py [HOURS] [-v]` (rig) checks repeats, the 2-hour rule, running
  gags, kids' channels, seasons, that videocassette cards name library movies and the
  per-break caps (2, 4 Movies; 3 a run, 4 Movies), video-themed limits (one a break, not two breaks running, 1 in 6 General / 1 in 3 Movies /
  1 in 4 others; prints per channel ads per break, video shares and `retro_stats` fallbacks);
  `lineup-retro.json` adds a kids-flavour channel; `lineup-names.json` is the same with long
  names (The Exploration Channel with its logo, a 40-character name without one). The rig's `lineup` turns the test
  commercials on: `setting commercials_path=` for house breaks.
  `plan_check.sh ZIP LINEUP OUT [refresh]` (Git Bash; `SHORTS=2` for one short per slot) installs,
  plans 24 h and runs retro_check, gaps, house_check and `guide_check.py` (every channel has a
  guide row; no "tick failed" in kodi.log), then optionally Tools > Refresh schedules and
  retro_check again on the files it left. `retro_check.py --data DIR --db FILE` reads a real
  Kodi's schedules read-only (blocks planned by an earlier build set aside). `lineup-shorts.json`
  adds Shorties TV (the rig's `shorts` command makes the 8-minute Shorties show) and All Movies
  (the rig's 2-minute films air as *Short Subjects*); `lineup-upnext.json` adds a Boombox channel
  on `/root/library/mv/` (the rig's `mvs` command makes 14 music videos). `SKIP=0..3` sets
  *Skip episodes shorter than* for `plan_check.sh`.
  Squeezed credits: `squeeze_check.py [HOURS] [-v]` (rig) checks every planned episode's squeeze start against the rules (chapters / final 30 s fallback / none for movies, under 15 min, a pinned-slot cut); `lineup-squeeze.json` has each case (set Sign-off TV's off-air window just ahead to check live that nothing squeezes before off-air). `lineup-bulk.json`: 12 channels over the 60 *Bulk Show* folders that `/mnt/g/CableBox42/rig/mkbig.sh` makes (4,200 episodes with act-break chapters; move them out of `/root/library/tv` and clean the library after).
  Holidays and specials: `specials_check.py` (Windows: date rules 2026-2030, hours, calendar.json); in the rig `specials_rig.py case NAME [TODAY]` writes a test calendar.json for `lineup-specials.json`, `aired` empties the undo logs ("a year later"), `show [HOURS] [--none=CH_ID]` lists the plan on the `specials_today` clock and checks it (only the special in its hours, no programme across its edges, only `event:` bookmarks moved, its shows on no other channel). `horizon_hours` takes 6, 12 or 24 only. `hol_cases.sh ZIP` (Git Bash) installs a build and runs every case one after another (Thanksgiving and a year later, New Year's Eve, Christmas, holiday episodes, June with reruns), each from a fresh lineup; outputs in `G:/CableBox42/rig/hol_case_*.txt`. No calendar.json must plan exactly like dev: `ab.sh save`, `ab.sh run dev DEVZIP`, `ab.sh run hol ZIP`, `ab.sh diff dev hol` (0 entries differ). `house_check.py` skips a special's promo (`sp`) in its cross-promo check.
  Wait for me: `wait_check.py` (offline, any Python: days of airings on a made-up clock, the real scheduler and `wait_tick`);
  rig: `waits` makes two shows of 3-minute episodes, `lineup-wait.json` with `shorts_mode=1`, `wait_rig.py watch CH SHARE`
  watches a share of the next airing in real time and checks every later airing, `wait_rig.py db FILE` Kodi's play counts.
  Between shows: `between_check.py [FROM-TO]` (offline, any Python: named cases, then random lineups in both modes against the
  rules; run seed ranges side by side), `between_ab.py OLD_ZIP [FROM-TO]` (offline: the same random lineups by both builds, Off and
  clocked, entry by entry, fresh and after a refresh or a change), `G:/CableBox42/rig/between/real.py OLD_ZIP NEW_ZIP` (in the rig, its Kodi not used: the rig's library
  from a cached copy, 11 lineups before / after and the pins at 20:00, 21:00 and 22:00 in both modes).
  Logins and keys: `mask_check.py` (Windows: the table of paths, names taken from paths, every screen that shows one, and
  the *What's on this channel* count); `secrets_rig.py run` (rig, about a minute: a .strm with a key, a WebDAV folder, missing
  files with logins; puts the lineup back; lists Kodi's own lines apart). A new row with a path: add it to `mask_check.py`.
  `shadow_check.py` (Windows or rig) fails on a function whose local variable hides a module it
  uses (the retro14 guide bug: `promos = []` in `fill_guide`).
- **Fresh start without rebuilding:** `reset-profile` wipes only the Kodi profile and
  the test library (Kodi stays), then makes and scans a new library; install again.
- **Snapshots:** `baseline.tar` is the clean rig (library, commercials, no CableBox).
  `ensure` restores the newest snapshot if the distro is missing or broken.
- **Snapshot / restore** (an export stops the distro first):
  `bash .claude/kodi21-test-vm.sh snapshot NAME` and
  `bash .claude/kodi21-test-vm.sh restore NAME.tar`, or by hand:
  `wsl --terminate CableBoxRig`, then
  `wsl --export CableBoxRig G:\CableBox42\rig\snapshots\NAME.tar`; restore with
  `wsl --unregister CableBoxRig`, then
  `wsl --import CableBoxRig C:\Users\mrdav\AppData\Local\wsl\CableBoxRig G:\CableBox42\rig\snapshots\NAME.tar`.
  (`wsl --manage CableBoxRig --move DIR` moves its disk; `wsl --shutdown` first.)
- Why it works under WSL: Xvfb, PulseAudio and Kodi start with `setsid nohup`; WSLg's
  `PULSE_SERVER` and its read-only `/tmp/.X11-unix` are put aside; ALSA goes to Pulse.
  On a plain Linux cloud VM the same script uses a chroot (`setup` builds it there).

## Release checklist

1. Bump `version` in `addon.xml`; put the release notes at the top of `<news>`
   (≤1500 chars total) and of `changelog.txt`.
2. Update README/HOWTO if behaviour or menus changed.
3. Build the zip from a clean tree, top folder `script.cablebox42/`, excluding
   dot-folders, caches and `tools/` (the retro-ad art scripts):
   `zip -qr -X script.cablebox42-X.Y.Z.zip script.cablebox42 -x "*/.*" "*/__pycache__/*" "*.pyc" "script.cablebox42/tools/*"`
4. Run `kodi-addon-checker --branch omega` on the unzipped build (`kodi21-test-vm.sh check ZIP`):
   0 problems; the only warning allowed is the forum link's 403 (see Test rig).
5. Install the zip in Kodi 21 and smoke-test (TV on, flip channels, turn off).
6. Branch `release/X.Y.Z` → pull request → the maintainer merges.
7. GitHub release `vX.Y.Z` on `main` with the zip attached: **the maintainer creates
   releases** (sessions may not be allowed to).
8. Kodi repository: one commit titled `[script.cablebox42] X.Y.Z` that replaces the
   `script.cablebox42/` folder, on a branch of the fork `SeadogMcGrog/repo-scripts`
   based on `xbmc/repo-scripts` **omega**; the maintainer opens the PR to `omega`.
   Kodi asks for at most one or two updates a month.

## Open items (as of 2026-11-08)

- **Music channels** (`briefs/music-channels.md`, merged into `dev` in 5eeba9b): built and checked
  offline, on Windows and in the rig. The Step 0 test harness was removed before 1.2.0
  (`briefs/pre-release-cleanup.md`). Still to do on the
  N2: Step 0 (`briefs/music-channels-n2-test.md`: blackouts video <-> music with refresh "On start/stop",
  output reopen on 44.1/48/96 kHz changes, screensaver, gapless) - record it above and switch on
  `music.RATE_GROUPS` if rates reopen the output; then two hours on a music channel and ten flips.

- **Boombox (music videos)** (`briefs/boombox-wizard.md`, on `dev`): the N2 Step 1 switch test (23.976 ->
  29.97 -> 25 video -> episode in a plain Kodi playlist: blackout length, receiver dropouts on stereo <-> 5.1
  and PCM <-> AC-3; two same-rate videos back to back: no blackout) is still to do - record it under
  *Hard-won lessons*. Then on the N2: wizard scan time with 200+ videos, first background measuring without
  stutter, an hour of Boombox (switches only at block boundaries, caption smooth at 1080p).
- **Schedule promos** (on by default since 1.2.0~defaults1, with house ads mixed into commercial breaks;
  N2 sheet: `briefs/promo-audio-n2-test.md`): the N2 Step 1
  test (video, then theme.mp3, then video, with AC3 passthrough and refresh rate
  'On start/stop') is still to be done. Record the result under *Hard-won lessons*.
  If the audio-only item blacks out or drops audio, the fallback is a *Music in promos
  and ads* default of None (silent): ask the maintainer before choosing it. Themes play at their own level (see *Never change Kodi's volume*); if
  they are much louder than episodes on the N2, that is a content issue, not a volume
  setting to touch.
- Kodi pull request `xbmc/repo-scripts#2995` (fork branch `script.cablebox42-1.2.0`, clone in
  `G:\CableBox42\kodi-pr\repo`) was updated to **1.2.2** on 10 Dec 2026 (force-push, with the maintainer's
  yes); upstream omega still has 1.1.1. A later update replaces it the same way: ask first.
- GitHub release v1.2.2: the maintainer creates it (zip: `test-builds\script.cablebox42-1.2.2.zip`).
- Atmos (TrueHD/E-AC-3) passthrough not yet tested with channel flipping.
- Ideas parked: Channel manager row hints; one-time README.txt in the stations root;
  matching improvements (auto-placed leftovers scored as weak, studio "contains" below
  network, "(US)" network suffixes, balancing limit, tie-breaks, duplicate titles,
  separating automatic hides from the user's); music-video channels.
