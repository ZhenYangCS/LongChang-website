import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def verify(read):
    manifest = json.loads(read('manifest.json'))
    assert manifest['schema_version'] == 3
    seen, groups = set(), Counter()
    run_fields = {'episode_id', 'scene', 'model', 'repeat', 'tell', 'protocol', 'budget',
                  'control', 'turns_used', 'session_sha256', 'session_file'}
    turns = 0
    for run in manifest['runs']:
        episode = run['episode_id']
        assert episode not in seen, f'Duplicate episode: {episode}'
        seen.add(episode)
        assert set(run) == run_fields
        name = run['session_file']
        expected = f"{run['model'].lower()}/{run['scene'][:2]}/r{run['repeat']}/session.json"
        assert name == (expected if manifest['scope'] == 'Complete main study' else 'session.json')
        payload = read(name)
        assert hashlib.sha256(payload).hexdigest() == run['session_sha256'], f'Hash mismatch: {episode}'
        session = json.loads(payload)
        assert session['episode_id'] == episode
        assert session['model'].lower() == run['model'].lower() and session['scene'] == run['scene']
        assert session['tell'] == run['tell'] == 'free' and session['budget'] == int(run['budget'])
        assert session['prompt_policy'] == run['protocol'] == 'neutral_free_v1'
        assert 'source' not in (session.get('report_retry') or {})
        assert set(session['scene_spec']['metadata']['hints']) == {'guided'}
        scene = json.dumps(session['scene_spec'], sort_keys=True, separators=(',', ':')).encode()
        assert hashlib.sha256(scene).hexdigest() == session['scene_source_hash']
        assert run['control'] == (run['scene'][:2] == '01')
        assert len(session['turns']) == int(run['turns_used'])
        turns += len(session['turns'])
        groups[(run['model'], run['scene'], int(run['repeat']))] += 1
    if manifest['scope'] == 'Complete main study':
        assert len(seen) == manifest['episodes'] == 540
        assert len(manifest['models']) == 12 and len(manifest['scenes']) == 15
        assert manifest['repeats'] == [1, 2, 3]
        expected = {(model, scene, repeat) for model in manifest['models']
                    for scene in manifest['scenes'] for repeat in manifest['repeats']}
        assert set(groups) == expected and all(count == 1 for count in groups.values())
        assert turns == 30223
    else:
        assert manifest['scope'] == 'Single main-study run' and len(seen) == 1
    print(f'Verified session hashes and coverage for {len(seen)} runs and {turns:,} turns.')


def main():
    parser = argparse.ArgumentParser(description='Verify an extracted LongChang JSON archive using only the standard library.')
    parser.add_argument('directory', nargs='?', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    verify(lambda name: (args.directory/name).read_bytes())


if __name__ == '__main__':
    main()
