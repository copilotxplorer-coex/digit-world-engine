import json

import pytest

from digit_world.core import World


def insert_map(
    world,
    map_id="87654321",
    template_id="starter_field_v1",
    asset_set_id="starter_field_v1",
    visual_seed="semantic-visual-seed",
    generation_version=1,
    world_x=1,
    world_y=0,
):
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
            template_id,
            "semantic-map-seed",
            visual_seed,
            generation_version,
            asset_set_id,
            512,
            512,
            "READY",
            1,
            world.clock(),
        ),
    )
    world.db.commit()
    return map_id


def expected_manifest(visual_seed="semantic-visual-seed"):
    return {
        "manifest_version": 1,
        "asset_set_id": "starter_field_v1",
        "template_id": "starter_field_v1",
        "generation_version": 1,
        "visual_variant": visual_seed,
        "terrain_profile": "temperate_field_v1",
        "lighting_profile": "daylight_clear_v1",
        "ambient_profile": "field_ambient_v1",
        "material_profile": "natural_ground_v1",
    }


def test_manifest_resolves_supported_starter_field_profiles():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        assert world._resolve_map_asset_manifest(map_id) == expected_manifest()
    finally:
        world.close()


def test_manifest_is_deterministic_and_read_only():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        before = {
            "maps": world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0],
            "resources": world.db.execute("SELECT COUNT(id) FROM resource_nodes").fetchone()[0],
            "metadata": world.db.execute("SELECT COUNT(key) FROM metadata").fetchone()[0],
        }
        first = world._resolve_map_asset_manifest(map_id)
        second = world._resolve_map_asset_manifest(map_id)
        assert first == second
        assert json.dumps(first, sort_keys=True, separators=(",", ":")) == json.dumps(
            second,
            sort_keys=True,
            separators=(",", ":"),
        )
        after = {
            "maps": world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0],
            "resources": world.db.execute("SELECT COUNT(id) FROM resource_nodes").fetchone()[0],
            "metadata": world.db.execute("SELECT COUNT(key) FROM metadata").fetchone()[0],
        }
        assert after == before
    finally:
        world.close()


def test_visual_seed_changes_only_visual_variant():
    world = World(":memory:")
    try:
        first_map = insert_map(world, map_id="87654321", visual_seed="visual-a")
        second_map = insert_map(
            world,
            map_id="76543210",
            visual_seed="visual-b",
            world_x=2,
            world_y=0,
        )
        first = world._resolve_map_asset_manifest(first_map)
        second = world._resolve_map_asset_manifest(second_map)
        assert first["visual_variant"] == "visual-a"
        assert second["visual_variant"] == "visual-b"
        first_without_variant = dict(first)
        second_without_variant = dict(second)
        del first_without_variant["visual_variant"]
        del second_without_variant["visual_variant"]
        assert first_without_variant == second_without_variant
    finally:
        world.close()


def test_manifest_contains_no_client_specific_paths_urls_or_extensions():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        manifest = world._resolve_map_asset_manifest(map_id)
        serialized = json.dumps(manifest, sort_keys=True).lower()
        forbidden = (
            "http://",
            "https://",
            "file://",
            "c:\\",
            "/assets/",
            "/textures/",
            ".png",
            ".jpg",
            ".jpeg",
            ".webp",
            ".fbx",
            ".gltf",
            ".glb",
            ".wav",
            ".mp3",
            "unity",
            "unreal",
            "godot",
        )
        assert not any(token in serialized for token in forbidden)
        assert set(manifest) == {
            "manifest_version",
            "asset_set_id",
            "template_id",
            "generation_version",
            "visual_variant",
            "terrain_profile",
            "lighting_profile",
            "ambient_profile",
            "material_profile",
        }
    finally:
        world.close()


@pytest.mark.parametrize(
    "template_id,asset_set_id,generation_version,error",
    [
        ("unknown_template", "starter_field_v1", 1, "Unsupported Map template"),
        ("starter_field_v1", "unknown_asset_set", 1, "Unsupported asset set"),
        ("starter_field_v1", "starter_field_v1", 2, "Unsupported generation version"),
    ],
)
def test_unsupported_manifest_metadata_is_rejected(
    template_id,
    asset_set_id,
    generation_version,
    error,
):
    world = World(":memory:")
    try:
        map_id = insert_map(
            world,
            template_id=template_id,
            asset_set_id=asset_set_id,
            generation_version=generation_version,
        )
        with pytest.raises(ValueError, match=error):
            world._resolve_map_asset_manifest(map_id)
    finally:
        world.close()


def test_missing_map_is_rejected():
    world = World(":memory:")
    try:
        with pytest.raises(ValueError, match="Map not found"):
            world._resolve_map_asset_manifest("87654321")
    finally:
        world.close()


def test_me_exposes_semantic_asset_manifest_without_seeds():
    world = World(":memory:")
    try:
        pending = world.execute(
            "",
            "key_register",
            {"name": "ManifestRead", "ack_key_loss": True},
        )
        confirmed = world.execute(
            pending["token"],
            "key_confirm",
            {"key": pending["login_key"], "ack_saved": True},
        )
        result = world.execute(confirmed["token"], "me", {})
        assert result["map"]["asset_manifest"] == expected_manifest(
            world.db.execute(
                "SELECT visual_seed FROM maps WHERE map_id=?",
                (result["map_id"],),
            ).fetchone()["visual_seed"]
        )
        assert "map_seed" not in result["map"]
        assert "visual_seed" not in result["map"]
    finally:
        world.close()


def test_generator_and_resource_commit_contracts_remain_unchanged():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        before = world._generate_map_candidate(
            map_seed="semantic-map-seed",
            template_id="starter_field_v1",
            generation_version=1,
            width=512,
            height=512,
        )
        committed = world._commit_map_resource_layout(map_id)
        after = world._generate_map_candidate(
            map_seed="semantic-map-seed",
            template_id="starter_field_v1",
            generation_version=1,
            width=512,
            height=512,
        )
        assert after == before
        assert committed["resource_count"] == 12
    finally:
        world.close()
