"""Keyboard and mouse terminal interface for Digit World."""
import subprocess
import threading
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, ListItem, ListView, RichLog, Static
from .tui_client import DEFAULT_GAME_URL, TuiClient
from .tui_widgets import MenuLabel, WorldView
from .tui_world import deduplicate_lines, event_lines

class LoginScreen(ModalScreen):
    CSS = """
    LoginScreen { align: center middle; }
    #login-box {
        width: 72;
        height: 15;
        border: round white;
        padding: 1 2;
        background: black;
    }
    #login-key { margin-top: 1; }
    #login-actions { height: 5; margin-top: 1; }
    #login-actions Button {
        width: 1fr;
        height: 3;
        min-width: 16;
        color: white;
        background: #1f1f1f;
        border: tall #666666;
    }
    #login-actions Button:hover,
    #login-actions Button:focus {
        color: white;
        background: #005f87;
        border: tall cyan;
        text-style: bold;
    }
    #login { background: #005faf; }
    #create { background: #3a3a00; }
    """
    def compose(self) -> ComposeResult:
        with Vertical(id='login-box'):
            yield Label('Digit World Login')
            yield Label('Login Key is hidden and never written to the log.')
            yield Input(password=True, placeholder='DWK1_...', id='login-key')
            with Horizontal(id='login-actions'):
                yield Button('Login', id='login', variant='primary')
                yield Button('Create New Key', id='create')
                yield Button('Quit', id='cancel')
    def on_mount(self):
        self.query_one('#login-key', Input).focus()
    def on_input_submitted(self, event):
        self.dismiss(
            {
                'action': 'login',
                'key': event.value.strip(),
            }
        )

    def on_button_pressed(self, event):
        if event.button.id == 'login':
            self.dismiss(
                {
                    'action': 'login',
                    'key': self.query_one('#login-key', Input).value.strip(),
                }
            )
        elif event.button.id == 'create':
            self.dismiss({'action': 'create'})
        else:
            self.dismiss(None)

class RegisterNameScreen(ModalScreen):
    CSS = "RegisterNameScreen { align: center middle; } #register-box { width: 64; height: 12; border: round white; padding: 1 2; background: black; } #register-actions { height: 3; margin-top: 1; } #register-actions Button { width: 1fr; }"

    def compose(self) -> ComposeResult:
        with Vertical(id='register-box'):
            yield Label('Create New Login Key')
            yield Label('Enter a character name. The generated key cannot be recovered if lost.')
            yield Input(placeholder='Character name', id='register-name', max_length=32)
            with Horizontal(id='register-actions'):
                yield Button('Create', id='create', variant='primary')
                yield Button('Back', id='back')

    def on_mount(self):
        self.query_one('#register-name', Input).focus()

    def on_input_submitted(self, event):
        self.dismiss(event.value.strip())

    def on_button_pressed(self, event):
        if event.button.id == 'create':
            self.dismiss(self.query_one('#register-name', Input).value.strip())
        else:
            self.dismiss(None)


class SaveKeyScreen(ModalScreen):
    CSS = """
    SaveKeyScreen { align: center middle; }
    #save-key-box {
        width: 82;
        height: 21;
        border: round yellow;
        padding: 1 2;
        background: black;
    }
    #new-key {
        height: 3;
        border: solid white;
        padding: 0 1;
        color: yellow;
        text-style: bold;
    }
    #copy-status { height: 2; color: cyan; }
    #save-actions { height: 5; margin-top: 1; }
    #save-actions Button {
        width: 1fr;
        height: 3;
        min-width: 16;
        color: white;
        background: #1f1f1f;
        border: tall #666666;
    }
    #save-actions Button:hover,
    #save-actions Button:focus {
        color: white;
        background: #005f87;
        border: tall cyan;
        text-style: bold;
    }
    #copy-key { background: #005faf; }
    #confirm { background: #5f5f00; }
    """

    def __init__(self, login_key):
        super().__init__()
        self.login_key = login_key

    def compose(self) -> ComposeResult:
        with Vertical(id='save-key-box'):
            yield Label('Save this Login Key now')
            yield Label('This key is shown once. If the key is lost, the account cannot be recovered.')
            yield Static(self.login_key, id='new-key')
            yield Label('Copy and save the complete key, then select “I Saved It”.')
            yield Static('', id='copy-status')
            with Horizontal(id='save-actions'):
                yield Button('Copy Key', id='copy-key', variant='primary')
                yield Button('I Saved It', id='confirm', variant='warning')
                yield Button('Cancel', id='cancel')

    def _copy_key_to_clipboard(self):
        try:
            subprocess.run(
                ['clip.exe'],
                input=self.login_key,
                text=True,
                check=True,
                creationflags=getattr(
                    subprocess,
                    'CREATE_NO_WINDOW',
                    0,
                ),
            )
        except Exception as exc:
            self.query_one('#copy-status', Static).update(
                'Copy failed: select the key text and copy manually.'
            )
            return False
        self.query_one('#copy-status', Static).update(
            'Login Key copied to the Windows clipboard.'
        )
        return True

    def on_button_pressed(self, event):
        if event.button.id == 'copy-key':
            self._copy_key_to_clipboard()
            return
        self.dismiss(event.button.id == 'confirm')


