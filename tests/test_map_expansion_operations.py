import sqlite3

import pytest

from digit_world.core import World
from digit_world.upgrade import copy_database


STATUSES = {
    "RECEIVED",
    "PENDING",
    "COMMITTED",
    "CANCELLED",
    "CONFLICT",
    "REJECTED",
}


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


def operation_args(operation_id="expand-op-001", direction="east"):
    return {
        "operation_id": operation_id,
        "direction": direction,
        "target_world_x": 1,
        "target_world_y": 0,
        "quoted_cost": 100,
        "ruleset_version": "map_expansion_v1",
    }


def create_operation(world, player_id, args=None):
    return world._create_map_expansion_operation(
        player_id,
        args or operation_args(),
    )


def create_v7_database(path):
    world = World(path)
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
    finally:
        world.close()
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA user_version=7")
        db.execute("DROP TABLE map_expansion_operations")
        db.commit()
    finally:
        db.close()


def test_new_database_has_map_expansion_operation_schema_v8():
    world = World(":memory:")
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
        names = {
            row[0]
            for row in world.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "map_expansion_operations" in names
    finally:
        world.close()


def test_new_operation_starts_received_without_side_effects():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionOperationReceived")
        player = world._p(confirmed["player_id"])
        world.db.execute(
            "UPDATE players SET soul=150 WHERE id=?",
            (player["id"],),
        )
        world.db.commit()
        map_count = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]

        result = create_operation(world, player["id"])

        assert result["status"] == "RECEIVED"
        assert result["operation_id"] == "expand-op-001"
        assert result["owner"] == player["id"]
        assert result["source_map_id"] == player["map_id"]
        assert result["direction"] == "east"
        assert result["target_world_x"] == 1
        assert result["target_world_y"] == 0
        assert result["quoted_cost"] == 100
        assert result["ruleset_version"] == "map_expansion_v1"
        assert result["resulting_map_id"] is None
        assert world._p(player["id"])["soul"] == 150
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == map_count
    finally:
        world.close()


def test_same_operation_id_and_payload_returns_same_record():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionOperationRetry")
        first = create_operation(world, confirmed["player_id"])
        second = create_operation(world, confirmed["player_id"])
        assert second == first
        assert world.db.execute(
            "SELECT COUNT(operation_id) FROM map_expansion_operations "
            "WHERE operation_id='expand-op-001'"
        ).fetchone()[0] == 1
    finally:
        world.close()


def test_same_operation_id_with_different_payload_becomes_conflict():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionOperationConflict")
        create_operation(world, confirmed["player_id"])
        changed = operation_args()
        changed["quoted_cost"] = 101
        result = create_operation(world, confirmed["player_id"], changed)
        assert result["status"] == "CONFLICT"
        stored = world.db.execute(
            "SELECT status,quoted_cost FROM map_expansion_operations "
            "WHERE operation_id=?",
            ("expand-op-001",),
        ).fetchone()
        assert stored["status"] == "CONFLICT"
        assert stored["quoted_cost"] == 100
    finally:
        world.close()


@pytest.mark.parametrize(
    "current,target",
    [
        ("RECEIVED", "PENDING"),
        ("RECEIVED", "REJECTED"),
        ("RECEIVED", "CANCELLED"),
        ("PENDING", "COMMITTED"),
        ("PENDING", "REJECTED"),
        ("PENDING", "CANCELLED"),
    ],
)
def test_allowed_operation_transitions(current, target):
    world = World(":memory:")
    try:
        confirmed = confirmed_player(
            world,
            "Op" + current[:3] + target[:3],
        )
        operation = create_operation(world, confirmed["player_id"])
        if current == "PENDING":
            operation = world._transition_map_expansion_operation(
                operation["operation_id"],
                "PENDING",
            )
        result = world._transition_map_expansion_operation(
            operation["operation_id"],
            target,
            resulting_map_id="87654321" if target == "COMMITTED" else None,
        )
        assert result["status"] == target
        if target == "COMMITTED":
            assert result["resulting_map_id"] == "87654321"
    finally:
        world.close()


