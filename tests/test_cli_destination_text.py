from digit_world.tui_app import format_warp_prompt, warp_prompt_transition


def proximity(destination, direction="north", distance=0.25, radius=3.0):
    return {
        "in_range": True,
        "warp": {
            "direction": direction,
            "distance": distance,
            "activation_radius": radius,
            "enabled": True,
            "destination": destination,
        },
    }


def test_warp_prompt_displays_existing_destination_map():
    value = format_warp_prompt(
        {
            "warp_proximity": proximity(
                {
                    "state": "existing",
                    "world_x": 0,
                    "world_y": 1,
                    "map_id": "87654321",
                    "template_id": "starter_field_v1",
                    "asset_set_id": "starter_field_v1",
                    "status": "READY",
                }
            )
        }
    )
    assert value == (
        "Warp North in range | distance 0.25 | radius 3.00\n"
        "Destination: Map 87654321 | World 0,1 | READY"
    )


def test_warp_prompt_displays_undiscovered_destination():
    value = format_warp_prompt(
        {
            "warp_proximity": proximity(
                {
                    "state": "undiscovered",
                    "world_x": 1,
                    "world_y": 0,
                    "map_id": None,
                },
                direction="east",
                distance=0.0,
            )
        }
    )
    assert value == (
        "Warp East in range | distance 0.00 | radius 3.00\n"
        "Destination: Undiscovered | World 1,0"
    )


def test_warp_prompt_keeps_legacy_output_when_destination_is_missing():
    value = format_warp_prompt(
        {
            "warp_proximity": {
                "in_range": True,
                "warp": {
                    "direction": "south",
                    "distance": 1.0,
                    "activation_radius": 3.0,
                    "enabled": True,
                },
            }
        }
    )
    assert value == "Warp South in range | distance 1.00 | radius 3.00"


def test_warp_prompt_hides_invalid_destination_payload():
    value = format_warp_prompt(
        {
            "warp_proximity": proximity(
                {
                    "state": "existing",
                    "world_x": 0,
                    "world_y": 1,
                    "map_id": None,
                }
            )
        }
    )
    assert value == "Warp North in range | distance 0.25 | radius 3.00"


def test_transition_does_not_repeat_prompt_when_destination_is_unchanged():
    me = {
        "warp_proximity": proximity(
            {
                "state": "undiscovered",
                "world_x": 0,
                "world_y": 1,
                "map_id": None,
            }
        )
    }
    prompt, active_key = warp_prompt_transition(None, me)
    assert "Destination: Undiscovered" in prompt
    repeated_prompt, repeated_key = warp_prompt_transition(active_key, me)
    assert repeated_prompt is None
    assert repeated_key == "north"


def test_destination_text_exposes_no_generation_seeds():
    value = format_warp_prompt(
        {
            "warp_proximity": proximity(
                {
                    "state": "existing",
                    "world_x": 0,
                    "world_y": 1,
                    "map_id": "87654321",
                    "template_id": "starter_field_v1",
                    "asset_set_id": "starter_field_v1",
                    "status": "READY",
                    "map_seed": "secret-map-seed",
                    "visual_seed": "secret-visual-seed",
                }
            )
        }
    )
    assert "secret-map-seed" not in value
    assert "secret-visual-seed" not in value
