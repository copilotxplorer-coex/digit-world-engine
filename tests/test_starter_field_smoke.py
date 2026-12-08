# tests/test_starter_field_smoke.py

import json
import tempfile

from digit_world.core import World


def create_world():
    tmp = tempfile.NamedTemporaryFile(
        suffix=".sqlite3",
        delete=False,
    )
    tmp.close()

    world = World(tmp.name)

    world.db.execute(
        """
        INSERT INTO players(
            id,
            name,
            token,
            x,
            y,
            bag
        )
        VALUES(?,?,?,?,?,?)
        """,
        (
            "p1",
            "tester",
            "token1",
            -8.0,
            -6.0,
            "{}",
        ),
    )

    world.db.execute(
        """
        INSERT INTO sessions(
            owner,
            online,
            last_seen,
            logout_requested
        )
        VALUES(?,?,?,?)
        """,
        (
            "p1",
            1,
            world.clock(),
            0,
        ),
    )

    # สำคัญ: สร้าง actor + vitals
    world._ensure_actor("p1")

    world.db.commit()

    return world


def test_harvest_cancelled_when_combat_starts():
    world = create_world()

    player = world._p("p1")

    result = world._start_harvest(
        player,
        "starter-stone-01",
    )

    assert result is not None

    world.db.execute(
        """
        INSERT INTO combats(
            id,
            a,
            b,
            started,
            done
        )
        VALUES(?,?,?,?,0)
        """,
        (
            "combat1",
            "p1",
            "enemy",
            world.clock(),
        ),
    )

    world.db.commit()

    world._tick_resources(world.clock())

    rows = world.db.execute(
        """
        SELECT *
        FROM jobs
        WHERE kind='harvest'
          AND done=0
        """
    ).fetchall()

    assert len(rows) == 0


def test_depleted_state_persisted():
    world = create_world()

    now = world.clock()

    world.db.execute(
        """
        UPDATE resource_nodes
        SET depleted_until=?
        WHERE id=?
        """,
        (
            now + 60,
            "starter-stone-01",
        ),
    )

    world.db.commit()

    row = world.db.execute(
        """
        SELECT depleted_until
        FROM resource_nodes
        WHERE id=?
        """,
        (
            "starter-stone-01",
        ),
    ).fetchone()

    assert row is not None
    assert row["depleted_until"] > now


def test_full_bag_creates_ground_drop():
    world = create_world()

    world.db.execute(
        """
        UPDATE players
        SET bag=?
        WHERE id='p1'
        """,
        (
            json.dumps(
                {
                    "stone": 20
                }
            ),
        ),
    )

    world.db.commit()

    player = world._p("p1")

    result = world._start_harvest(
        player,
        "starter-stone-01",
    )

    assert result is not None

    world.db.execute(
        """
        UPDATE jobs
        SET ready=0
        WHERE id=?
        """,
        (
            result["job_id"],
        ),
    )

    world.db.commit()

    world._tick_resources(world.clock())

    drops = world.db.execute(
        """
        SELECT *
        FROM drops
        """
    ).fetchall()

    assert len(drops) > 0


def test_pickup_by_drop_id():
    world = create_world()

    world.db.execute(
        """
        INSERT INTO drops(
            id,
            item,
            qty,
            x,
            y,
            map_id
        )
        VALUES(
            'drop1',
            'stone',
            2,
            -8.0,
            -6.0,
            (SELECT map_id FROM players WHERE id='p1')
        )
        """
    )

    world.db.commit()

    player = world._p("p1")

    world._act(
        player,
        "pickup",
        {
            "drop_id": "drop1"
        },
    )

    row = world.db.execute(
        """
        SELECT *
        FROM drops
        WHERE id='drop1'
        """
    ).fetchone()

    assert row is None


def test_look_exposes_actor_state_and_facing():
    world = create_world()

    world.db.execute(
        """
        UPDATE actors
        SET state=?,
            facing=?
        WHERE owner=?
        """,
        (
            "moving",
            1.5707963267948966,
            "p1",
        ),
    )
    world.db.commit()

    player = world._p("p1")
    result = world._act(
        player,
        "look",
        {},
    )

    visible_player = next(
        item
        for item in result["players"]
        if item["id"] == "p1"
    )

    assert visible_player["state"] == "moving"
    assert visible_player["facing"] == 1.5707963267948966


def test_me_exposes_appearance_id():
    world = create_world()
    player = world._p("p1")
    result = world._act(player, "me", {})
    assert result["appearance_id"] == "default_humanoid"


def test_look_exposes_appearance_id():
    world = create_world()
    player = world._p("p1")
    result = world._act(player, "look", {})
    visible_player = next(
        item
        for item in result["players"]
        if item["id"] == "p1"
    )
    assert visible_player["appearance_id"] == "default_humanoid"
