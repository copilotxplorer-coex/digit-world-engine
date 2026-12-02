"""Projection and log helpers for the Digit World terminal UI."""

from collections import Counter


class WorldProjector:
    def __init__(self, *, cell_width=8, cell_height=3):
        self.cell_width = int(cell_width)
        self.cell_height = int(cell_height)

    def project(self, *, entity_x, entity_y, player_x, player_y, width, height):
        center_x = max(0, width // 2)
        center_y = max(0, height // 2)
        screen_x = center_x + round(
            (float(entity_x) - float(player_x)) * self.cell_width
        )
        screen_y = center_y + round(
            (float(entity_y) - float(player_y)) * self.cell_height
        )
        return screen_x, screen_y

    def visible_entities(self, look_result, me, *, width, height):
        if not isinstance(look_result, dict):
            raise ValueError('look result must be an object')
        if not isinstance(me, dict):
            raise ValueError('me result must be an object')
        player_x = float(me['x'])
        player_y = float(me['y'])
        entities = []
        for group in ('players', 'objects', 'drops'):
            for raw in look_result.get(group, []):
                if 'x' not in raw or 'y' not in raw:
                    continue
                x, y = self.project(
                    entity_x=raw['x'],
                    entity_y=raw['y'],
                    player_x=player_x,
                    player_y=player_y,
                    width=width,
                    height=height,
                )
                if not (0 <= x < width and 0 <= y < height):
                    continue
                label = raw.get('name') or raw.get('kind') or raw.get('item') or raw.get('id', '?')
                entities.append({
                    'group': group,
                    'id': raw.get('id'),
                    'label': str(label),
                    'screen_x': x,
                    'screen_y': y,
                    'world_x': float(raw['x']),
                    'world_y': float(raw['y']),
                    'raw': raw,
                })
        return entities


def event_lines(event_result):
    if not isinstance(event_result, dict):
        raise ValueError('events result must be an object')
    lines = []
    for event in event_result.get('events', []):
        message = event.get('message')
        if message:
            lines.append(str(message))
    return lines


def deduplicate_lines(lines):
    """Collapse repeated event text while preserving first-seen order."""
    counts = Counter(lines)
    seen = set()
    result = []
    for line in lines:
        if line in seen:
            continue
        seen.add(line)
        count = counts[line]
        result.append(f'{line} x{count}' if count > 1 else line)
    return result
