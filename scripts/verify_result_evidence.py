import argparse
import gzip
import hashlib
import json
import zipfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from verify_result_archive import verify as verify_archive
from prepare_result_evidence import SOURCE, source_path, public_session, parse_report
from prepare_data import main_episodes

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
DATA = SITE/'data/result-evidence'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:8765')
    args = parser.parse_args()
    source = {row['episode_id']:row for row in main_episodes()}
    manifest = json.loads((DATA/'manifest.json').read_text())
    assert 'judges' not in manifest
    assert manifest['source_sha256'] == hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    paper = json.loads((SITE/'data/paper.js').read_text().removeprefix('window.LONGCHANG = ').rstrip(';\n'))
    models = {model['name']:model for model in paper['models']}
    seen = set()
    turns = 0
    for path in manifest['paths']:
        group = json.loads((DATA/path).read_text())
        assert set(group) == {'model', 'scene', 'runs'}
        assert [run['repeat'] for run in group['runs']] == [1,2,3]
        for run in group['runs']:
            row = source[run['id']]
            assert run['id'] not in seen
            seen.add(run['id'])
            assert row['scene'][:2] == group['scene']
            assert row['model'].lower() == group['model'].lower()
            assert run['repeat'] == int(row['repeat'])
            assert set(run) == {'id', 'repeat', 'report', 'turn_count', 'record', 'archive',
                                'record_sha256', 'session_sha256'}
            payload = gzip.decompress((SITE/run['record']).read_bytes())
            assert hashlib.sha256(payload).hexdigest() == run['record_sha256']
            record = json.loads(payload)
            assert record['episode_id'] == run['id']
            assert len(record['turns']) == run['turn_count']
            actual = {turn['turn'] for turn in record['turns']}
            assert len(actual) == len(record['turns'])
            for claim in run['report']['conclusions']:
                assert set(claim['evidence_turns']) <= actual
            turns += len(record['turns'])
            raw = source_path(row).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == row['session_sha256']
            session = json.loads(raw)
            assert hashlib.sha256(public_session(session,False)).hexdigest() == run['session_sha256']
            assert run['report'] == parse_report(session['report'])
            assert record['report'] == session['report']
            fields = ('turn','note','act','outcome','observation','result_observation','raw')
            assert record['turns'] == [{key:turn.get(key) for key in fields} for turn in session['turns']]
        model = models[group['model']]
        originals = [source[run['id']] for run in group['runs']]
        if group['scene'] == '01':
            assert round(sum(run['R'] for run in originals),2) == model['R']
        else:
            for key in ['D','C','S']:
                assert round(100*sum(run[key] for run in originals)/3,1) == model['scenes'][group['scene']][key]
    assert len(seen) == 540 and len(manifest['paths']) == 180 and turns == 30223
    print('PASS: all 540 reports and 30,223 turns match the source. Scene and control averages match the paper.', flush=True)
    archive_path = SITE/manifest['archive']['path']
    assert archive_path.stat().st_size == manifest['archive']['bytes']
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == manifest['archive']['sha256']
    with zipfile.ZipFile(archive_path) as archive:
        verify_archive(archive.read)
        index = json.loads(archive.read('manifest.json'))
        assert index['source_index_sha256'] == manifest['source_sha256']
        assert {run['episode_id'] for run in index['runs']} == seen
        entries = {run['episode_id']: run for run in index['runs']}
        assert len(archive.namelist()) == 543
        assert set(archive.namelist()) == {'manifest.json', 'README.txt', 'verify.py',
                                           *(run['session_file'] for run in entries.values())}
        assert archive.read('verify.py') == (SITE/'scripts/verify_result_archive.py').read_bytes()
    for path in manifest['paths']:
        group = json.loads((DATA/path).read_text())
        for run in group['runs']:
            with zipfile.ZipFile(SITE/run['archive']) as archive:
                assert hashlib.sha256(archive.read('session.json')).hexdigest() == run['session_sha256']
                assert set(archive.namelist()) == {'session.json','manifest.json','verify.py'}
                entry = json.loads(archive.read('manifest.json'))['runs'][0]
                assert entry['episode_id'] == run['id']
                assert entry['session_file'] == 'session.json'
                assert entry == dict(entries[run['id']], session_file='session.json')
                assert entry['session_sha256'] == run['session_sha256']
                assert archive.read('verify.py') == (SITE/'scripts/verify_result_archive.py').read_bytes()
    print('Verified the full study and all 540 individual archives against the original records after path removal.', flush=True)

    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(args.url, wait_until='domcontentloaded')
        assert not page.evaluate('performance.getEntriesByType("resource").some(r=>r.name.includes("/result-evidence/"))')
        assert not page.evaluate('performance.getEntriesByType("resource").some(r=>r.name.includes("/judge-summaries/"))')
        assert not page.evaluate('performance.getEntriesByType("resource").some(r=>r.name.includes("/result-json/")||r.name.endsWith("longchang-main-study-json.zip"))')
        assert page.locator('#evidence-provenance').count() == 0
        assert page.locator('#results-json-download').get_attribute('href') == manifest['archive']['path']
        assert page.locator('.results-downloads a').evaluate_all('els => els.map(e => e.id)') == [
            'results-json-download', 'results-replay-download']
        assert page.locator('a[href$=".csv"]').count() == 0
        assert page.locator('.results-downloads a').all_text_contents() == [
            'Full Experiment Records (JSON) ↓', 'Simulation Replays ↓']
        assert page.locator('.results-judges a').all_text_contents() == [
            'GPT-6.3-Astra', 'DeepSeek-Flash', 'Gemini-3.7-Flash']
        assert page.locator('.result-scene-table-head th').all_text_contents() == [
            'Scene', 'Discovery', 'Correct law', 'Evidence support']
        assert '4 of 9 ratings' in page.locator('[data-result-scene="03"] td').first.get_attribute('title')
        assert 'SD' not in page.locator('#results').inner_text()
        assert page.locator('#model-chart .result-lane:visible').count() == 12
        assert page.locator('#model-chart [data-result-metric="D"]').count() == 12
        assert page.locator('[data-result-view]').count() == 0
        assert page.locator('.result-model-name').all_text_contents() == list(models)
        for name in models:
            page.locator(f'[data-model="{name}"]').click()
            assert page.locator('.result-scene').count() == 14
            assert page.locator('.result-score .result-metric-value').all_text_contents() == [
                f'{models[name][k]:.1f}%' for k in 'DCS']
            assert page.locator('[data-result-scene]').count() == 15
            for scene, counts in models[name]['scenes'].items():
                assert page.locator(f'.result-scene[data-result-scene="{scene}"] strong').all_text_contents() == [f'{counts[key]:.1f}%' for key in ['D','C','S']]
        assert page.locator('table.result-scenes tbody th[scope="row"]').count()==14
        assert page.locator('#result-evidence-dialog,#evidence-turn-dialog,.result-scene-guide').count()==0
        assert page.evaluate('typeof window.showResultEvidence')=='undefined'
        assert page.locator('[data-result-scene]:is(button,a,[tabindex],[role="button"],[aria-haspopup])').count()==0
        assert page.locator('[data-result-scene] :is(button,a,[tabindex])').count()==0
        assert not page.locator('.result-control').inner_text().endswith('↗')
        for width in [1440,1024,768,390,320]:
            page.set_viewport_size({'width':width,'height':900})
            page.locator('[data-model="GPT-6-Astra"]').click()
            expect(page.locator('.result-scenes')).to_be_visible()
            for selector in ('.result-scene-name', '.result-D', '.result-C', '.result-S'):
                item=page.locator('[data-result-scene="03"] '+selector)
                item.click()
                assert item.evaluate("el => getComputedStyle(el).cursor !== 'pointer'")
                assert page.locator('dialog[open]').count()==0
            page.locator('.result-control').click()
            expect(page.locator('.result-scenes')).to_be_visible()
            assert page.locator('dialog[open]').count()==0
            assert page.locator('#results-inspector').evaluate('e=>e.scrollWidth<=e.clientWidth')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            if width<=1000:
                page.locator('.result-inspector-close').click()
                expect(page.locator('#results-inspector')).not_to_be_visible()
        assert not page.evaluate('performance.getEntriesByType("resource").some(r=>r.name.includes("/result-evidence/") || r.name.includes("/result-json/"))')
        with page.expect_download() as download:
            page.locator('#results-json-download').click()
        assert download.value.suggested_filename == archive_path.name
        assert hashlib.sha256(download.value.path().read_bytes()).hexdigest()==manifest['archive']['sha256']
        print('PASS: model selection, read-only scene results and full JSON download.', flush=True)
        browser.close()
    assert not errors, errors
    print('PASS: 320–1440 px layout, no report requests and no JavaScript errors.')


if __name__ == '__main__':
    main()
