from rich.text import Text
from textual.message import Message
from textual.widgets import Static
from .tui_world import WorldProjector

class MenuLabel(Static):
    class Pressed(Message):
        pass
    def on_click(self):
        self.post_message(self.Pressed())

class WorldView(Static):
    can_focus = True

    class EntitySelected(Message):
        def __init__(self, entity):
            super().__init__()
            self.entity = entity
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.me_data = None
        self.look_data = None
        self.projector = WorldProjector()
        self.hit_regions = []
        self.selected_entity = None
    def set_world(self, me_data, look_data):
        self.me_data, self.look_data = me_data, look_data
        self.refresh()
    def render(self):
        width, height = max(20, self.size.width), max(8, self.size.height)
        rows = [[' ' for _ in range(width)] for _ in range(height)]
        self.hit_regions = []
        if not self.me_data or not self.look_data:
            return Text('Waiting for world data...', style='dim')
        entities = self.projector.visible_entities(
            self.look_data,
            self.me_data,
            width=width,
            height=height,
        )
        entities.sort(
            key=lambda item: item['id'] == self.me_data.get('id')
        )
        for item in entities:
            label = str(item['label'])
            if item['id'] == self.me_data.get('id'):
                label = '@' + label
            x, y = item['screen_x'], item['screen_y']
            start = max(0, min(width - len(label), x - len(label) // 2))
            visible_label = label[:width]
            for i, char in enumerate(visible_label):
                if 0 <= y < height and start + i < width:
                    rows[y][start + i] = char
            self.hit_regions.append(
                {
                    'x1': start,
                    'x2': min(width - 1, start + max(0, len(visible_label) - 1)),
                    'y': y,
                    'entity': item,
                }
            )
        # Entities outside the viewport are shown at an edge with
        # direction and distance rather than silently disappearing.
        visible_ids = {
            item.get('id')
            for item in entities
        }
        px = float(self.me_data['x'])
        py = float(self.me_data['y'])
        indicator_row = 0
        for group in ('players', 'objects', 'drops'):
            for raw in self.look_data.get(group, []):
                if 'x' not in raw or 'y' not in raw:
                    continue
                if raw.get('id') in visible_ids:
                    continue
                dx = float(raw['x']) - px
                dy = float(raw['y']) - py
                distance = (dx * dx + dy * dy) ** 0.5
                label = str(
                    raw.get('name')
                    or raw.get('kind')
                    or raw.get('item')
                    or raw.get('id', '?')
                )
                if abs(dx) >= abs(dy):
                    arrow = '→' if dx > 0 else '←'
                else:
                    arrow = '↓' if dy > 0 else '↑'
                text = f'{arrow} {label} {distance:.1f}'
                y = min(height - 1, indicator_row)
                start = max(0, width - len(text)) if arrow == '→' else 0
                for i, char in enumerate(text[:width]):
                    if start + i < width:
                        rows[y][start + i] = char
                indicator_row += 1

        return Text('\n'.join(''.join(row).rstrip() for row in rows))

    def on_click(self, event):
        # event.offset is relative to this WorldView in Textual.
        x = int(event.offset.x)
        y = int(event.offset.y)
        matches = [
            region
            for region in self.hit_regions
            if region['y'] == y and region['x1'] <= x <= region['x2']
        ]
        if not matches:
            self.selected_entity = None
            return
        # When labels overlap, prefer the shortest occupied region.
        selected = min(matches, key=lambda region: region['x2'] - region['x1'])['entity']
        self.selected_entity = selected
        self.post_message(self.EntitySelected(selected))
