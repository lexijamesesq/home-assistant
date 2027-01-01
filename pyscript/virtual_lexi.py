"""Virtual Lexi — behavioral presence simulation.

Home Assistant owns the clock. A saved recipe regenerates the same list of
absolute-time events, with a restored cursor pointing to the next one. After
an interruption, reconcile the current activity and arm the next future event.

Virtual sleep and theater flags drive the existing room scripts. Direct actions
cover the downstairs shutoff, the bathroom and lights out.
"""

import random
import json
import datetime as dt

DTFMT = "%Y-%m-%d %H:%M:%S"
RECIPE = "input_text.virtual_plan_recipe"

ACTIVE = "input_boolean.virtual_lexi"
SLEEP = "input_boolean.virtual_sleep"
VHT = "input_boolean.virtual_home_theater"
VHTP = "input_boolean.virtual_home_theater_playing"
NEXT_DT = "input_datetime.virtual_next_event_time"
CURSOR = "counter.virtual_event_cursor"

GROUP_DOWNSTAIRS = "group.downstairs_inside_lights"
BATHROOM_OFF = ["light.bathroom", "light.bathroom_wc_dimmer"]
BEDROOM_OFF = ["light.bedroom"] + BATHROOM_OFF
# Re-asserted (after flags cleared) when the sim is interrupted, so a returning
# resident/guest walks into a correctly-lit house (red-team C3).
BASE_SCRIPTS = [
    "script.lighting_kitchen",
    "script.lighting_living_room",
    "script.lighting_living_room_tv",
    "script.lighting_rec_room_canvas",
    "script.lighting_den",
    "script.lighting_den_cabinets",
    "script.lighting_bedroom",
    "script.lighting_patio",
    "script.lighting_patio_string_lights",
]


# ----------------------------------------------------------------------------
# Generator (pure) — intent sequencer + pause/bail expanders
# ----------------------------------------------------------------------------
def _ev(t, sc, desc):
    return {"t": t.strftime(DTFMT), "sc": sc, "desc": desc}


def _draw_bedtime(start, rng):
    base = dt.datetime.combine(start.date(), dt.time(0, 0))
    if rng.random() < 0.6:
        mins = rng.uniform(20 * 60 + 15, 21 * 60 + 15)  # early 8:15-9:15
    else:
        mins = rng.uniform(22 * 60, 24 * 60)  # late 10:00-midnight
    bt = base + dt.timedelta(minutes=mins)
    if bt <= start + dt.timedelta(minutes=20):  # late start -> short evening
        bt = start + dt.timedelta(minutes=rng.uniform(20, 40))
    return bt


def _draw_wake(night_date, rng):
    # `night_date` is the date the evening began; wake is the FOLLOWING morning.
    # Anchoring to the night (not the plan start) keeps the evening path byte-identical
    # (an evening start and its night share a date) while giving a correct same-morning
    # wake for a pre-dawn "straight to bed" plan, whose night began the previous day.
    # Fri/Sat night -> weekend (later) morning; else weekday early.
    if night_date.weekday() in (4, 5):
        mins = rng.uniform(6 * 60 + 30, 8 * 60 + 30)
    else:
        mins = rng.uniform(5 * 60 + 15, 5 * 60 + 40)
    morning = dt.datetime.combine(night_date + dt.timedelta(days=1), dt.time(0, 0))
    return morning + dt.timedelta(minutes=mins)


def _split(total, k, rng):
    if k <= 1:
        return [total]
    cuts = sorted([rng.uniform(0, 1) for _ in range(k - 1)])
    pts = [0.0] + cuts + [1.0]
    return [max(1.0, (pts[i + 1] - pts[i]) * total) for i in range(k)]


