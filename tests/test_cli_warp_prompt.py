from digit_world.tui_app import format_warp_prompt, warp_prompt_transition


def proximity(direction="north", distance=0.0, radius=3.0, enabled=True):
    return {
        "in_range": True,
        "warp": {
            "direction": direction,
            "distance": distance,
            "activation_radius": radius,
            "enabled": enabled,
        },
    }


def test_format_warp_prompt_displays_direction_distance_and_radius():
    value = format_warp_prompt(
        {"warp_proximity": proximity("north", 0.25, 3.0)}
    )
    assert value == "Warp North in range | distance 0.25 | radius 3.00"


def test_format_warp_prompt_returns_none_outside_radius():
    assert format_warp_prompt(
        {"warp_proximity": {"in_range": False, "warp": None}}
    ) is None


def test_format_warp_prompt_returns_none_for_disabled_warp():
    assert format_warp_prompt(
        {"warp_proximity": proximity("east", 0.0, 3.0, False)}
    ) is None


def test_format_warp_prompt_returns_none_without_contract():
    assert format_warp_prompt(None) is None
    assert format_warp_prompt({}) is None


def test_transition_emits_once_when_entering_warp_radius():
    prompt, active_key = warp_prompt_transition(
        None,
        {"warp_proximity": proximity("north", 0.5, 3.0)},
    )
    assert prompt == "Warp North in range | distance 0.50 | radius 3.00"
    assert active_key == "north"

    repeated_prompt, repeated_key = warp_prompt_transition(
        active_key,
        {"warp_proximity": proximity("north", 0.25, 3.0)},
    )
    assert repeated_prompt is None
    assert repeated_key == "north"


def test_transition_rearms_after_leaving_radius():
    prompt, active_key = warp_prompt_transition(
        "north",
        {"warp_proximity": {"in_range": False, "warp": None}},
    )
    assert prompt is None
    assert active_key is None

    prompt, active_key = warp_prompt_transition(
        active_key,
        {"warp_proximity": proximity("north", 1.0, 3.0)},
    )
    assert prompt == "Warp North in range | distance 1.00 | radius 3.00"
    assert active_key == "north"


def test_transition_emits_when_nearest_warp_changes():
    prompt, active_key = warp_prompt_transition(
        "north",
        {"warp_proximity": proximity("east", 0.75, 3.0)},
    )
    assert prompt == "Warp East in range | distance 0.75 | radius 3.00"
    assert active_key == "east"
