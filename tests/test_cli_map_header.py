from digit_world.tui_app import format_map_header


def test_map_header_uses_current_map_id_and_position():
    value = format_map_header(
        {
            "map_id": "58310427",
            "x": 47.63,
            "y": -6.19,
        }
    )
    assert value == "Map: 58310427\nX: 47.63    Y: -6.19"


def test_map_header_formats_coordinates_to_two_decimals():
    value = format_map_header(
        {
            "map_id": "87654321",
            "x": 1,
            "y": 2.3456,
        }
    )
    assert value == "Map: 87654321\nX: 1.00    Y: 2.35"


def test_map_header_has_logged_out_fallback():
    assert format_map_header(None) == "Map: --------\nX: --    Y: --"


def test_map_header_has_missing_map_fallback():
    value = format_map_header({"x": 4.0, "y": 5.0})
    assert value == "Map: --------\nX: 4.00    Y: 5.00"


def test_map_header_does_not_use_legacy_map_number():
    value = format_map_header({"map_id": "12345678", "x": 0.0, "y": 0.0})
    assert "Map: 001" not in value
    assert "Map: 12345678" in value
