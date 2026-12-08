import pytest

import digit_world.core as core_module
from digit_world.core import World


class ApprovedRuntime:
    def __init__(self, new_x, new_y):
        self.new_x = new_x
        self.new_y = new_y
        self.calls = []

    def move(self, player_id, x, y, dx, dy):
        self.calls.append({
            "player_id": player_id,
            "x": x,
            "y": y,
            "dx": dx,
            "dy": dy,
        })
        return {
            "approved": True,
            "new_x": self.new_x,
            "new_y": self.new_y,
        }


def confirmed_player(world, name):
    pending = world.execute(
        "",
        "key_register",
        {"name": name, "ack_key_loss": True},
    )
    confirmed = world.execute(
        pending["token"],
        "key_confirm",
        {"key": pending["login_key"], "ack_saved": True},
    )
    return confirmed


def set_position(world, player_id, x, y):
    world.db.execute(
        "UPDATE players SET x=?,y=? WHERE id=?",
        (x, y, player_id),
    )
    world.db.execute(
        "UPDATE actors SET move_after=0,state='idle',until_at=0 WHERE owner=?",
        (player_id,),
    )
    world.db.commit()


def player_state(world, player_id):
    player = world.db.execute(
        "SELECT x,y FROM players WHERE id=?",
        (player_id,),
    ).fetchone()
    actor = world.db.execute(
        "SELECT move_after,state,until_at FROM actors WHERE owner=?",
        (player_id,),
    ).fetchone()
    return tuple(player), tuple(actor)


def test_runtime_move_accepts_position_just_inside_positive_bounds():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MoveInsidePositive")
        set_position(world, confirmed["player_id"], 255.0, 0.0)
        world.runtime = ApprovedRuntime(255.99, 0.0)
        player = world._p(confirmed["player_id"])
        result = world._act(player, "move", {"dx": 0.99, "dy": 0.0})
        assert result == {"x": 255.99, "y": 0.0}
    finally:
        world.close()


@pytest.mark.parametrize(
    "start_x,start_y,new_x,new_y,dx,dy",
    [
        (255.0, 0.0, 256.0, 0.0, 1.0, 0.0),
        (-255.0, 0.0, -256.0, 0.0, -1.0, 0.0),
        (0.0, 255.0, 0.0, 256.0, 0.0, 1.0),
        (0.0, -255.0, 0.0, -256.0, 0.0, -1.0),
    ],
)
def test_runtime_move_rejects_authoritative_position_on_map_boundary(
    start_x,
    start_y,
    new_x,
    new_y,
    dx,
    dy,
):
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MoveBoundary" + str(abs(new_x)) + str(abs(new_y)))
        set_position(world, confirmed["player_id"], start_x, start_y)
        world.runtime = ApprovedRuntime(new_x, new_y)
        before = player_state(world, confirmed["player_id"])
        player = world._p(confirmed["player_id"])

        with pytest.raises(ValueError, match="Movement outside Map bounds"):
            world._act(player, "move", {"dx": dx, "dy": dy})

        assert player_state(world, confirmed["player_id"]) == before
    finally:
        world.close()


def test_runtime_move_rejects_non_finite_authoritative_position():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MoveRuntimeNonFinite")
        set_position(world, confirmed["player_id"], 0.0, 0.0)
        world.runtime = ApprovedRuntime(float("nan"), 0.0)
        before = player_state(world, confirmed["player_id"])
        player = world._p(confirmed["player_id"])

        with pytest.raises(ValueError, match="Runtime returned invalid move position"):
            world._act(player, "move", {"dx": 1.0, "dy": 0.0})

        assert player_state(world, confirmed["player_id"]) == before
    finally:
        world.close()


def test_local_move_path_enforces_same_centered_bounds(monkeypatch):
    monkeypatch.setattr(core_module, "USE_REGION_RUNTIME", False)
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MoveLocalBounds")
        set_position(world, confirmed["player_id"], 255.0, 0.0)
        before = player_state(world, confirmed["player_id"])
        player = world._p(confirmed["player_id"])

        with pytest.raises(ValueError, match="Movement outside Map bounds"):
            world._act(player, "move", {"dx": 1.0, "dy": 0.0})

        assert player_state(world, confirmed["player_id"]) == before
    finally:
        world.close()


def test_bounds_are_derived_from_current_map_dimensions():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MoveMapDimensions")
        player = world._p(confirmed["player_id"])
        world.db.execute(
            "UPDATE maps SET width=512,height=512 WHERE map_id=?",
            (player["map_id"],),
        )
        set_position(world, confirmed["player_id"], 255.0, 0.0)
        world.runtime = ApprovedRuntime(256.0, 0.0)

        with pytest.raises(ValueError, match="Movement outside Map bounds"):
            world._act(world._p(confirmed["player_id"]), "move", {"dx": 1.0, "dy": 0.0})
    finally:
        world.close()