def _expand_watch(events, cursor, bedtime, rng):
    deadline = bedtime - dt.timedelta(minutes=15)
    is_movie = rng.random() < 0.5
    label = "movie" if is_movie else "show"
    total = rng.uniform(90, 150) if is_movie else rng.uniform(20, 45)
    if rng.random() < 0.35:  # bail: abandons partway -> den
        total *= rng.uniform(0.3, 0.7)
        end_desc = "Bored — head up to the den"
    else:
        end_desc = label.capitalize() + " ended — TV off"
    events.append(_ev(cursor, "tv_browsing", "Turn on TV, browse for a " + label))
    cursor += dt.timedelta(minutes=rng.uniform(2, 10))
    if cursor >= deadline:
        cursor = deadline
        events.append(_ev(cursor, "tv_off", "Nothing on — TV off"))
        return cursor
    npause = rng.randint(0, 3) if is_movie else rng.randint(0, 2)  # pauses: return
    for i, ch in enumerate(_split(total, npause + 1, rng)):
        events.append(
            _ev(cursor, "tv_playing", "Watching the " + label if i == 0 else "Resume")
        )
        cursor += dt.timedelta(minutes=ch)
        if cursor >= deadline:
            cursor = deadline
            break
        events.append(_ev(cursor, "tv_browsing", "Pause — phone / kitchen"))
        cursor += dt.timedelta(minutes=rng.uniform(1, 5))
        if cursor >= deadline:
            cursor = deadline
            break
    events.append(_ev(cursor, "tv_off", end_desc))
    return cursor


def _expand_den(events, cursor, bedtime, rng):
    # Den/computer: she's upstairs, TV already off, den lit all evening -> no
    # externally-visible change. Pure time advance (the oscillation gap).
    cursor += dt.timedelta(minutes=rng.uniform(20, 90))
    cap = bedtime - dt.timedelta(minutes=15)
    return cursor if cursor < cap else cap


def _expand_bed(events, bedtime, rng):
    events.append(
        _ev(bedtime, "goodnight_downstairs", "Head to bed — turn off downstairs lights")
    )
    t = bedtime + dt.timedelta(minutes=rng.uniform(2.5, 3.5))  # walk upstairs (~3 min)
    events.append(
        _ev(t, "sleep_mode", "Reach bedroom — sleep mode (bedroom warms, bathroom on)")
    )
    early = (bedtime.hour * 60 + bedtime.minute) < (21 * 60 + 15)
    lag = rng.uniform(45, 90) if early else rng.uniform(15, 30)  # inverse to bedtime
    t2 = t + dt.timedelta(minutes=lag)
    events.append(_ev(t2, "lights_out", "Crawl into bed — lights out"))
    return t2


def _normalize(events):
    """Enforce >=45s spacing by nudging later events forward (the deadline
    clamps in _expand_watch can otherwise produce sub-minute gaps). The 15-min
    pre-bedtime margin absorbs the seconds of drift."""
    out = []
    prev = None
    for e in events:
        t = dt.datetime.strptime(e["t"], DTFMT)
        if prev is not None and (t - prev).total_seconds() < 45:
            t = prev + dt.timedelta(seconds=45)
            e = {"t": t.strftime(DTFMT), "sc": e["sc"], "desc": e["desc"]}
        out.append(e)
        prev = t
    return out


def generate_plan(start, rng):
    # Pre-dawn start: the calling automation (virtual_lexi_start) gates the sim to
    # Sunset/Night mode, so start.hour < 12 means we are in the pre-dawn tail of the
    # night (00:00 -> night_ends), never midday. Lexi "arrived" late -> declare bed with
    # no evening ceremony, so virtual_sleep is set before the Night->Morning dawn
    # transition re-lights an empty house. Reuses _expand_bed (emits goodnight_downstairs
    # + sleep_mode + lights_out, satisfying _valid); wake anchors to the night that began
    # the previous evening.
    if start.hour < 12:
        events = []
        bedtime = start + dt.timedelta(minutes=rng.uniform(0, 1))
        _expand_bed(events, bedtime, rng)
        events.append(
            _ev(
                _draw_wake((start - dt.timedelta(days=1)).date(), rng),
                "wake",
                "Wake up",
            )
        )
        return _normalize(events)
    events = []
    bedtime = _draw_bedtime(start, rng)
    cursor = start + dt.timedelta(minutes=rng.uniform(3, 12))  # settle in
    activity = "watch" if rng.random() < 0.7 else "den"
    guard = 0
    while cursor < bedtime - dt.timedelta(minutes=20) and guard < 12:
        if activity == "watch":
            cursor = _expand_watch(events, cursor, bedtime, rng)
            activity = "den"
        else:
            cursor = _expand_den(events, cursor, bedtime, rng)
            activity = "watch"
        guard += 1
    _expand_bed(events, bedtime, rng)
    events.append(_ev(_draw_wake(start.date(), rng), "wake", "Wake up"))
    return _normalize(events)


