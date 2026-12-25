"""One local supervisor per workspace; durable jobs still coordinate all workers."""
import atexit
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from django.conf import settings


class ServiceSupervisor:
    def __init__(self):
        self.directory = Path(settings.SCRAPER_LOG_ROOT)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.children = {}; self.handles = {}; self.stop_event = threading.Event()
        self.lock = None; self.thread = None

    def start(self):
        if not settings.SCRAPER_ENABLED or not settings.SCRAPER_AUTOSTART:
            return self
        self.lock = (self.directory / 'scraper-services.lock').open('a+b')
        self.lock.seek(0); self.lock.write(b'1'); self.lock.flush(); self.lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lock.close(); self.lock = None
            return self
        # Queue additions/recover committed work before starting network workers.
        from .intake import reconcile_additions
        try:
            reconcile_additions()
        except Exception:
            self.lock.close();self.lock=None
            raise
        atexit.register(self.close)
        self.thread = threading.Thread(target=self.monitor, name='aashraya-scraper-supervisor', daemon=True)
        self.thread.start()
        return self

    def monitor(self):
        commands = {
            'parser': ['-m', 'scraper.extractors.offline_worker'],
            'intake': ['backend/manage.py', 'scraper_intake'],
            'fetch': ['backend/manage.py', 'scraper_worker', '--queue', 'fetch'],
            'extract': ['backend/manage.py', 'scraper_worker', '--queue', 'extract'],
        }
        qwen_binary=settings.BASE_DIR/'.local'/'ollama'/'ollama.exe'
        if settings.QWEN_ENABLED:
            commands['model']=['backend/manage.py','scraper_worker','--queue','model']
            if qwen_binary.is_file():
                from .qwen_schemes import local_request
                try:local_request('/api/tags')
                except Exception:commands={'qwen_runtime':[],**commands}
        next_start = {}; failures = {}
        while not self.stop_event.is_set():
            health = {'supervisor_pid': os.getpid(), 'heartbeat': time.time(), 'services': {}}
            for name, arguments in commands.items():
                process = self.children.get(name)
                if process is not None and process.poll() is not None:
                    self.children.pop(name, None); process = None
                    if name in self.handles:self.handles.pop(name).close()
                    failures[name] = failures.get(name, 0) + 1
                    next_start[name] = time.monotonic() + min(60, 2 ** min(failures[name], 6))
                if process is None and time.monotonic() >= next_start.get(name, 0):
                    env = os.environ.copy()
                    env.update(PYTHONPATH=str(settings.BASE_DIR / 'backend'), PYTHONUNBUFFERED='1',
                        SCRAPER_AUTOSTART='false', SCRAPER_PARSER_MODE=settings.SCRAPER_PARSER_MODE,
                        SCRAPER_PARSER_ISOLATION=settings.SCRAPER_PARSER_ISOLATION,
                        SCRAPER_ARCHIVE_ROOT=str(settings.SCRAPER_ARCHIVE_ROOT), SCRAPER_IPC_ROOT=str(settings.SCRAPER_IPC_ROOT))
                    native_tesseract = settings.BASE_DIR / '.local' / 'tesseract' / 'tesseract.exe'
                    if native_tesseract.is_file():
                        env.setdefault('TESSERACT_CMD', str(native_tesseract))
                        env.setdefault('TESSDATA_PREFIX', str(native_tesseract.parent / 'tessdata'))
                    if name == 'parser':
                        env = {key: value for key, value in env.items() if key.upper() in {
                            'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PYTHONPATH', 'PYTHONUNBUFFERED',
                            'TESSERACT_CMD', 'TESSDATA_PREFIX', 'SCRAPER_ARCHIVE_ROOT', 'SCRAPER_IPC_ROOT'}}
                    executable=[sys.executable]+arguments
                    if name=='qwen_runtime':
                        env={key:value for key,value in env.items() if key.upper() in ['PATH','SYSTEMROOT','WINDIR','TEMP','TMP']}
                        env.update(OLLAMA_HOST=urlsplit(settings.QWEN_ENDPOINT).netloc,OLLAMA_MODELS=str(settings.BASE_DIR/'.local'/'ollama-models'),OLLAMA_NO_CLOUD='1')
                        executable=[str(qwen_binary),'serve']
                    log = (self.directory / f'scraper-{name}.log').open('ab', buffering=0)
                    self.handles[name] = log
                    try:
                        process = subprocess.Popen(executable, cwd=settings.BASE_DIR, env=env,
                            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                        self.children[name] = process
                    except OSError:
                        self.handles.pop(name).close()
                        next_start[name] = time.monotonic() + 30
                health['services'][name] = {'running': bool(process and process.poll() is None), 'pid': process.pid if process else None}
            target = self.directory / 'scraper-services.json'; temporary = target.with_suffix('.tmp')
            try:
                temporary.write_text(json.dumps(health), encoding='utf-8'); temporary.replace(target)
            except OSError:
                pass
            self.stop_event.wait(2)

    def close(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=3); self.thread = None
        for process in self.children.values():
            if process.poll() is None:
                process.terminate()
        deadline = time.monotonic() + 8
        for process in self.children.values():
            try:
                process.wait(timeout=max(.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                process.kill(); process.wait(timeout=3)
        self.children.clear()
        for handle in self.handles.values():
            handle.close()
        self.handles.clear()
        if self.lock:
            self.lock.close(); self.lock = None


def runtime_summary():
    if not settings.SCRAPER_ENABLED:
        return 'Scraper disabled by SCRAPER_ENABLED=false'
    try:
        status = json.loads((Path(settings.SCRAPER_LOG_ROOT) / 'scraper-services.json').read_text(encoding='utf-8'))
        if time.time() - status['heartbeat'] < 15:
            stopped = [name for name, process in status['services'].items() if not process['running']]
            return 'Scraper services running' if not stopped else 'Waiting for services: ' + ', '.join(stopped)
    except (OSError, ValueError, KeyError):
        pass
    return 'No local supervisor heartbeat. In Docker, check the scraper service containers.'
