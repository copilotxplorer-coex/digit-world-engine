from digit_world.tui_app import format_warp_prompt, warp_prompt_transition


def undiscovered_me(balance=150, affordable=True):
    return {
        "warp_proximity": {
            "in_range": True,
            "warp": {
                "direction": "east",
                "distance": 0.0,
                "activation_radius": 3.0,
                "enabled": True,
                "destination": {
                    "state": "undiscovered",
                    "world_x": 1,
                    "world_y": 0,
                    "map_id": None,
                    "expansion_quote": {
                        "cost": 100,
                        "currency": "digitsoul",
                        "ruleset_version": "map_expansion_v1",
                        "world_x": 1,
                        "world_y": 0,
                        "balance": balance,
                        "affordable": affordable,
                    },
                },
            },
        }
    }


def test_warp_prompt_displays_affordable_expansion_quote():
    value = format_warp_prompt(undiscovered_me(150, True))
    assert value == (
        "Warp East in range | distance 0.00 | radius 3.00\n"
        "Destination: Undiscovered | World 1,0\n"
        "Expansion Quote: 100 Digit Soul | Balance 150 | Affordable\n"
        "Ruleset: map_expansion_v1"
    )


def test_warp_prompt_displays_not_affordable_expansion_quote():
    value = format_warp_prompt(undiscovered_me(99, False))
    assert value == (
        "Warp East in range | distance 0.00 | radius 3.00\n"
        "Destination: Undiscovered | World 1,0\n"
        "Expansion Quote: 100 Digit Soul | Balance 99 | Not affordable\n"
        "Ruleset: map_expansion_v1"
    )


def test_warp_prompt_displays_affordable_at_exact_cost():
    value = format_warp_prompt(undiscovered_me(100, True))
    assert "Balance 100 | Affordable" in value


def test_existing_destination_displays_no_expansion_quote():
    me = {
        "warp_proximity": {
            "in_range": True,
            "warp": {
                "direction": "north",
                "distance": 0.25,
                "activation_radius": 3.0,
                "enabled": True,
                "destination": {
                    "state": "existing",
                    "world_x": 0,
                    "world_y": 1,
                    "map_id": "87654321",
                    "template_id": "starter_field_v1",
                    "asset_set_id": "starter_field_v1",
                    "status": "READY",
                },
            },
        }
    }
    value = format_warp_prompt(me)
    assert value == (
        "Warp North in range | distance 0.25 | radius 3.00\n"
        "Destination: Map 87654321 | World 0,1 | READY"
    )
    assert "Expansion Quote" not in value


def test_invalid_quote_payload_is_hidden():
    me = undiscovered_me(150, True)
    del me["warp_proximity"]["warp"]["destination"]["expansion_quote"]["ruleset_version"]
    value = format_warp_prompt(me)
    assert value == (
        "Warp East in range | distance 0.00 | radius 3.00\n"
        "Destination: Undiscovered | World 1,0"
    )


def test_transition_does_not_repeat_unchanged_quote():
    me = undiscovered_me(150, True)
    prompt, active_key = warp_prompt_transition(None, me)
    assert "Expansion Quote: 100 Digit Soul" in prompt
    repeated_prompt, repeated_key = warp_prompt_transition(active_key, me)
    assert repeated_prompt is None
    assert repeated_key == "east"


def test_expansion_quote_text_exposes_no_generation_seeds():
    me = undiscovered_me(150, True)
    quote = me["warp_proximity"]["warp"]["destination"]["expansion_quote"]
    quote["map_seed"] = "secret-map-seed"
    quote["visual_seed"] = "secret-visual-seed"
    value = format_warp_prompt(me)
    assert "secret-map-seed" not in value
    assert "secret-visual-seed" not in value
