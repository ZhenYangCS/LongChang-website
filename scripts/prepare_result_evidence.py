import argparse
import gzip
import hashlib
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

from package_replays import PRIVATE_TEXT
from prepare_data import SESSIONS, rows as read_rows

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
BASE = ROOT/'runs/main-15-20260930-022640-2180080'
SOURCE = SESSIONS
TURN_FIELDS = ('turn', 'note', 'act', 'outcome', 'observation', 'result_observation', 'raw')


def encode(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)+'\n').encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def public_session(session, anonymous):
    spec = session['scene_spec']
    meta = spec['metadata']
    clue, = meta['hints'].values()
    spec = dict(spec, metadata=dict(meta, hints={'guided': clue}))
    scene_hash = digest(json.dumps(spec, sort_keys=True, separators=(',', ':')).encode())
    session = dict(session, tell='free', prompt_policy='neutral_free_v1',
                   scene_spec=spec, scene_source_hash=scene_hash)
    if session.get('report_retry'):
        session['report_retry'] = {k: v for k, v in session['report_retry'].items() if k != 'source'}
    if anonymous:
        def redact(turn):
            if not turn.get('raw'):
                return turn
            raw = re.sub(r'https?://[^\s)\]]+', '[URL removed]', turn['raw'])
            raw = re.sub(r'\bZ\.ai\b', '[Address removed]', raw, flags=re.I)
            return dict(turn, raw=raw)

        session['turns'] = [redact(turn) for turn in session['turns']]
    return encode(session)


def source_path(row):
    directory = BASE/row['scene']
    model = next(f for f in directory.iterdir() if f.name.lower() == row['model'].lower())
    return model/f'r{row["repeat"]}'/row['tell']/'session.json'


def zip_member(archive, name, payload):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, payload, compresslevel=9)


INSTRUCTIONS = b"""LongChang main study

Each of 12 models explored 15 scenes three times under a 100-turn limit.
The 540 sessions include the normal control and all unsuccessful attempts.
The export uses the current free and guided labels for the exploration
condition and scene hint metadata. No hint was given in free exploration.
Each session.json contains the exploration prompt, scene definition,
recorded actions, observations and model report. Scene specifications
include reference laws and evaluation criteria. Results are reported
in aggregate on the project page.

The manifest lists the SHA-256 checksum of each exported session.
Local retry paths are omitted.
"""


def archive_run(complete, row, session_bytes, model, archive_name, site, anonymous):
    entry = dict(episode_id=row['episode_id'], scene=row['scene'], model=model, repeat=int(row['repeat']),
                 tell='free', protocol='neutral_free_v1', budget=100, control=row['control'] == 'True',
                 turns_used=int(row['turns_used']), session_sha256=digest(session_bytes),
                 session_file='session.json')
    if not anonymous:
        (site/archive_name).parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(site/archive_name, 'w') as single:
            zip_member(single, 'session.json', session_bytes)
            zip_member(single, 'manifest.json', encode(dict(schema_version=3, scope='Single main-study run', runs=[entry])))
            zip_member(single, 'verify.py', (SITE/'scripts/verify_result_archive.py').read_bytes())
    entry['session_file'] = f'{model.lower()}/{row["scene"][:2]}/r{row["repeat"]}/session.json'
    zip_member(complete, entry['session_file'], session_bytes)
    return entry


