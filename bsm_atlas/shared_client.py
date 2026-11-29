"""Multiplex isolated, ephemeral paper turns over one owned Codex app server.

No API key, persistent thread, prompt log, or raw response log is created.
"""
from concurrent.futures import Future
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

MODEL = 'gpt-6-luna'
FEATURES = ('shell_tool', 'apps', 'hooks', 'multi_agent', 'remote_plugin', 'memories', 'goals')


class ClientError(RuntimeError):
    pass


def server_config(reasoning="medium", *, model=MODEL, browsing=False):
    if reasoning not in ("low", "medium", "high"):
        raise ValueError("Unsupported reasoning effort")
    if not isinstance(model, str) or not model.strip():
        raise ValueError('An explicit nonempty model identifier is required')
    return {'model': model, 'model_reasoning_effort': reasoning,
            'model_context_window': 500000, 'model_auto_compact_token_limit': 475000,
            'web_search': 'live' if browsing else 'disabled', 'approval_policy': 'never',
            'sandbox_mode': 'read-only', 'forced_login_method': 'chatgpt',
            'thread_unload_delay_secs': 0,
            **{'features.'+feature: False for feature in FEATURES}}


class SharedClient:
    def __init__(self, executable, *, reasoning="medium", model=MODEL, browsing=False):
        self.reasoning = reasoning
        self.model = model
        self.browsing = browsing
        self.temporary = tempfile.TemporaryDirectory(prefix='atlas-shared-client-', dir='/private/tmp')
        self.home = Path(self.temporary.name)
        self.home.chmod(0o700)
        self.process = None
        self.lock = threading.RLock()
        self.write_lock = threading.Lock()
        self.pending = {}
        self.inboxes = {}
        self.next_id = 0
        self.failure = None
        try:
            auth = Path.home()/'.codex/auth.json'
            if not auth.is_file():
                raise ClientError('Existing Codex login file unavailable; no login or billing change attempted')
            (self.home/'auth.json').symlink_to(auth)
            env = os.environ.copy()
            env['CODEX_HOME'] = str(self.home)
            for key in ('OPENAI_API_KEY', 'CODEX_API_KEY'):
                env.pop(key, None)
            command = [str(executable), 'app-server']
            for key, value in server_config(reasoning, model=model, browsing=browsing).items():
                command += ['-c', key+'='+json.dumps(value)]
            self.process = subprocess.Popen(command, cwd=self.home, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding='utf-8', start_new_session=True, bufsize=1)
            self.reader = threading.Thread(target=self._read, daemon=True, name='atlas-protocol-reader')
            self.reader.start()
            self.request('initialize', {'clientInfo': {'name': 'bsm-atlas-harvest', 'version': '1.0.0'}})
            self._send({'method': 'initialized'})
            account = self.request('account/read', {'refreshToken': False})
            if (account.get('account') or {}).get('type') != 'chatgpt':
                raise ClientError('Existing ChatGPT authentication required; API billing not enabled')
        except BaseException:
            self.close()
            raise

    def _send(self, message):
        with self.write_lock:
            if self.failure:
                raise ClientError(self.failure)
            try:
                self.process.stdin.write(json.dumps(message, ensure_ascii=False)+'\n')
                self.process.stdin.flush()
            except (OSError, ValueError) as error:
                raise ClientError('Shared client connection closed') from error

    def request(self, method, params, timeout=45):
        with self.lock:
            self.next_id += 1
            number = self.next_id
            future = Future()
            self.pending[number] = future
        try:
            self._send({'id': number, 'method': method, 'params': params})
            return future.result(timeout=timeout)
        finally:
            with self.lock:
                self.pending.pop(number, None)

    def _read(self):
        try:
            for line in self.process.stdout:
                event = json.loads(line)
                if 'id' in event and 'method' not in event:
                    with self.lock:
                        future = self.pending.get(event['id'])
                    if future is not None and not future.done():
                        if 'error' in event:
                            future.set_exception(ClientError(json.dumps(event['error'])))
                        else:
                            future.set_result(event.get('result', {}))
                    continue
                # A model must never receive permission/tool interaction from this transport.
                if 'id' in event:
                    self._send({'id': event['id'], 'error': {'code': -32601,
                                'message': 'Tool use is disabled for atlas extraction'}})
                    continue
                method = event.get('method', '')
                if method not in ('turn/completed', 'item/completed', 'thread/tokenUsage/updated', 'error'):
                    continue
                params = event.get('params', {})
                with self.lock:
                    inbox = self.inboxes.get(params.get('threadId'))
                if inbox is not None:
                    inbox.put((method, params))
            raise ClientError('Shared app server exited')
        except BaseException as error:
            with self.lock:
                self.failure = str(error)
                for future in self.pending.values():
                    if not future.done():
                        future.set_exception(ClientError(self.failure))
                for inbox in self.inboxes.values():
                    inbox.put(('connection_failed', {'message': self.failure}))

    def extract(self, message, schema, *, timeout=900, tool_log=None):
        model = getattr(self, 'model', MODEL)
        thread_id = None
        turn_id = None
        finished = False
        inbox = queue.Queue()
        usage = None
        texts = []
        try:
            started = self.request('thread/start', {'model': model, 'cwd': str(self.home),
                'approvalPolicy': 'never', 'sandbox': 'read-only', 'ephemeral': True})
            thread = started['thread']
            thread_id = thread['id']
            if thread.get('ephemeral') is not True or thread.get('path'):
                raise ClientError('Server did not honor ephemeral paper isolation')
            with self.lock:
                self.inboxes[thread_id] = inbox
            turn = self.request('turn/start', {'threadId': thread_id,
                'input': [{'type': 'text', 'text': message}], 'model': model,
                'effort': getattr(self, 'reasoning', 'medium'), 'outputSchema': schema, 'serviceTierForTurn': 'default'})
            turn_id = turn['turn']['id']
            deadline = time.monotonic()+timeout
            while True:
                remaining = deadline-time.monotonic()
                if remaining <= 0:
                    raise TimeoutError('Paper turn exceeded '+str(timeout)+' seconds; no automatic retry')
                try:
                    method, params = inbox.get(timeout=remaining)
                except queue.Empty as error:
                    raise TimeoutError('Paper turn timed out; no automatic retry') from error
                if method == 'connection_failed':
                    raise ClientError(params['message'])
                if method == 'thread/tokenUsage/updated':
                    usage = params.get('tokenUsage', {}).get('total')
                elif method == 'item/completed':
                    item = params.get('item', {})
                    if item.get('type') == 'agentMessage':
                        if item.get('phase') in (None, 'final_answer'):
                            texts.append(item.get('text', ''))
                    elif item.get('type') == 'webSearch' and getattr(self, 'browsing', False):
                        if tool_log is not None:
                            tool_log.append(item)
                    elif item.get('type') not in ('userMessage', 'reasoning', 'contextCompaction'):
                        raise ClientError('Unexpected tool or non-text item: '+str(item.get('type')))
                elif method == 'error':
                    # Transient server retries are observed; the terminal status owns failure.
                    if not params.get('willRetry', False):
                        raise ClientError(json.dumps(params.get('error', params)))
                elif method == 'turn/completed':
                    final = params['turn']
                    if final.get('status') != 'completed':
                        raise ClientError('Paper turn '+str(final.get('status'))+': '+json.dumps(final.get('error')))
                    if not texts:
                        raise ClientError('Completed turn returned no final message')
                    finished = True
                    raw = texts[-1]
                    return json.loads(raw), usage, raw
        finally:
            if thread_id is not None:
                if turn_id is not None and not finished:
                    try:
                        self.request('turn/interrupt', {'threadId': thread_id, 'turnId': turn_id}, timeout=5)
                    except Exception:
                        pass
                try:
                    self.request('thread/unsubscribe', {'threadId': thread_id}, timeout=10)
                except Exception:
                    pass
                with self.lock:
                    self.inboxes.pop(thread_id, None)

    def close(self):
        if self.process is not None:
            try:
                self.process.stdin.close()
                self.process.wait(timeout=10)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                if self.process.poll() is None:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait()
        if hasattr(self, 'temporary'):
            self.temporary.cleanup()
