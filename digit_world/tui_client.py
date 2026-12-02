"""HTTPS client and authenticated worker lifecycle for Digit World TUI."""

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request

from node_worker.worker_client import WorkerClient


DEFAULT_GAME_URL = "https://game.2in.xyz/game/"
DEFAULT_WORKER_URL = "https://game.2in.xyz/worker/"


class TuiClient:
    def __init__(
        self,
        *,
        game_url=DEFAULT_GAME_URL,
        worker_url=DEFAULT_WORKER_URL,
        timeout=15,
    ):
        self.game_url = game_url.rstrip('/') + '/'
        self.worker_url = worker_url.rstrip('/') + '/'
        self.timeout = float(timeout)
        self.token = ''
        self.player_id = None
        self.worker = None
        self._lock = threading.RLock()

    @property
    def online(self):
        return bool(self.token)

    def call(self, action, args=None, credential=None):
        endpoint = self.game_url + 'v1/command'
        payload = json.dumps(
            {'action': action, 'args': args or {}},
            separators=(',', ':'),
            allow_nan=False,
        ).encode('utf-8')
        token = self.token if credential is None else credential
        request = urllib.request.Request(
            endpoint,
            data=payload,
            headers={
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'User-Agent': 'DigitWorldTUI/0.1',
                'Authorization': 'Bearer ' + token,
            },
            method='POST',
        )
        try:
            response = urllib.request.urlopen(request, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            status = getattr(response, 'status', response.getcode())
            content_type = response.headers.get('Content-Type', '')
            raw = response.read()
        if not raw:
            raise ValueError(f'Empty response; HTTP {status}')
        text = raw.decode('utf-8', errors='replace')
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            preview = ' '.join(text[:200].split())
            raise ValueError(
                f'Non-JSON response; HTTP {status}; '
                f'Content-Type={content_type or "unknown"}; body={preview!r}'
            ) from exc
        if not isinstance(data, dict):
            raise ValueError('Invalid JSON response')
        if not data.get('ok'):
            raise ValueError(data.get('error', 'Request failed'))
        return data['result']

    def register_key(self, name):
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Character name is required')
        with self._lock:
            result = self.call(
                'key_register',
                {
                    'name': name.strip(),
                    'ack_key_loss': True,
                },
                '',
            )
            self.token = result['token']
            self.player_id = result['player_id']
            return result

    def confirm_key(self, login_key):
        if not self.token:
            raise ValueError('Pending registration session is unavailable')
        if not isinstance(login_key, str) or not login_key.strip():
            raise ValueError('Login Key is required')
        with self._lock:
            result = self.call(
                'key_confirm',
                {
                    'key': login_key.strip(),
                    'ack_saved': True,
                },
            )
            self.token = result['token']
            self.player_id = result['player_id']
            self._start_worker(result)
            return result

    def login(self, login_key):
        if not isinstance(login_key, str) or not login_key.strip():
            raise ValueError('Login Key is required')
        with self._lock:
            result = self.call(
                'key_login',
                {'key': login_key.strip()},
                '',
            )
            self.token = result['token']
            self.player_id = result['player_id']
            try:
                self._start_worker(result)
            except Exception:
                self.token = ''
                self.player_id = None
                raise
            return result

    def _start_worker(self, login_result):
        ticket = login_result.get('worker_ticket')
        player_id = login_result.get('player_id')
        if not isinstance(ticket, str) or not ticket:
            raise ValueError('Worker Ticket is unavailable')
        if not isinstance(player_id, str) or not player_id:
            raise ValueError('Worker identity is unavailable')
        suffix = hashlib.sha256(
            f'{player_id}:{time.time_ns()}'.encode('utf-8')
        ).hexdigest()[:16]
        self.worker = WorkerClient(
            central_url=self.worker_url,
            node_id='TUI-WORKER-' + suffix,
            worker_ticket=ticket,
            require_ticket=True,
            poll_interval=0.5,
        )
        return self.worker.start()

    def stop_worker(self):
        with self._lock:
            if self.worker is None:
                return None
            result = self.worker.stop()
            self.worker = None
            return result

    def logout(self):
        with self._lock:
            result = None
            if self.token:
                result = self.call('logout', {})
            self.stop_worker()
            self.token = ''
            self.player_id = None
            return result

    def heartbeat(self):
        return self.call('heartbeat', {})

    def me(self):
        return self.call('me', {})

    def look(self):
        return self.call('look', {})

    def nearby(self):
        return self.call('nearby', {})

    def events(self, after=0):
        return self.call('events', {'after': int(after)})

    def claim_worker_reward(self):
        if self.worker is None:
            raise ValueError('Worker session is unavailable')
        prepared=self.worker.prepare_reward_claim()
        if prepared.get('claimable',0)<=0:
            me=self.me()
            return {'claimed':0,'balance':me['soul'],'remaining':0,'item_count':0}
        applied=self.call('worker_reward_claim',{'voucher':prepared['voucher']})
        self.worker.finalize_reward_claim(applied['settlement_ack'])
        remaining=self.worker_reward().get('reward',0)
        return {
            'claimed': applied['claimed'],
            'balance': applied['balance'],
            'remaining': remaining,
            'item_count': len(applied['work_ids']),
        }

    def worker_reward(self):
        if self.worker is None:
            return {
                "player_id": self.player_id,
                "reward": 0,
                "accepted_work_count": 0,
            }
        return self.worker.get_reward()

    def move(self, dx, dy):
        return self.call('move', {'dx': float(dx), 'dy': float(dy)})