def parse_report(value):
    if not isinstance(value, str):
        return value
    text = value.strip()
    match = re.fullmatch(r'```(?:json|text)?[ \t]*\r?\n([\s\S]*?)\r?\n```', text, re.I)
    return json.loads(match[1].strip() if match else text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--anonymous-site', type=Path)
    args = parser.parse_args()
    anonymous = args.anonymous_site is not None
    site = args.anonymous_site.resolve() if anonymous else SITE
    rows = read_rows(SOURCE)
    assert len(rows) == len({row['episode_id'] for row in rows}) == 540
    paper = json.loads((site/'data/paper.js').read_text().removeprefix('window.LONGCHANG = ').rstrip(';\n'))
    models = {model['name'].lower(): model for model in paper['models']}
    output = site/'data/result-evidence'
    (output/'records').mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    entries = []
    record_bytes = 0
    total_turns = 0
    archive = 'downloads/longchang-main-study-json.zip'
    with zipfile.ZipFile(site/archive, 'w') as complete:
        for row in rows:
            raw = source_path(row).read_bytes()
            assert digest(raw) == row['session_sha256']
            session = json.loads(raw)
            assert session['episode_id'] == row['episode_id'] and session['scene'] == row['scene']
            assert session['model'].lower() == row['model'].lower() and session['budget'] == 100
            assert session['tell'] == row['tell'] and session['prompt_policy'] == row['protocol']
            session_bytes = public_session(session, anonymous)
            if PRIVATE_TEXT.search(session_bytes.decode()):
                raise ValueError(f'Private metadata in run {row["episode_id"]}')
            model = models[row['model'].lower()]
            scene = row['scene'][:2]
            run_archive = f'downloads/result-json/{model["name"].lower()}/{scene}-r{row["repeat"]}.zip'
            entries.append(archive_run(complete, row, session_bytes, model['name'], run_archive, site, anonymous))
            report = parse_report(session['report'])
            recorded = json.loads(session_bytes)['turns'] if anonymous else session['turns']
            turns = [{key: turn.get(key) for key in TURN_FIELDS} for turn in recorded]
            turn_ids = {turn['turn'] for turn in turns}
            for conclusion in report['conclusions']:
                assert set(conclusion.get('evidence_turns', [])) <= turn_ids
            record = dict(episode_id=row['episode_id'], report=session['report'], turns=turns)
            record_payload = encode(record)
            record_name = f'data/result-evidence/records/{row["episode_id"]}.json.gz'
            record_path = site/record_name
            if not record_path.exists() or gzip.decompress(record_path.read_bytes()) != record_payload:
                record_path.write_bytes(gzip.compress(record_payload, compresslevel=9, mtime=0))
            total_turns += len(turns)
            record_bytes += record_path.stat().st_size
            entry = dict(id=row['episode_id'], repeat=int(row['repeat']), report=report,
                         turn_count=len(turns), record=record_name, session_sha256=digest(session_bytes),
                         record_sha256=digest(record_payload))
            if not anonymous:
                entry['archive'] = run_archive
            groups[(model['name'], scene)].append(entry)
        manifest = dict(schema_version=3, scope='Complete main study', episodes=len(entries),
                        models=sorted({entry['model'] for entry in entries}),
                        scenes=sorted({entry['scene'] for entry in entries}), repeats=[1, 2, 3], runs=entries)
        if anonymous:
            manifest['anonymized'] = True
        else:
            manifest['source_index_sha256'] = digest(SOURCE.read_bytes())
        zip_member(complete, 'manifest.json', encode(manifest))
        zip_member(complete, 'README.txt', INSTRUCTIONS)
        if not anonymous:
            zip_member(complete, 'verify.py', (SITE/'scripts/verify_result_archive.py').read_bytes())
    for (name, scene), runs in groups.items():
        assert sorted(run['repeat'] for run in runs) == [1, 2, 3]
        folder = output/name.lower()
        folder.mkdir(exist_ok=True)
        (folder/f'{scene}.json').write_bytes(encode(dict(model=name, scene=scene, runs=sorted(runs, key=lambda run: run['repeat']))))
    assert len(rows) == 540 and len(groups) == 180 and total_turns == 30223
    path = site/archive
    assert path.stat().st_size < 100_000_000
    download = dict(path=archive, bytes=path.stat().st_size, sha256=digest(path.read_bytes()))
    manifest = dict(episodes=len(rows), model_scenes=len(groups), turns=total_turns,
                    compressed_record_bytes=record_bytes, archive=download,
                    paths=[f'{model.lower()}/{scene}.json' for model, scene in sorted(groups)])
    if anonymous:
        index = site/'index.html'
        html, count = re.subn(r'data-local-download data-bytes="[0-9]+" data-sha256="[0-9a-f]+"',
                              f'data-local-download data-bytes="{download["bytes"]}" data-sha256="{download["sha256"]}"',
                              index.read_text())
        assert count == 1
        index.write_text(html)
    else:
        manifest['source_sha256'] = digest(SOURCE.read_bytes())
    (output/'manifest.json').write_bytes(encode(manifest))
    print(f'Exported {len(rows)} reports, {len(groups)} model/scene groups and {total_turns:,} turns.')


if __name__ == '__main__':
    main()
