import sqlite3
from pathlib import Path

import pytest

from digit_world.core import World
from digit_world.upgrade import copy_database


STAT_KEYS = (
    "intelligence",
    "constitution",
    "agility",
    "precision",
)


def table_names(world):
    return {
        row[0]
        for row in world.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }


def create_v5_database(path):
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE players("
            "id TEXT PRIMARY KEY,"
            "name TEXT UNIQUE,"
            "token TEXT UNIQUE,"
            "x REAL DEFAULT 0,"
            "y REAL DEFAULT 0,"
            "soul INTEGER DEFAULT 0,"
            "bag TEXT DEFAULT '{}',"
            "appearance_id TEXT NOT NULL DEFAULT 'default_humanoid'"
            ")"
        )
        db.execute(
            "CREATE TABLE objects("
            "id TEXT PRIMARY KEY,kind TEXT,x REAL,y REAL,"
            "progress INTEGER DEFAULT 0"
            ")"
        )
        db.execute(
            "CREATE TABLE drops("
            "id TEXT PRIMARY KEY,item TEXT,qty INTEGER,x REAL,y REAL"
            ")"
        )
        db.execute(
            "CREATE TABLE jobs("
            "id TEXT PRIMARY KEY,owner TEXT,kind TEXT,payload TEXT,"
            "ready REAL,done INTEGER DEFAULT 0"
            ")"
        )
        db.execute(
            "CREATE TABLE receipts("
            "owner TEXT,key TEXT,response TEXT,PRIMARY KEY(owner,key)"
            ")"
        )
        db.execute(
            "CREATE TABLE login_keys("
            "owner TEXT PRIMARY KEY,digest TEXT UNIQUE NOT NULL"
            ")"
        )
        db.execute(
            "INSERT INTO players("
            "id,name,token,appearance_id"
            ") VALUES(?,?,?,?)",
            (
                "legacy-status-player",
                "LegacyStatus",
                "legacy-status-token",
                "legacy_humanoid",
            ),
        )
        db.execute(
            "INSERT INTO login_keys(owner,digest) VALUES(?,?)",
            ("legacy-status-player", "legacy-status-digest"),
        )
        db.execute("PRAGMA user_version=5")
        db.commit()
    finally:
        db.close()


def fetch_stats(world, owner):
    return world.db.execute(
        "SELECT intelligence,constitution,agility,precision "
        "FROM character_stats WHERE owner=?",
        (owner,),
    ).fetchone()


def test_new_database_has_character_status_schema():
    world = World(":memory:")
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
        names = table_names(world)
        assert "character_stats" in names
        assert "character_stat_awards" in names
    finally:
        world.close()


def test_login_key_player_gets_default_character_stats():
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "StatusNew", "ack_key_loss": True},
        )
        row = fetch_stats(world, pending["player_id"])
        assert tuple(row) == (10, 10, 10, 10)
    finally:
        world.close()


def test_ensure_actor_is_idempotent_for_character_stats():
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "StatusIdempotent", "ack_key_loss": True},
        )
        owner = pending["player_id"]
        world.db.execute(
            "UPDATE character_stats SET intelligence=? WHERE owner=?",
            (17, owner),
        )
        world._ensure_actor(owner)
        world.db.commit()
        assert fetch_stats(world, owner)["intelligence"] == 17
    finally:
        world.close()


def test_v5_database_migrates_to_v6_with_default_stats(tmp_path):
    path = tmp_path / "world-v5.sqlite3"
    create_v5_database(path)

    world = World(path)
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
        player = world.db.execute(
            "SELECT name,appearance_id FROM players WHERE id=?",
            ("legacy-status-player",),
        ).fetchone()
        assert player["name"] == "LegacyStatus"
        assert player["appearance_id"] == "legacy_humanoid"
        assert tuple(fetch_stats(world, "legacy-status-player")) == (
            10,
            10,
            10,
            10,
        )
        assert world.backup_path is not None
        assert Path(world.backup_path).is_file()
    finally:
        world.close()