def _valid(events):
    scs = [e["sc"] for e in events]
    if not all([x in scs for x in ("goodnight_downstairs", "lights_out", "wake")]):
        return False
    times = [dt.datetime.strptime(e["t"], DTFMT) for e in events]
    for i in range(1, len(times)):
        if (times[i] - times[i - 1]).total_seconds() < 30:
            return False
    return True


def _remap(events, start, time_scale):
    """Compress absolute times (anchored at start) for accelerated testing.
    Anchored at start (not now) so regeneration from the recipe reproduces it."""
    if time_scale == 1.0:
        return events
    out = []
    for e in events:
        orig = dt.datetime.strptime(e["t"], DTFMT)
        new = start + dt.timedelta(seconds=(orig - start).total_seconds() / time_scale)
        out.append({"t": new.strftime(DTFMT), "sc": e["sc"], "desc": e["desc"]})
    return out


# ----------------------------------------------------------------------------
# Persistence — a tiny reproducible recipe (seed + start + scale), NOT the plan.
# pyscript has no file I/O; regenerating from the recipe is deterministic and
# survives reboot via the durable input_text + counter + input_datetime.
# ----------------------------------------------------------------------------
def _current_events(recipe):
    r = json.loads(recipe)
    if not isinstance(r["seed"], int) or not isinstance(r["shadow"], bool):
        raise ValueError("invalid simulation recipe")
    if not isinstance(r["scale"], (int, float)) or r["scale"] <= 0:
        raise ValueError("invalid simulation scale")
    start = dt.datetime.strptime(r["start"], DTFMT)
    events = _remap(generate_plan(start, random.Random(r["seed"])), start, r["scale"])
    return events, r["shadow"]


# ----------------------------------------------------------------------------
# Occupant-state vocabulary (nudges the existing lighting system reacts to;
# goodnight + lights_out are Lexi's own direct controls)
# ----------------------------------------------------------------------------
def _apply(sc):
    if sc == "tv_browsing":
        input_boolean.turn_on(entity_id=VHT)
        input_boolean.turn_off(entity_id=VHTP)
    elif sc == "tv_playing":
        input_boolean.turn_on(entity_id=VHT)
        input_boolean.turn_on(entity_id=VHTP)
    elif sc == "tv_off":
        input_boolean.turn_off(entity_id=VHT)
        input_boolean.turn_off(entity_id=VHTP)
    elif sc == "goodnight_downstairs":
        light.turn_off(entity_id=GROUP_DOWNSTAIRS)
    elif sc == "sleep_mode":
        # Set virtual_sleep — the EXISTING core sleep automations react (same as for
        # real mode_sleep, now augmented to also fire on virtual_sleep): 'Bedroom
        # Lights at Night - Sleep Mode On' warms the bedroom instantly; 'Sleep Mode
        # Started - Turn Off Lights' clears den/den_cabinets/patio after 2 min. Only
        # the bathroom needs explicit handling — Zooz-remote, no sleep automation covers it (P5).
        input_boolean.turn_on(entity_id=SLEEP)
        light.turn_on(entity_id="light.bathroom")
    elif sc == "lights_out":
        for ent in BEDROOM_OFF:
            light.turn_off(entity_id=ent)
    elif sc == "wake":
        input_boolean.turn_off(entity_id=SLEEP)
    else:
        log.warning("virtual_lexi: unknown state_change %s", sc)


def _arm(tstr):
    target = dt.datetime.strptime(tstr, DTFMT)
    floor = dt.datetime.now() + dt.timedelta(seconds=2)
    if target < floor:
        target = floor
    input_datetime.set_datetime(entity_id=NEXT_DT, datetime=target.strftime(DTFMT))


