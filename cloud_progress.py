"""Publish an allowlisted task snapshot to an isolated status branch."""
import base64
import json
import os
import threading
import time
from datetime import datetime, timezone
import requests


class Progress:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.data = dict(run_id=os.environ.get('GITHUB_RUN_ID'), state='starting', completed=0, failed=0, skipped=0)
        self.url = 'https://api.github.com/repos/' + os.environ['GITHUB_REPOSITORY']
        self.headers = {'Authorization': 'Bearer ' + os.environ['PROGRESS_TOKEN'], 'Accept': 'application/vnd.github+json'}
        self.path = '/contents/runs/' + self.data['run_id'] + '.json'
        self.sha = None
        ref = self.request('GET', '/git/ref/heads/cloud-progress')
        if ref.status_code == 404:
            head = self.request('GET', '/git/ref/heads/main')
            head.raise_for_status()
            created = self.request('POST', '/git/refs', json={'ref': 'refs/heads/cloud-progress', 'sha': head.json()['object']['sha']})
            if created.status_code != 422:
                created.raise_for_status()
        else:
            ref.raise_for_status()
        previous = self.request('GET', self.path + '?ref=cloud-progress')
        if previous.ok:
            self.sha = previous.json()['sha']
        self.publish()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def request(self, method, path, **kwargs):
        return requests.request(method, self.url + path, headers=self.headers, timeout=20, **kwargs)

    def update(self, **values):
        with self.lock:
            self.data.update(values)

    def publish(self):
        with self.lock:
            snapshot = dict(self.data, updated_at=datetime.now(timezone.utc).isoformat())
        payload = dict(message='Update task progress', branch='cloud-progress', content=base64.b64encode(json.dumps(snapshot, ensure_ascii=False).encode()).decode())
        if self.sha:
            payload['sha'] = self.sha
        response = self.request('PUT', self.path, json=payload)
        response.raise_for_status()
        self.sha = response.json()['content']['sha']

    def loop(self):
        while not self.stop.wait(30):
            try:
                self.publish()
            except Exception:
                print('进度回传失败，将在下次更新重试', flush=True)

    def close(self, state):
        self.stop.set()
        self.thread.join(timeout=25)
        self.update(state=state)
        self.publish()


def install_video_progress(progress):
    import api.base as base
    original = base.tqdm

    class ReportingBar(original):
        def refresh(self, *args, **kwargs):
            progress.update(video_seconds=int(self.n), video_total=int(self.total or 0))
            return super().refresh(*args, **kwargs)

    base.tqdm = ReportingBar

