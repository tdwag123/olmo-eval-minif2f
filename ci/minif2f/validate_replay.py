"""Fork-only CI smoke check; the fixture is hand-written, not model output."""
import copy
import json
from pathlib import Path
import subprocess
import sys

import yaml

root = Path('lean-validation')
fixture = Path('ci/minif2f/fixture/predictions/hand-written-lean-fixture/minif2f_30cd65-predictions.jsonl')

if sys.argv[1] == 'prepare':
    from olmo_eval.harness.sandbox.image import get_swerex_image

    root.mkdir(exist_ok=True)
    harness = yaml.safe_load(Path('scripts/lean/harness.yaml').read_text())
    harness['provider'] = {'kind': 'replay', 'predictions': str(fixture.resolve())}
    config = harness['sandboxes'][0]
    image = get_swerex_image(config['image'], pristine=True, timeout=300)
    info = json.loads(subprocess.check_output(['docker', 'image', 'inspect', image], text=True))[0]
    (root / 'prepared-image.json').write_text(json.dumps(info, indent=2))
    config['image'] = info['Id']
    config['inject_swerex'] = False
    config['image_pull'] = 'never'
    config['docker_args'] = [arg for arg in config['docker_args'] if not arg.startswith('--memory=')]
    config['docker_args'] += ['--memory=5g', '--memory-swap=6g']
    assert not any('mount' in arg for arg in config['docker_args'])
    assert not config.get('mounts') and not config.get('volumes')
    # The runner treats its first sandbox as a template; the second explicit
    # environment entry preserves the already-prepared image and avoids reinjection.
    harness['sandboxes'] = [config, copy.deepcopy(config)]
    (root / 'harness.yaml').write_text(yaml.safe_dump(harness, sort_keys=False))
elif sys.argv[1] == 'verify':
    metrics = json.loads((root / 'results/metrics.json').read_text())
    task = metrics['tasks'][0]
    predictions = list((root / 'results/predictions/hand-written-lean-fixture').glob('*-predictions.jsonl'))
    assert len(predictions) == 1
    records = [json.loads(line) for line in predictions[0].read_text().splitlines() if line.strip()]
    assert len(records) == 1
    record = records[0]
    output = record['model_output'][0]
    verdict = output['execution_result']
    expected = json.loads(fixture.read_text())['model_output'][0]['text']
    proof = expected.split('```lean4\n', 1)[1].rsplit('```', 1)[0]
    assert metrics['config']['provider']['kind'] == 'replay'
    assert not metrics.get('errors') and task['instances_failed'] == 0
    assert task['instances_processed'] == task['instances_saved'] == 1
    assert record['native_id'] == 'mathd_algebra_44'
    assert output['text'] == expected and output['extracted_answer'] == proof
    assert not output.get('scoring_errors') and not verdict.get('error')
    assert verdict['status'] == 'accepted' and verdict['exit_code'] == 0
    assert 'Lean default kernel accepts the solution' in verdict['output']
    assert task['metrics']['pass_at_1']['lean_comparator'] == 1
    assert record['instance_metrics']['pass_at_1']['lean_comparator'] == 1
    assert task['config']['data_source']['revision'] == 'db1960715a790e2340d5764e698a4d870e538930'
    report = {
        'verified': True, 'fixture_type': 'hand_written', 'model_inference': False,
        'problem': record['native_id'], 'score': 1, 'failed_instances': 0,
        'host_lean_mounts': False,
        'preparation_seconds': verdict['preparation_seconds'],
        'candidate_seconds': verdict['candidate_seconds'],
    }
    (root / 'verification.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
else:
    raise ValueError(sys.argv[1])