def format_map_header(me):
    if not me:
        return 'Map: --------\nX: --    Y: --'
    map_id = me.get('map_id') or '--------'
    x = me.get('x')
    y = me.get('y')
    if x is None or y is None:
        return 'Map: ' + str(map_id) + '\nX: --    Y: --'
    return 'Map: ' + str(map_id) + '\nX: ' + format(float(x), '.2f') + '    Y: ' + format(float(y), '.2f')


def format_warp_prompt(me):
    if not me:
        return None
    proximity = me.get('warp_proximity')
    if not isinstance(proximity, dict) or not proximity.get('in_range'):
        return None
    warp = proximity.get('warp')
    if not isinstance(warp, dict) or not warp.get('enabled'):
        return None
    direction = str(warp.get('direction', '-')).title()
    distance = format(float(warp.get('distance', 0)), '.2f')
    radius = format(float(warp.get('activation_radius', 0)), '.2f')
    prompt = 'Warp ' + direction + ' in range | distance ' + distance + ' | radius ' + radius
    destination = warp.get('destination')
    if not isinstance(destination, dict):
        return prompt
    state = destination.get('state')
    world_x = destination.get('world_x')
    world_y = destination.get('world_y')
    if world_x is None or world_y is None:
        return prompt
    if state == 'existing' and destination.get('map_id'):
        return (
            prompt + '\nDestination: Map ' + str(destination['map_id'])
            + ' | World ' + str(world_x) + ',' + str(world_y)
            + ' | ' + str(destination.get('status', '-'))
        )
    if state == 'undiscovered' and destination.get('map_id') is None:
        destination_text = (
            prompt + '\nDestination: Undiscovered | World '
            + str(world_x) + ',' + str(world_y)
        )
        quote = destination.get('expansion_quote')
        if not isinstance(quote, dict):
            return destination_text
        required = (
            'cost',
            'currency',
            'ruleset_version',
            'balance',
            'affordable',
        )
        if not all(key in quote for key in required):
            return destination_text
        if quote.get('currency') != 'digitsoul':
            return destination_text
        affordability = 'Affordable' if quote.get('affordable') else 'Not affordable'
        return (
            destination_text
            + '\nExpansion Quote: ' + str(quote['cost'])
            + ' Digit Soul | Balance ' + str(quote['balance'])
            + ' | ' + affordability
            + '\nRuleset: ' + str(quote['ruleset_version'])
        )
    return prompt


def warp_prompt_transition(active_key, me):
    prompt = format_warp_prompt(me)
    if prompt is None:
        return None, None
    direction = str(me['warp_proximity']['warp']['direction']).lower()
    if direction == active_key:
        return None, active_key
    return prompt, direction


