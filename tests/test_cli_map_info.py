from digit_world.tui_app import MenuScreen, format_map_info


SAMPLE_ME = {
    "map_id": "58310427",
    "map": {
        "world_x": 0,
        "world_y": 0,
        "template_id": "starter_field_v1",
        "asset_set_id": "starter_field_v1",
        "width": 512,
        "height": 512,
        "status": "READY",
        "spawn_enabled": True,
        "generation_version": 1,
        "warps": [
            {
                "direction": "north",
                "local_x": 0.0,
                "local_y": 248.0,
                "arrival_x": 0.0,
                "arrival_y": 232.0,
                "activation_radius": 3.0,
                "enabled": True,
            },
            {
                "direction": "east",
                "local_x": 248.0,
                "local_y": 0.0,
                "arrival_x": 232.0,
                "arrival_y": 0.0,
                "activation_radius": 3.0,
                "enabled": True,
            },
            {
                "direction": "south",
                "local_x": 0.0,
                "local_y": -248.0,
                "arrival_x": 0.0,
                "arrival_y": -232.0,
                "activation_radius": 3.0,
                "enabled": True,
            },
            {
                "direction": "west",
                "local_x": -248.0,
                "local_y": 0.0,
                "arrival_x": -232.0,
                "arrival_y": 0.0,
                "activation_radius": 3.0,
                "enabled": True,
            },
        ],
    },
}


def test_menu_contains_map_info_action():
    assert ("Map Info", "map_info") in MenuScreen.ITEMS


def test_format_map_info_displays_map_identity_and_metadata():
    lines = format_map_info(SAMPLE_ME)
    assert lines[:3] == [
        "Map 58310427 | World: 0,0 | Template: starter_field_v1",
        "Asset Set: starter_field_v1 | Generation: 1",
        "Size: 512x512 | Status: READY | Spawn: enabled",
    ]


def test_format_map_info_displays_warps_in_directional_order():
    lines = format_map_info(SAMPLE_ME)
    assert lines[3:] == [
        "Warp North | activation 0.00,248.00 | arrival 0.00,232.00 | radius 3.00 | enabled",
        "Warp East | activation 248.00,0.00 | arrival 232.00,0.00 | radius 3.00 | enabled",
        "Warp South | activation 0.00,-248.00 | arrival 0.00,-232.00 | radius 3.00 | enabled",
        "Warp West | activation -248.00,0.00 | arrival -232.00,0.00 | radius 3.00 | enabled",
    ]


def test_format_map_info_has_logged_out_fallback():
    assert format_map_info(None) == ["Map Info unavailable: login first"]


def test_format_map_info_has_missing_contract_fallback():
    assert format_map_info({"map_id": "58310427"}) == [
        "Map Info unavailable: current Map data is missing"
    ]


def test_format_map_info_reports_disabled_spawn_and_warp():
    me = {
        "map_id": SAMPLE_ME["map_id"],
        "map": dict(SAMPLE_ME["map"]),
    }
    me["map"]["spawn_enabled"] = False
    me["map"]["warps"] = [dict(SAMPLE_ME["map"]["warps"][0])]
    me["map"]["warps"][0]["enabled"] = False
    lines = format_map_info(me)
    assert "Spawn: disabled" in lines[2]
    assert lines[3].endswith("disabled")