def _eligible():
    # The HA automations also check these. A stop can land between service calls.
    return (
        state.get(ACTIVE) == "on"
        and state.get("group.residents") == "not_home"
        and state.get("input_boolean.mode_guest") == "off"
    )


def _set_flag(entity, enabled):
    if not _eligible() or state.get(entity) == ("on" if enabled else "off"):
        return
    if enabled:
        input_boolean.turn_on(entity_id=entity, blocking=True)
    else:
        input_boolean.turn_off(entity_id=entity, blocking=True)


def _reconcile(missed):
    """Publish the current activity once. Keep only direct effects still in force."""
    phase = missed[-1]
    if phase == "goodnight_downstairs":
        # Clearing theater now would relight downstairs. The next sleep step
        # retires any restored theater flags under the sleep lighting policy.
        light.turn_off(entity_id=GROUP_DOWNSTAIRS)
        return

    was_asleep = state.get(SLEEP) == "on"
    asleep = phase in ("sleep_mode", "lights_out")
    if asleep:
        # Suppress pause lighting before releasing the old theater state.
        _set_flag(SLEEP, True)
    if phase == "tv_browsing":
        _set_flag(VHT, True)
        _set_flag(VHTP, False)
    elif phase == "tv_playing":
        # Establish playback before enabling the theater's browsing lights.
        _set_flag(VHTP, True)
        _set_flag(VHT, True)
    elif _eligible() and (state.get(VHT) == "on" or state.get(VHTP) == "on"):
        input_boolean.turn_off(entity_id=[VHT, VHTP], blocking=True)
    if not _eligible():
        return

    if phase == "wake":
        # Only clean up the bathroom if we entered bedtime before going offline.
        if was_asleep and "lights_out" in missed:
            light.turn_off(entity_id=BATHROOM_OFF)
        _set_flag(SLEEP, False)
        return

    if asleep:
        light.turn_off(entity_id=GROUP_DOWNSTAIRS)
    if phase == "sleep_mode" and _eligible():
        light.turn_on(entity_id="light.bathroom")
    elif phase == "lights_out" and _eligible():
        light.turn_off(entity_id=BEDROOM_OFF)
        if was_asleep and _eligible():
            # Restoring an already-on sleep flag can lose the two-minute
            # shutdown. Downstairs is covered above. Refresh the remaining rooms.
            script.turn_on(
                entity_id=[
                    "script.lighting_den",
                    "script.lighting_den_cabinets",
                    "script.lighting_patio",
                    "script.lighting_patio_string_lights",
                ]
            )


def _advance(recovering):
    """Share one cursor between the HA clock and recovery, including a late tick."""
    task.unique("advance", kill_me=True)
    if not _eligible():
        return
    now = dt.datetime.now()
    try:
        if dt.datetime.strptime(state.get(NEXT_DT), DTFMT) > now:
            return
        try:
            recipe = state.get(RECIPE)
            position = state.get(CURSOR)
        except NameError:
            recipe = position = None
        missing = (None, "unknown", "unavailable")
        if recipe in missing or position in missing:
            log.warning(
                "virtual_lexi: plan helpers unavailable, retrying in one minute"
            )
            _arm((now + dt.timedelta(minutes=1)).strftime(DTFMT))
            return
        events, shadow = _current_events(recipe)
        cursor = int(position)
        if not 0 <= cursor <= len(events):
            raise ValueError("invalid simulation cursor")
    except (ValueError, TypeError, KeyError, NameError, OverflowError):
        log.error("virtual_lexi: invalid plan or clock, retiring active simulation")
        input_boolean.turn_off(entity_id=ACTIVE, blocking=True)
        input_boolean.turn_off(entity_id=[SLEEP, VHT, VHTP])
        return

    cutoff = now.strftime(DTFMT)
    end = cursor
    while end < len(events) and events[end]["t"] <= cutoff:
        end += 1
    if end == cursor:
        # An old callback can arrive after recovery armed a future event.
        if cursor >= len(events):
            input_boolean.turn_off(entity_id=ACTIVE)
        elif state.get(NEXT_DT) != events[cursor]["t"]:
            _arm(events[cursor]["t"])
        return

    phase = events[end - 1]["sc"]
    finishing_walk = phase == "sleep_mode" and (
        state.get(VHT) == "on" or state.get(VHTP) == "on"
    )
    if recovering or end > cursor + 1 or finishing_walk:
        missed = [e["sc"] for e in events[cursor:end]]
        log.info("virtual_lexi: reconciling %s events to %s", len(missed), phase)
        if not shadow:
            _reconcile(missed)
    else:
        event = events[cursor]
        log.info("virtual_lexi: [%s] %s", event["sc"], event["desc"])
        if not shadow:
            _apply(event["sc"])
    if not _eligible():
        return
    counter.set_value(entity_id=CURSOR, value=end, blocking=True)
    if not _eligible():
        return
    if end < len(events):
        _arm(events[end]["t"])
    else:
        input_boolean.turn_off(entity_id=ACTIVE)