@pytest.mark.parametrize("version", [5, 6])
def test_copy_database_accepts_status_schema_versions(tmp_path, version):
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
    copied = sqlite3.connect(destination)
    try:
        assert copied.execute("SELECT value FROM marker").fetchone()[0] == "kept"
        assert copied.execute("PRAGMA user_version").fetchone()[0] == version
    finally:
        copied.close()


def test_schema_v7_is_rejected(tmp_path):
    path = tmp_path / "world-v9.sqlite3"
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE players("
            "id TEXT PRIMARY KEY,"
            "name TEXT UNIQUE,"
            "token TEXT UNIQUE,"
            "x REAL DEFAULT 0,"
            "y REAL DEFAULT 0,"
            "soul INTEGER DEFAULT 0,"
            "bag TEXT DEFAULT '{}',"
            "appearance_id TEXT NOT NULL DEFAULT 'default_humanoid'"
            ")"
        )
        db.execute("PRAGMA user_version=9")
        db.commit()
    finally:
        db.close()

    with pytest.raises(RuntimeError, match="newer than this server"):
        World(path)


@pytest.mark.parametrize("stat_key", STAT_KEYS)
@pytest.mark.parametrize("value", [0, 1001])
def test_character_stats_reject_values_outside_safety_range(stat_key, value):
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "Bounds" + stat_key + str(value), "ack_key_loss": True},
        )
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "UPDATE character_stats SET " + stat_key + "=? WHERE owner=?",
                (value, pending["player_id"]),
            )
    finally:
        world.close()


@pytest.mark.parametrize(
    "stat_key",
    ("invalid", "hp", "speed"),
)
def test_character_stat_awards_reject_unknown_stat_keys(stat_key):
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "AwardKey" + stat_key, "ack_key_loss": True},
        )
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "INSERT INTO character_stat_awards("
                "owner,condition_id,stat_key,amount,awarded_at,evidence"
                ") VALUES(?,?,?,?,?,?)",
                (
                    pending["player_id"],
                    "test.invalid." + stat_key,
                    stat_key,
                    1,
                    world.clock(),
                    "{}",
                ),
            )
    finally:
        world.close()


@pytest.mark.parametrize("amount", [0, -1])
def test_character_stat_awards_reject_non_positive_amount(amount):
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "AwardAmount" + str(abs(amount)), "ack_key_loss": True},
        )
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "INSERT INTO character_stat_awards("
                "owner,condition_id,stat_key,amount,awarded_at,evidence"
                ") VALUES(?,?,?,?,?,?)",
                (
                    pending["player_id"],
                    "test.amount." + str(amount),
                    "constitution",
                    amount,
                    world.clock(),
                    "{}",
                ),
            )
    finally:
        world.close()


def test_character_stat_award_condition_is_unique_per_owner():
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "AwardUnique", "ack_key_loss": True},
        )
        values = (
            pending["player_id"],
            "starter.harvest.complete.10",
            "constitution",
            1,
            world.clock(),
            "{}",
        )
        world.db.execute(
            "INSERT INTO character_stat_awards("
            "owner,condition_id,stat_key,amount,awarded_at,evidence"
            ") VALUES(?,?,?,?,?,?)",
            values,
        )
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "INSERT INTO character_stat_awards("
                "owner,condition_id,stat_key,amount,awarded_at,evidence"
                ") VALUES(?,?,?,?,?,?)",
                values,
            )
    finally:
        world.close()


def test_me_exposes_base_character_stats():
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "StatusReadContract", "ack_key_loss": True},
        )
        confirmed = world.execute(
            pending["token"],
            "key_confirm",
            {"key": pending["login_key"], "ack_saved": True},
        )
        result = world.execute(confirmed["token"], "me", {})
        assert result["base_stats"] == {
            "intelligence": 10,
            "constitution": 10,
            "agility": 10,
            "precision": 10,
        }
    finally:
        world.close()