def format_map_info(me):
    if not me:
        return ['Map Info unavailable: login first']
    map_data = me.get('map')
    if not isinstance(map_data, dict):
        return ['Map Info unavailable: current Map data is missing']
    spawn_state = 'enabled' if map_data.get('spawn_enabled') else 'disabled'
    lines = [
        'Map ' + str(me.get('map_id') or '--------')
        + ' | World: ' + str(map_data.get('world_x', '-'))
        + ',' + str(map_data.get('world_y', '-'))
        + ' | Template: ' + str(map_data.get('template_id', '-')),
        'Asset Set: ' + str(map_data.get('asset_set_id', '-'))
        + ' | Generation: ' + str(map_data.get('generation_version', '-')),
        'Size: ' + str(map_data.get('width', '-'))
        + 'x' + str(map_data.get('height', '-'))
        + ' | Status: ' + str(map_data.get('status', '-'))
        + ' | Spawn: ' + spawn_state,
    ]
    order = {'north': 0, 'east': 1, 'south': 2, 'west': 3}
    warps = sorted(
        map_data.get('warps') or [],
        key=lambda item: order.get(str(item.get('direction', '')).lower(), 99),
    )
    for warp in warps:
        direction = str(warp.get('direction', '-')).title()
        enabled = 'enabled' if warp.get('enabled') else 'disabled'
        lines.append(
            'Warp ' + direction
            + ' | activation ' + format(float(warp.get('local_x', 0)), '.2f')
            + ',' + format(float(warp.get('local_y', 0)), '.2f')
            + ' | arrival ' + format(float(warp.get('arrival_x', 0)), '.2f')
            + ',' + format(float(warp.get('arrival_y', 0)), '.2f')
            + ' | radius ' + format(float(warp.get('activation_radius', 0)), '.2f')
            + ' | ' + enabled
        )
    return lines


def format_character_status(me):
    stats = (me or {}).get('base_stats') or {}
    return (
        'Character Status | '
        'Intelligence: ' + str(stats.get('intelligence', '-')) + ' | '
        'Constitution: ' + str(stats.get('constitution', '-')) + ' | '
        'Agility: ' + str(stats.get('agility', '-')) + ' | '
        'Precision: ' + str(stats.get('precision', '-'))
    )


class MenuScreen(ModalScreen):
    CSS = "MenuScreen { align: center middle; } #menu-box { width: 52; height: 25; border: round white; background: black; padding: 1; } #menu-title { text-align: center; height: 2; } #menu-list { height: 1fr; }"
    ITEMS = [('Status','status'),('Map Info','map_info'),('Look','look'),('Nearby','nearby'),('Events','events'),('Inventory','inventory'),('Jobs','jobs'),('Charge 1','charge'),('Claim Worker Reward','claim_reward'),('Logout','logout'),('Quit','quit')]
    def compose(self) -> ComposeResult:
        with Vertical(id='menu-box'):
            yield Label('MENU', id='menu-title')
            yield ListView(*[ListItem(Label(label), id='menu-' + action) for label, action in self.ITEMS], id='menu-list')
            yield Button('Close', id='close')
    def on_list_view_selected(self, event):
        self.dismiss((event.item.id or '').removeprefix('menu-'))
    def on_button_pressed(self, event):
        self.dismiss(None)

class EntityMenuScreen(ModalScreen):
    CSS = """
    EntityMenuScreen { align: center middle; }
    #entity-box {
        width: 58;
        height: 22;
        border: round cyan;
        background: black;
        padding: 1 2;
    }
    #entity-title { height: 3; text-align: center; text-style: bold; }
    #entity-details { height: 5; color: #bfbfbf; }
    #entity-actions { height: 1fr; }
    #entity-close { height: 3; }
    """

    def __init__(self, entity, current_player_id):
        super().__init__()
        self.entity = entity
        self.current_player_id = current_player_id

    def _actions(self):
        group = self.entity.get('group')
        entity_id = self.entity.get('id')
        is_self = entity_id == self.current_player_id
        if group == 'players':
            actions = [('Inspect', 'inspect')]
            if not is_self:
                actions.extend([
                    ('Lock Target', 'lock'),
                    ('Aid 1', 'aid'),
                ])
            return actions
        if group == 'objects':
            if self.entity.get('raw', {}).get('kind') == 'resource_node':
                return [
                    ('Inspect', 'resource_inspect'),
                    ('Harvest', 'harvest'),
                ]
            return [
                ('Inspect', 'inspect'),
            ]
        if group == 'drops':
            return [
                ('Inspect', 'inspect'),
                ('Pickup', 'pickup'),
            ]
        return [('Inspect', 'inspect')]

    def compose(self) -> ComposeResult:
        raw = self.entity.get('raw', {})
        label = self.entity.get('label', 'Entity')
        group = self.entity.get('group', 'unknown')
        details = (
            f"Type: {group}\n"
            f"ID: {self.entity.get('id') or '-'}\n"
            f"Position: X={self.entity.get('world_x')} Y={self.entity.get('world_y')}"
        )
        if raw.get('form'):
            details += f"\nForm: {raw['form']}"
        with Vertical(id='entity-box'):
            yield Label(str(label), id='entity-title')
            yield Static(details, id='entity-details')
            yield ListView(
                *[
                    ListItem(Label(text), id='entity-' + action)
                    for text, action in self._actions()
                ],
                id='entity-actions',
            )
            yield Button('Close', id='entity-close')

    def on_list_view_selected(self, event):
        self.dismiss((event.item.id or '').removeprefix('entity-'))

    def on_button_pressed(self, event):
        self.dismiss(None)