# ----------------------------------------------------------------------------
# Services
# ----------------------------------------------------------------------------
@service
def virtual_lexi_start(time_scale=1.0, shadow=False):
    """Generate tonight's plan as a reproducible recipe and arm event 0."""
    input_boolean.turn_off(entity_id=SLEEP)  # defensive (stale flag)
    start = dt.datetime.now()
    scale = float(time_scale)
    seed = random.randint(1, 2000000000)
    base = None
    for _ in range(10):
        cand = generate_plan(start, random.Random(seed))
        if _valid(cand):
            base = cand
            break
        seed = random.randint(1, 2000000000)
    if base is None:
        log.warning("virtual_lexi: failed to generate a valid plan")
        return
    events = _remap(base, start, scale)
    input_text.set_value(
        entity_id=RECIPE,
        value=json.dumps(
            {
                "seed": seed,
                "start": start.strftime(DTFMT),
                "scale": scale,
                "shadow": bool(shadow),
            }
        ),
    )
    counter.reset(entity_id=CURSOR)
    input_boolean.turn_on(entity_id=ACTIVE)
    _arm(events[0]["t"])
    log.info(
        "virtual_lexi: plan (%d events, scale=%s, shadow=%s):\n%s",
        len(events),
        time_scale,
        shadow,
        "\n".join(
            ["  %s  %-22s %s" % (e["t"][11:16], e["sc"], e["desc"]) for e in events]
        ),
    )


@service
def virtual_lexi_fire_next():
    """Engine tick — invoked by automation.virtual_next_event."""
    _advance(False)


@service
def virtual_lexi_catchup():
    """Resume the current phase of a running plan after an interruption."""
    _advance(True)


@service
def virtual_lexi_stop():
    """Escape hatch — clear all virtual flags, neutralize the pending fire, and
    re-assert the full base lighting layer (red-team C3)."""
    input_boolean.turn_off(entity_id=ACTIVE)
    input_boolean.turn_off(entity_id=SLEEP)
    input_boolean.turn_off(entity_id=VHT)
    input_boolean.turn_off(entity_id=VHTP)
    past = (dt.datetime.now() - dt.timedelta(hours=1)).strftime(DTFMT)
    input_datetime.set_datetime(entity_id=NEXT_DT, datetime=past)
    task.sleep(0.3)  # let flags settle before relight
    for scr in BASE_SCRIPTS:
        script.turn_on(entity_id=scr)
    log.info("virtual_lexi: stopped — flags cleared, base lighting re-asserted")


@service
def virtual_lexi_test_action(action="tv_browsing"):
    """Integration testing — apply a single state_change."""
    log.info("virtual_lexi test: %s", action)
    _apply(action)


@time_trigger("startup", "shutdown")
def virtual_lexi_readiness(trigger_time=None):
    """Expose availability during this load only, without persisting new intent."""
    if trigger_time == "startup":
        task.sleep(0)
    ready = trigger_time == "startup" and all(
        [
            service.has_service("pyscript", f"virtual_lexi_{action}")
            for action in ("start", "fire_next", "catchup", "stop")
        ]
    )
    state.set("pyscript.virtual_lexi_ready", "on" if ready else "off")
