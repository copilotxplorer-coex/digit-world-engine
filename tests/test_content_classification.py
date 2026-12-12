import copy
import json

import pytest

from digit_world.core import World


def candidate(world, seed='content004-seed'):
    return world._generate_map_candidate(
        map_seed=seed,
        template_id='starter_field_v1',
        generation_version=1,
        width=512,
        height=512,
    )


def counts(world):
    return {
        table: world.db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]
        for table in ('maps', 'objects', 'resource_nodes', 'drops', 'players')
    }


def test_generated_candidate_has_separate_content_channels():
    world = World(':memory:')
    try:
        layout = candidate(world)
        assert layout['content_contract_version'] == 1
        assert layout['decorative']
        assert layout['gameplay'] == {'resource_candidate_ids': [
            item['candidate_id'] for item in layout['resources']
        ]}
        assert all(item['classification'] == 'decorative' for item in layout['decorative'])
        assert all(item['classification'] == 'gameplay_authoritative' for item in layout['resources'])
    finally:
        world.close()


def test_decorative_placements_are_deterministic_and_distinct_from_gameplay_ids():
    world = World(':memory:')
    try:
        first = candidate(world)
        second = candidate(world)
        assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
        decorative_ids = [item['candidate_id'] for item in first['decorative']]
        gameplay_ids = [item['candidate_id'] for item in first['resources']]
        assert len(decorative_ids) == len(set(decorative_ids))
        assert set(decorative_ids).isdisjoint(gameplay_ids)
        assert all(value.startswith('decor-') for value in decorative_ids)
    finally:
        world.close()


def test_decorative_items_cannot_claim_gameplay_capabilities():
    world = World(':memory:')
    try:
        for item in candidate(world)['decorative']:
            assert item['collision'] is False
            assert item['harvestable'] is False
            assert item['ownable'] is False
            assert 'yield_min' not in item
            assert 'yield_max' not in item
            assert 'owner' not in item
            assert 'resource_id' not in item
    finally:
        world.close()


def test_decorative_generation_does_not_write_authoritative_sql():
    world = World(':memory:')
    try:
        before = counts(world)
        candidate(world)
        assert counts(world) == before
    finally:
        world.close()


def test_resource_commit_only_persists_gameplay_candidates():
    world = World(':memory:')
    try:
        world.db.execute(
            'INSERT INTO maps(map_id,world_x,world_y,template_id,map_seed,visual_seed,'
            'generation_version,asset_set_id,width,height,status,spawn_enabled,created_at) '
            'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('87654321', 1, 0, 'starter_field_v1', 'content004-seed',
             'content004-visual', 1, 'starter_field_v1', 512, 512, 'READY', 1,
             world.clock()),
        )
        world.db.commit()
        before_objects = world.db.execute('SELECT COUNT(*) FROM objects').fetchone()[0]
        result = world._commit_map_resource_layout('87654321')
        assert result['resource_count'] == 12
        assert world.db.execute('SELECT COUNT(*) FROM objects').fetchone()[0] == before_objects
        ids = [row[0] for row in world.db.execute(
            'SELECT id FROM resource_nodes WHERE map_id=?', ('87654321',)
        )]
        assert all(':resource-' in value for value in ids)
        assert not any(':decor-' in value for value in ids)
    finally:
        world.close()


def test_classification_validator_rejects_decorative_gameplay_claims():
    world = World(':memory:')
    try:
        layout = candidate(world)
        altered = copy.deepcopy(layout)
        altered['decorative'][0]['harvestable'] = True
        with pytest.raises(ValueError, match='Decorative content cannot affect gameplay'):
            world._validate_map_content_classification(altered)
    finally:
        world.close()


def test_classification_validator_rejects_resource_relabeling():
    world = World(':memory:')
    try:
        altered = copy.deepcopy(candidate(world))
        altered['resources'][0]['classification'] = 'decorative'
        with pytest.raises(ValueError, match='Gameplay resource must be authoritative'):
            world._validate_map_content_classification(altered)
    finally:
        world.close()


def test_classification_validator_accepts_unmodified_candidate():
    world = World(':memory:')
    try:
        assert world._validate_map_content_classification(candidate(world)) is True
    finally:
        world.close()


def test_decorative_seed_change_does_not_change_gameplay_candidates():
    world = World(':memory:')
    try:
        base = candidate(world)
        variant = world._generate_decorative_candidates(
            map_seed='content004-seed',
            template_id='starter_field_v1',
            generation_version=1,
            decorative_variant='different-visual-variant',
        )
        assert variant != base['decorative']
        assert candidate(world)['resources'] == base['resources']
    finally:
        world.close()
