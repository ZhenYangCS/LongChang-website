import json
import math
import os
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from random import SystemRandom
import re
import sys
from http.client import HTTPException
import time
from copy import deepcopy
import urllib.error
import urllib.request
from pathlib import Path

@dataclass(frozen=True)
class Settings:
    model: str | None = None
    judge_model: str | None = None
    generator_model: str | None = None
    review_model: str | None = None
    compact_threshold: int | None = None
    scene_compact_threshold: int | None = None
    reference_preprocess: bool = True
    reference_max_bytes: int = 65536
    report_attempts: int = 3
    judge_attempts: int = 3
    scene_attempts: int | None = None
    api: dict = field(default_factory=lambda: dict(base=None, key=None, extra={}, timeout=300.0, max_attempts=None))
    responses_extra: dict | None = None

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env

        def integer(name, default, minimum=1, optional=False):
            raw = str(env.get(name, default)).strip()
            if optional and not raw:
                return None
            if not raw.isdigit() or int(raw) < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
            return int(raw)

        def object_value(name):
            value = json.loads(env.get(name) or '{}')
            if not isinstance(value, dict):
                raise ValueError(f"{name} must be a JSON object")
            return value

        enabled = env.get('REFERENCE_PREPROCESS', '1')
        if enabled not in {'0', '1'}:
            raise ValueError('REFERENCE_PREPROCESS must be 0 or 1')
        timeout = float(env.get('API_TIMEOUT_SECONDS', 300))
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('API_TIMEOUT_SECONDS must be positive and finite')
        judge = env.get('JUDGE_MODEL') or None
        return cls(model=env.get('MODEL') or None, judge_model=judge,
                   generator_model=env.get('GENERATOR_MODEL') or None,
                   review_model=env.get('BUILD_REVIEW_MODEL') or judge,
                   compact_threshold=integer('COMPACT_THRESHOLD', '', 1000, optional=True),
                   scene_compact_threshold=integer('SCENE_COMPACT_THRESHOLD', '', 1000, optional=True),
                   reference_preprocess=enabled == '1',
                   reference_max_bytes=integer('REFERENCE_MAX_BYTES', 65536, 8192) if enabled == '1' else 65536,
                   report_attempts=integer('REPORT_MAX_ATTEMPTS', 3),
                   judge_attempts=integer('JUDGE_MAX_ATTEMPTS', 3),
                   scene_attempts=integer('SCENE_MAX_ATTEMPTS', '', optional=True),
                   api=dict(base=env.get('BASE_URL'), key=env.get('API_KEY'), extra=object_value('EXTRA_BODY'),
                            timeout=timeout, max_attempts=integer('API_MAX_ATTEMPTS', '', optional=True)),
                   responses_extra=object_value('RESPONSES_EXTRA_BODY') if env.get('RESPONSES_EXTRA_BODY') else None)

    def public(self):
        return dict(judge_model=self.judge_model, generator_model=self.generator_model,
                    review_model=self.review_model, compact_threshold=self.compact_threshold,
                    scene_compact_threshold=self.scene_compact_threshold,
                    report_attempts=self.report_attempts, judge_attempts=self.judge_attempts, scene_attempts=self.scene_attempts,
                    reference_preprocess=self.reference_preprocess, reference_max_bytes=self.reference_max_bytes,
                    api=deepcopy({k: v for k, v in self.api.items() if k not in {'base', 'key'}}),
                    responses_extra=deepcopy(self.responses_extra))


def write_log(message, directory=None, *, label="", started=None, progress=None):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{label or 'API'}]"
    if started is not None:
        elapsed = time.monotonic() - started
        line += f" 已运行={elapsed:.1f}s"
        if progress is not None:
            done, total = progress["done"], progress["total"]
            eta = f"{elapsed * max(0, total - done) / done:.1f}s" if done else "估算中"
            line += f" 预计剩余≈{eta}"
    line += f" | {message}"
    if directory is not None:
        with (Path(directory) / "run.log").open("a", encoding="utf-8") as output:
            output.write(line + "\n")
    else:
        print(line, file=sys.stderr, flush=True)



class PermanentAPIError(RuntimeError):

    def __init__(self, message, *, raw_response=None, response=None, finish_reason=None):
        super().__init__(message)
        self.raw_response = raw_response
        self.details = {key: response[key] for key in ("id", "status", "usage", "incomplete_details")
                        if response and key in response}
        if finish_reason is not None:
            self.details['finish_reason'] = finish_reason


