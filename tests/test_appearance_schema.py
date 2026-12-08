import sqlite3
from pathlib import Path

import pytest

from digit_world.core import World
from digit_world.upgrade import copy_database


def player_columns(world):
    return {
        row["name"]
        for row in world.db.execute("PRAGMA table_info(players)")
    }


def test_new_database_has_default_appearance():
    world = World(":memory:")
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 7
        assert "appearance_id" in player_columns(world)

        pending = world.execute(
            "",
            "key_register",
            {"name": "AppearanceNew", "ack_key_loss": True},
        )
        row = world.db.execute(
            "SELECT appearance_id FROM players WHERE id=?",
            (pending["player_id"],),
        ).fetchone()
        assert row["appearance_id"] == "default_humanoid"
    finally:
        world.close()


def create_v4_database(path):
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
            "bag TEXT DEFAULT '{}'"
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
            "INSERT INTO players(id,name,token) VALUES(?,?,?)",
            ("legacy-player", "LegacyAppearance", "legacy-token"),
        )
        db.execute(
            "INSERT INTO login_keys(owner,digest) VALUES(?,?)",
            ("legacy-player", "fixture-digest"),
        )
        db.execute("PRAGMA user_version=4")
        db.commit()
    finally:
        db.close()


def test_v4_database_migrates_to_v5(tmp_path):
    path = tmp_path / "world-v4.sqlite3"
    create_v4_database(path)

    world = World(path)
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 7
        row = world.db.execute(
            "SELECT name,appearance_id FROM players WHERE id=?",
            ("legacy-player",),
        ).fetchone()
        assert row["name"] == "LegacyAppearance"
        assert row["appearance_id"] == "default_humanoid"
        assert world.backup_path is not None
        assert Path(world.backup_path).is_file()
    finally:
        world.close()


@pytest.mark.parametrize("version", [4, 5])
def test_copy_database_accepts_current_schema_versions(tmp_path, version):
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


def test_newer_database_is_rejected(tmp_path):
    path = tmp_path / "world-v8.sqlite3"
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
            "bag TEXT DEFAULT '{}'"
            ")"
        )
        db.execute("PRAGMA user_version=8")
        db.commit()
    finally:
        db.close()

    with pytest.raises(RuntimeError, match="newer than this server"):
        World(path)