class DigitWorldTui(App):
    CSS = "Screen { background: black; color: white; } #root { height: 1fr; } #top { height: 5; border-bottom: solid white; } #player-status { width: 1fr; padding: 0 1; } #menu-label { width: 16; text-align: center; content-align: center middle; color: cyan; text-style: bold; } #map-status { width: 1fr; text-align: right; padding: 0 1; } #world { height: 1fr; background: black; color: white; overflow: hidden; } #controls { height: 3; border-top: solid white; padding: 0 1; color: #bfbfbf; } #log { height: 8; border-top: solid white; padding: 0 1; }"
    BINDINGS = [Binding('up','move(0,-1)','',show=False),Binding('down','move(0,1)','',show=False),Binding('left','move(-1,0)','',show=False),Binding('right','move(1,0)','',show=False),Binding('m','menu','',show=False),Binding('l','refresh_world','',show=False),Binding('n','nearby','',show=False),Binding('q','logout','',show=False)]
    def __init__(self, *, game_url=DEFAULT_GAME_URL):
        super().__init__()
        self.client = TuiClient(game_url=game_url)
        self.me_data = self.look_data = None
        self.event_cursor = 0
        self.move_pending = False
        self.pending_login_key = None
        self.worker_reward_value = 0
        self.session_generation = 0
        self._active_warp_prompt = None
        self.heartbeat_stop = threading.Event()
    def compose(self) -> ComposeResult:
        with Vertical(id='root'):
            with Horizontal(id='top'):
                yield Static('Not logged in', id='player-status')
                yield MenuLabel('MENU', id='menu-label')
                yield Static(format_map_header(None), id='map-status')
            yield WorldView(id='world')
            yield Static('Arrow keys: move   Click MENU/M: functions   L: look   N: nearby   Q: logout', id='controls')
            yield RichLog(id='log', wrap=True, markup=False, max_lines=300)
    def on_mount(self):
        # Cache widgets from the permanent App screen before any
        # ModalScreen is pushed. App.query_one() follows the current
        # screen, so querying while a modal is closing can otherwise
        # search the modal DOM and raise NoMatches.
        self.player_status_widget = self.query_one(
            '#player-status',
            Static,
        )
        self.map_status_widget = self.query_one(
            '#map-status',
            Static,
        )
        self.world_widget = self.query_one(
            '#world',
            WorldView,
        )
        self.log_widget = self.query_one(
            '#log',
            RichLog,
        )
        self.call_after_refresh(self.show_login)
    def show_login(self):
        self.push_screen(LoginScreen(), self._login_received)
    def _login_received(self, result):
        if result is None:
            self.exit()
            return
        if result.get('action') == 'create':
            self.push_screen(RegisterNameScreen(), self._register_name_received)
            return
        key = result.get('key', '')
        if not key:
            self.log_line('Login Key is required')
            self.show_login()
            return
        self.login_async(key)

    def _register_name_received(self, name):
        if name is None:
            self.show_login()
            return
        if not name:
            self.log_line('Character name is required')
            self.push_screen(RegisterNameScreen(), self._register_name_received)
            return
        self.register_async(name)

    @work(thread=True, exclusive=True, group='register')
    def register_async(self, name):
        try:
            result = self.client.register_key(name)
        except Exception as exc:
            self.call_from_thread(self._register_failed, str(exc))
            return
        self.call_from_thread(self._registration_created, result)

    def _register_failed(self, message):
        self.log_line('Registration failed: ' + message)
        self.show_login()

    def _registration_created(self, result):
        login_key = result.get('login_key')
        if not isinstance(login_key, str) or not login_key:
            self.log_line('Registration failed: Login Key was not returned')
            self.show_login()
            return
        self.pending_login_key = login_key
        self.push_screen(
            SaveKeyScreen(login_key),
            self._save_key_received,
        )

    def _save_key_received(self, confirmed):
        if not confirmed:
            self.pending_login_key = None
            self.log_line('Registration confirmation cancelled')
            self.show_login()
            return
        self.confirm_key_async(self.pending_login_key)

    @work(thread=True, exclusive=True, group='register-confirm')
    def confirm_key_async(self, login_key):
        try:
            confirm_result = self.client.confirm_key(login_key)
            self.event_cursor = int(
                confirm_result.get('event_cursor', 0)
            )
            me = self.client.me()
            look = self.client.look()
            reward = self.client.worker_reward()
            events = self.client.events(self.event_cursor)
        except Exception as exc:
            self.call_from_thread(self._register_failed, str(exc))
            return
        self.call_from_thread(self._registration_ready, me, look, reward, events)

    def _registration_ready(self, me, look, reward, events):
        self.session_generation += 1
        self.pending_login_key = None
        self.log_line('Account created and Login Key confirmed')
        self._apply_world(me, look, reward)
        self._apply_events(events)
        self._start_heartbeat()
    def log_line(self, text):
        self.log_widget.write(str(text))
    @work(thread=True, exclusive=True, group='login')
    def login_async(self, key):
        try:
            login_result = self.client.login(key)
            self.event_cursor = int(
                login_result.get('event_cursor', 0)
            )
            me = self.client.me()
            look = self.client.look()
            reward = self.client.worker_reward()
            events = self.client.events(self.event_cursor)
        except Exception as exc:
            self.call_from_thread(self._login_failed, str(exc)); return
        self.call_from_thread(self._login_ready, me, look, reward, events)
    def _login_failed(self, message):
        self.log_line('Login failed: ' + message); self.show_login()
    def _login_ready(self, me, look, reward, events):
        self.session_generation += 1
        self.log_line('Login successful')
        self._apply_world(me, look, reward)
        self._apply_events(events)
        self._start_heartbeat()
    def _start_heartbeat(self):
        self.heartbeat_stop.clear()
        threading.Thread(target=self._heartbeat_loop, daemon=True).start()
    def _heartbeat_loop(self):
        while not self.heartbeat_stop.wait(5):
            if self.client.online:
                try: self.client.heartbeat()
                except Exception as exc: self.call_from_thread(self.log_line, 'Heartbeat: ' + str(exc))
    def _apply_world(self, me, look, reward=None):
        self.me_data, self.look_data = me, look
        prompt,self._active_warp_prompt = warp_prompt_transition(
            self._active_warp_prompt,
            self.me_data,
        )
        if prompt:
            self.log_line(prompt)
        if reward is not None:
            self.worker_reward_value = int(
                reward.get('reward', 0)
            )
        self.player_status_widget.update(
            f"{me['name']}\n"
            f"Status: {me.get('form', me.get('state', '-'))}\n"
            f"DigiSoul: {me.get('soul', 0)}\n"
            f"Unclaimed Worker Reward: {self.worker_reward_value}"
        )
        self.map_status_widget.update(
            format_map_header(self.me_data)
        )
        self.world_widget.set_world(me, look)
    def _format_event(self, event):
        kind = str(event.get('kind', 'event'))
        message = event.get('message')
        data = event.get('data') or {}
        if kind == 'combat_started':
            return 'Combat started'
        if kind == 'auto_retreat_started':
            reason = data.get('reason') or 'automatic retreat'
            return 'Auto retreat: ' + str(reason).replace('_', ' ')
        if kind == 'escape_countdown_started':
            seconds = data.get('required_seconds')
            distance = data.get('distance')
            parts = ['Escape countdown started']
            if seconds is not None:
                parts.append(f'{seconds}s')
            if distance is not None:
                parts.append(f'distance {float(distance):.2f}')
            return ' | '.join(parts)
        if kind == 'combat_end':
            outcome = data.get('outcome', 'ended')
            return 'Combat ended: ' + str(outcome)
        if message:
            return str(message)
        if data:
            return kind.replace('_', ' ').title() + ': ' + str(data)
        return kind.replace('_', ' ').title()

    def _apply_events(self, result):
        events = result.get('events', [])
        if events:
            self.event_cursor = max(
                self.event_cursor,
                max(int(event.get('seq', 0)) for event in events),
            )
        formatted = [self._format_event(event) for event in events]
        for line in deduplicate_lines(formatted):
            self.log_line(line)
    def on_world_view_entity_selected(self, message):
        entity = message.entity
        self.push_screen(
            EntityMenuScreen(
                entity,
                self.client.player_id,
            ),
            lambda action: self._entity_action_selected(
                entity,
                action,
            ),
        )

    def _entity_action_selected(self, entity, action):
        if action:
            self.call_after_refresh(
                self._run_entity_action,
                entity,
                action,
            )

    def _run_entity_action(self, entity, action):
        entity_id = entity.get('id')
        if not entity_id:
            self.log_line('Selected entity has no actionable ID')
            return
        if action == 'inspect':
            self.entity_action_async(
                'inspect',
                {'id': entity_id},
                entity,
            )
        elif action == 'lock':
            self.entity_action_async(
                'lock',
                {'player_id': entity_id},
                entity,
            )
        elif action == 'aid':
            self.entity_action_async(
                'aid',
                {'id': entity_id, 'amount': 1},
                entity,
            )
        elif action == 'pickup':
            self.entity_action_async(
                'pickup',
                {'drop_id': entity_id},
                entity,
            )
        elif action == 'resource_inspect':
            self.entity_action_async(
                'resource_inspect',
                {'object_id': entity_id},
                entity,
            )
        elif action == 'harvest':
            self.harvest_async(entity)

    @work(thread=True, exclusive=True, group='harvest')
    def harvest_async(self, entity):
        generation = self.session_generation
        try:
            result = self.client.call(
                'harvest',
                {'object_id': entity['id']},
            )
            import time as _time
            _time.sleep(float(result['seconds']) + 0.35)
            if (
                generation != self.session_generation
                or not self.client.online
            ):
                return
            me = self.client.me()
            look = self.client.look()
            reward = self.client.worker_reward()
            events = self.client.events(self.event_cursor)
        except Exception as exc:
            if (
                generation != self.session_generation
                or not self.client.online
            ):
                return
            self.call_from_thread(
                self.log_line,
                'Harvest failed: ' + str(exc),
            )
            return
        if (
            generation != self.session_generation
            or not self.client.online
        ):
            return
        self.call_from_thread(
            self._harvest_ready,
            generation,
            me,
            look,
            reward,
            events,
        )

    def _harvest_ready(
        self,
        generation,
        me,
        look,
        reward,
        events,
    ):
        if (
            generation != self.session_generation
            or not self.client.online
        ):
            return
        self._apply_world(me, look, reward)
        self._apply_events(events)

    @work(thread=True, exclusive=True, group='entity-action')
    def entity_action_async(self, action, args, entity):
        try:
            result = self.client.call(action, args)
        except Exception as exc:
            self.call_from_thread(
                self.log_line,
                action + ' failed: ' + str(exc),
            )
            return
        self.call_from_thread(
            self._entity_action_ready,
            action,
            entity,
            result,
        )

    def _entity_action_ready(self, action, entity, result):
        self.log_line(
            f"{action} {entity.get('label')}: {result}"
        )
        if action in ('pickup', 'aid'):
            self.action_refresh_world()

    def action_move(self, dx, dy):
        if not self.client.online: self.log_line('Login first'); return
        if self.move_pending: return
        self.move_pending = True; self.move_async(dx, dy)
    @work(thread=True, exclusive=True, group='move')
    def move_async(self, dx, dy):
        try:
            result = self.client.move(dx, dy)
            me = self.client.me()
            look = self.client.look()
            reward = self.client.worker_reward()
            events = self.client.events(self.event_cursor)
        except Exception as exc: self.call_from_thread(self._move_failed,str(exc)); return
        self.call_from_thread(self._move_ready, result, me, look, reward, events)
    def _move_failed(self,message): self.move_pending=False; self.log_line('Move failed: '+message)
    def _move_ready(self, result, me, look, reward, events):
        self.move_pending = False
        self._apply_world(me, look, reward)
        self._apply_events(events)
        self.log_line(
            f"Moved to X={float(result['x']):.2f} "
            f"Y={float(result['y']):.2f}"
        )
    def action_refresh_world(self):
        if self.client.online: self.refresh_async()
    @work(thread=True, exclusive=True, group='refresh')
    def refresh_async(self):
        try:
            me = self.client.me()
            look = self.client.look()
            reward = self.client.worker_reward()
            events = self.client.events(self.event_cursor)
        except Exception as exc: self.call_from_thread(self.log_line,'Refresh failed: '+str(exc)); return
        self.call_from_thread(self._refresh_ready, me, look, reward, events)
    def _refresh_ready(self, me, look, reward, events):
        self._apply_world(me, look, reward)
        self._apply_events(events)
        self.log_line('World refreshed')
    def action_nearby(self):
        if self.client.online:
            self.nearby_async()

    @work(thread=True, exclusive=True, group='nearby')
    def nearby_async(self):
        try:
            result = self.client.nearby()
        except Exception as exc:
            self.call_from_thread(
                self.log_line,
                'Nearby failed: ' + str(exc),
            )
            return
        self.call_from_thread(self._nearby_ready, result)

    def _nearby_ready(self, result):
        if not isinstance(result, dict):
            self.log_line('Nearby: ' + str(result))
            return
        self.log_line(
            f"Nearby radius: {result.get('radius', '-')} | "
            f"Position: X={float(result.get('x', 0)):.2f} "
            f"Y={float(result.get('y', 0)):.2f}"
        )
        for group in ('players', 'objects', 'drops'):
            entries = result.get(group, [])
            if not entries:
                self.log_line(group.title() + ': none')
                continue
            for entry in entries:
                label = (
                    entry.get('name')
                    or entry.get('kind')
                    or entry.get('item')
                    or entry.get('id', '?')
                )
                distance = float(entry.get('distance', 0))
                direction = float(entry.get('direction_degrees', 0))
                self.log_line(
                    f"{group[:-1].title()} {label} | "
                    f"distance {distance:.2f} | "
                    f"direction {direction:.0f}°"
                )
    def action_menu(self): self.push_screen(MenuScreen(),self._menu_selected)
    def on_menu_label_pressed(self): self.action_menu()
    def _menu_selected(self, action):
        if action:
            self.call_after_refresh(
                self._run_menu_action,
                action,
            )

    def _run_menu_action(self, action):
        if action == 'status':
            self.log_line(format_character_status(self.me_data))
        elif action == 'map_info':
            for line in format_map_info(self.me_data):
                self.log_line(line)
        elif action in ('look', 'events'):
            self.action_refresh_world()
        elif action == 'nearby':
            self.action_nearby()
        elif action == 'inventory' and self.me_data:
            self.log_line(
                'Inventory: '
                + str(self.me_data.get('bag', {}))
            )
        elif action == 'jobs':
            self.simple_action_async('jobs', {})
        elif action == 'charge':
            self.simple_action_async('charge', {'amount': 1})
        elif action == 'claim_reward':
            self.claim_reward_async()
        elif action == 'logout':
            self.action_logout()
        elif action == 'quit':
            self.exit()
    @work(thread=True, exclusive=True, group='claim-reward')
    def claim_reward_async(self):
        try:
            result=self.client.claim_worker_reward()
            me=self.client.me()
            reward=self.client.worker_reward()
            look=self.client.look()
        except Exception as exc:
            self.call_from_thread(self.log_line,'Claim failed: '+str(exc)); return
        self.call_from_thread(self._claim_reward_ready,result,me,look,reward)

    def _claim_reward_ready(self,result,me,look,reward):
        self._apply_world(me,look,reward)
        self.log_line(
            f"Claimed {result['claimed']} DigiSoul from {result['item_count']} Worker jobs | "
            f"Balance: {result['balance']} | Remaining: {result['remaining']}"
        )

    @work(thread=True, exclusive=False)
    def simple_action_async(self,action,args):
        try: result=self.client.call(action,args)
        except Exception as exc: self.call_from_thread(self.log_line,action+' failed: '+str(exc)); return
        self.call_from_thread(self.log_line,action+': '+str(result))
    def action_logout(self):
        if self.client.online:
            # Invalidate background tasks immediately, before the network
            # logout request clears the token.
            self.session_generation += 1
            self.logout_async()
        else:
            self.show_login()
    @work(thread=True, exclusive=True, group='logout')
    def logout_async(self):
        try: self.client.logout()
        except Exception as exc: self.call_from_thread(self.log_line,'Logout failed: '+str(exc))
        self.call_from_thread(self._logout_ready)
    def _logout_ready(self):
        self.heartbeat_stop.set()
        self.event_cursor = 0
        self.worker_reward_value = 0
        self.me_data = None
        self.look_data = None
        self._active_warp_prompt = None
        self.player_status_widget.update('Not logged in')
        self.map_status_widget.update(format_map_header(None))
        self.world_widget.set_world(None, None)
        self.log_line('Logged out')
        self.call_after_refresh(self.show_login)
    def on_unmount(self):
        self.session_generation += 1
        self.heartbeat_stop.set()
        try:
            if self.client.online: self.client.logout()
            else: self.client.stop_worker()
        except Exception: pass
