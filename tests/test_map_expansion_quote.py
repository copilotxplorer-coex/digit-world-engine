from digit_world.core import World


EXPANSION_COST = 100
RULESET_VERSION = "map_expansion_v1"


def confirmed_player(world, name):
    pending = world.execute(
        "",
        "key_register",
        {"name": name, "ack_key_loss": True},
    )
    return world.execute(
        pending["token"],
        "key_confirm",
        {"key": pending["login_key"], "ack_saved": True},
    )


def set_position_and_soul(world, player_id, x, y, soul):
    world.db.execute(
        "UPDATE players SET x=?,y=?,soul=? WHERE id=?",
        (x, y, soul, player_id),
    )
    world.db.commit()


def insert_destination_map(world, map_id, world_x, world_y):
    world.db.execute(
        "INSERT INTO maps("
        "map_id,world_x,world_y,template_id,map_seed,visual_seed,"
        "generation_version,asset_set_id,width,height,status,"
        "spawn_enabled,created_at"
        ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            map_id,
            world_x,
            world_y,
            "starter_field_v1",
            "quote-map-seed-" + map_id,
            "quote-visual-seed-" + map_id,
            1,
            "starter_field_v1",
            512,
            512,
            "READY",
            1,
            world.clock(),
        ),
    )
    world.db.commit()


def test_undiscovered_destination_includes_read_only_expansion_quote():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionQuoteReady")
        set_position_and_soul(world, confirmed["player_id"], 248.0, 0.0, 150)
        result = world.execute(confirmed["token"], "me", {})
        destination = result["warp_proximity"]["warp"]["destination"]
        assert destination["expansion_quote"] == {
            "cost": EXPANSION_COST,
            "currency": "digitsoul",
            "ruleset_version": RULESET_VERSION,
            "world_x": 1,
            "world_y": 0,
            "balance": 150,
            "affordable": True,
        }
        assert world._p(confirmed["player_id"])["soul"] == 150
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == 1
    finally:
        world.close()


def test_expansion_quote_reports_insufficient_balance_without_charging():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionQuoteLowBalance")
        set_position_and_soul(world, confirmed["player_id"], 0.0, 248.0, 99)
        result = world.execute(confirmed["token"], "me", {})
        quote = result["warp_proximity"]["warp"]["destination"]["expansion_quote"]
        assert quote["cost"] == EXPANSION_COST
        assert quote["balance"] == 99
        assert quote["affordable"] is False
        assert world._p(confirmed["player_id"])["soul"] == 99
    finally:
        world.close()


def test_expansion_quote_is_affordable_at_exact_cost():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionQuoteExactBalance")
        set_position_and_soul(world, confirmed["player_id"], 0.0, -248.0, 100)
        result = world.execute(confirmed["token"], "me", {})
        quote = result["warp_proximity"]["warp"]["destination"]["expansion_quote"]
        assert quote["balance"] == 100
        assert quote["affordable"] is True
        assert world._p(confirmed["player_id"])["soul"] == 100
    finally:
        world.close()


def test_existing_destination_has_no_expansion_quote():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionQuoteExisting")
        insert_destination_map(world, "87654321", 0, 1)
        set_position_and_soul(world, confirmed["player_id"], 0.0, 248.0, 150)
        result = world.execute(confirmed["token"], "me", {})
        destination = result["warp_proximity"]["warp"]["destination"]
        assert destination["state"] == "existing"
        assert "expansion_quote" not in destination
        assert world._p(confirmed["player_id"])["soul"] == 150
    finally:
        world.close()


def test_outside_warp_radius_has_no_expansion_quote():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionQuoteOutside")
        set_position_and_soul(world, confirmed["player_id"], 0.0, 0.0, 150)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"] == {
            "in_range": False,
            "warp": None,
        }
        assert world._p(confirmed["player_id"])["soul"] == 150
    finally:
        world.close()


def test_expansion_quote_is_deterministic_across_refreshes():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionQuoteDeterministic")
        set_position_and_soul(world, confirmed["player_id"], -248.0, 0.0, 125)
        first = world.execute(confirmed["token"], "me", {})
        second = world.execute(confirmed["token"], "me", {})
        first_quote = first["warp_proximity"]["warp"]["destination"]["expansion_quote"]
        second_quote = second["warp_proximity"]["warp"]["destination"]["expansion_quote"]
        assert first_quote == second_quote
        assert first_quote["world_x"] == -1
        assert first_quote["world_y"] == 0
        assert world._p(confirmed["player_id"])["soul"] == 125
    finally:
        world.close()