def retry(func, *args, max_attempts=None, log=None, **kwargs):
    if max_attempts is not None and (type(max_attempts) is not int or max_attempts < 1):
        raise ValueError("max_attempts must be a positive integer or None")
    attempt, delay = 0, 2
    while True:
        try:
            return func(*args, **kwargs)
        except (urllib.error.URLError, TimeoutError, ConnectionError, HTTPException, PermanentAPIError) as error:
            wait = delay
            permanent_http = False
            if isinstance(error, urllib.error.HTTPError):
                try:
                    payload = decode_json(error.read())
                    detail = payload.get("error", payload)
                    if isinstance(detail, dict):
                        detail = detail.get("message") or detail.get("code")
                    if detail:
                        error.msg = " ".join(str(detail).split())[:800]
                except (ValueError, AttributeError, TypeError):
                    pass
                permanent_http = 400 <= error.code < 500 and error.code not in {408, 409, 425, 429}
                header = (error.headers or {}).get("Retry-After")
                try:
                    after = float(header)
                except (TypeError, ValueError):
                    try:
                        after = parsedate_to_datetime(header).timestamp() - time.time()
                    except (TypeError, ValueError, OverflowError):
                        after = None
                if after is not None and math.isfinite(after) and after >= 0:
                    wait = max(wait, after)
                elif error.code == 429:
                    wait = max(wait, 60)
            attempt += 1
            stop = permanent_http or max_attempts is not None and attempt >= max_attempts
            if not stop:
                wait += SystemRandom().uniform(0, min(5, wait / 10))
            (log or write_log)(f"ERROR API第{attempt}/{max_attempts or '不限'}次失败：{type(error).__name__}: {error}；"
                               + ("停止重试" if stop else f"{wait:.1f}秒后重试"))
            if stop:
                if isinstance(error, urllib.error.HTTPError):
                    raise PermanentAPIError(f"HTTP {error.code}: {error.reason}") from error
                raise
            time.sleep(wait)
            delay = min(delay * 2, 120)


def _request(endpoint, body, options, log, parse=None):
    if not options['base'] or not options['key'] or not body.get('model'):
        raise ValueError("API calls require a model, BASE_URL and API_KEY")
    request = urllib.request.Request(
        options['base'].rstrip('/') + endpoint,
        data=json.dumps(body, allow_nan=False).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Authorization': f"Bearer {options['key']}"})

    def send():
        with urllib.request.urlopen(request, timeout=options['timeout']) as response:
            raw = response.read().decode('utf-8')
        try:
            if endpoint == '/chat/completions' and raw.lstrip().startswith('data:'):
                lines = [line.strip() for line in raw.splitlines() if line.strip()]
                if all(line.startswith('data:') for line in lines):
                    packets = [line[5:].strip() for line in lines]
                    if packets[-1] == '[DONE]':
                        chunks = [decode_json(packet) for packet in packets[:-1]]
                        if chunks and all(isinstance(c, dict) and c.get('object') == 'chat.completion.chunk'
                                          and c.get('choices') == [] and 'error' not in c for c in chunks):
                            raise PermanentAPIError('API response contains no text', response=chunks[-1], raw_response=raw)
            response = decode_json(raw)
            if not isinstance(response, dict):
                raise ValueError("Expected an API response object")
        except ValueError as error:
            raise PermanentAPIError(f"Invalid API response: {error}", raw_response=raw) from error
        return parse(response) if parse is not None else response

    return retry(send, max_attempts=options['max_attempts'], log=log)


_DEFAULT = object()


def call_api(messages, model=None, base=None, key=None, extra=None, *,
             timeout=None, max_attempts=_DEFAULT, log=None, settings=None):
    settings = settings or Settings.from_env()
    options = {**settings.api, **{k: v for k, v in dict(base=base, key=key, timeout=timeout).items() if v is not None}}
    if max_attempts is not _DEFAULT:
        options['max_attempts'] = max_attempts
    extra = options['extra'] if extra is None else (decode_json(extra) if isinstance(extra, str) else extra)

    def text_response(response):
        try:
            choice = response['choices'][0]
            content = choice['message']['content']
        except (KeyError, IndexError, TypeError) as error:
            raise PermanentAPIError(f"Invalid Chat response: {error}", response=response,
                                    raw_response=json.dumps(response, ensure_ascii=False)) from error
        finish = choice.get('finish_reason')
        if finish not in (None, 'stop'):
            raise PermanentAPIError(f"API response incomplete: finish_reason={finish}", finish_reason=finish,
                                    raw_response=content if isinstance(content, str) else json.dumps(response, ensure_ascii=False),
                                    response=response)
        if not isinstance(content, str) or not content.strip():
            raise PermanentAPIError('Invalid Chat response: API response contains no text', response=response,
                                    raw_response=json.dumps(response, ensure_ascii=False))
        return content

    return _request('/chat/completions', {**extra, 'model': model or settings.model,
                    'messages': messages, 'stream': False, 'n': 1}, options, log, parse=text_response)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"Non-finite JSON value: {value}")


def decode_json(text):
    return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)


def unwrap_fence(text):
    text = text.strip()
    match = re.fullmatch(r"```(?:json|text)?[ \t]*\r?\n([\s\S]*?)\r?\n```", text, re.I)
    return match[1].strip() if match else text


def reply_json(text):
    return decode_json(unwrap_fence(text))
