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
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.me_data = None
        self.look_data = None
        self.projector = WorldProjector()
    def set_world(self, me_data, look_data):
        self.me_data, self.look_data = me_data, look_data
        self.refresh()
    def render(self):
        width, height = max(20, self.size.width), max(8, self.size.height)
        rows = [[' ' for _ in range(width)] for _ in range(height)]
        if not self.me_data or not self.look_data:
            return Text('Waiting for world data...', style='dim')
        entities = self.projector.visible_entities(self.look_data, self.me_data, width=width, height=height)
        entities.sort(key=lambda item: item['id'] == self.me_data.get('id'))
        for item in entities:
            label = str(item['label'])
            if item['id'] == self.me_data.get('id'):
                label = '@' + label
            x, y = item['screen_x'], item['screen_y']
            start = max(0, min(width - len(label), x - len(label) // 2))
            for i, char in enumerate(label[:width]):
                if 0 <= y < height and start + i < width:
                    rows[y][start + i] = char
        return Text('\n'.join(''.join(row).rstrip() for row in rows))