@pytest.mark.parametrize("terminal", ["COMMITTED", "CANCELLED", "REJECTED", "CONFLICT"])
def test_terminal_operation_cannot_transition(terminal):
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "ExpansionTerminal" + terminal)
        operation = create_operation(world, confirmed["player_id"])
        if terminal == "COMMITTED":
            world._transition_map_expansion_operation(operation["operation_id"], "PENDING")
            world._transition_map_expansion_operation(
                operation["operation_id"],
                "COMMITTED",
                resulting_map_id="87654321",
            )
        elif terminal == "CONFLICT":
            changed = operation_args()
            changed["target_world_x"] = 2
            create_operation(world, confirmed["player_id"], changed)
        else:
            world._transition_map_expansion_operation(operation["operation_id"], terminal)

        with pytest.raises(ValueError, match="terminal"):
            world._transition_map_expansion_operation(
                operation["operation_id"],
                "PENDING",
            )
    finally:
        world.close()


def test_operation_persists_after_restart(tmp_path):
    path = tmp_path / "operation-persistence.sqlite3"
    first_world = World(path)
    try:
        confirmed = confirmed_player(first_world, "ExpansionPersistence")
        created = create_operation(first_world, confirmed["player_id"])
        first_world.db.commit()
    finally:
        first_world.close()

    second_world = World(path)
    try:
        row = second_world.db.execute(
            "SELECT operation_id,status,request_fingerprint FROM map_expansion_operations "
            "WHERE operation_id=?",
            (created["operation_id"],),
        ).fetchone()
        assert row["operation_id"] == created["operation_id"]
        assert row["status"] == "RECEIVED"
        assert row["request_fingerprint"]
    finally:
        second_world.close()


def test_schema_constraints_reject_invalid_status():
    world = World(":memory:")
    try:
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "INSERT INTO map_expansion_operations("
                "operation_id,owner,source_map_id,direction,target_world_x,"
                "target_world_y,quoted_cost,ruleset_version,request_fingerprint,"
                "status,created_at,updated_at"
                ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "invalid-status-op",
                    "owner",
                    "12345678",
                    "east",
                    1,
                    0,
                    100,
                    "map_expansion_v1",
                    "fingerprint",
                    "UNKNOWN",
                    world.clock(),
                    world.clock(),
                ),
            )
    finally:
        world.close()


def test_v7_database_migrates_to_v8(tmp_path):
    path = tmp_path / "world-v7.sqlite3"
    create_v7_database(path)
    world = World(path)
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
        assert world.db.execute(
            "SELECT COUNT(name) FROM sqlite_master "
            "WHERE type='table' AND name='map_expansion_operations'"
        ).fetchone()[0] == 1
        assert world.backup_path is not None
    finally:
        world.close()


@pytest.mark.parametrize("version", [7, 8])
def test_copy_database_accepts_operation_schema_versions(tmp_path, version):
    source = tmp_path / ("source-v" + str(version) + ".sqlite3")
    destination = tmp_path / ("copy-v" + str(version) + ".sqlite3")
    db = sqlite3.connect(source)
    try:
        db.execute("CREATE TABLE marker(value TEXT)")
        db.execute("INSERT INTO marker(value) VALUES('kept')")
        db.execute("PRAGMA user_version=" + str(version))
        db.commit()
    finally:
        db.close()
    result = copy_database(source, destination)
    assert result == destination.resolve()


def test_schema_v9_is_rejected(tmp_path):
    path = tmp_path / "world-v9.sqlite3"
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE players("
            "id TEXT PRIMARY KEY,name TEXT UNIQUE,token TEXT UNIQUE,"
            "x REAL DEFAULT 0,y REAL DEFAULT 0,soul INTEGER DEFAULT 0,"
            "bag TEXT DEFAULT '{}',appearance_id TEXT,map_id TEXT"
            ")"
        )
        db.execute("PRAGMA user_version=9")
        db.commit()
    finally:
        db.close()
    with pytest.raises(RuntimeError, match="newer than this server"):
        World(path)
