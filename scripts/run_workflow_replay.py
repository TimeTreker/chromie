#!/usr/bin/env python3
"""Run frozen offline architecture episodes; no native model or hardware qualification."""
from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.workflow_replay_support import run_case  # noqa: E402
from benchmarks.integration.model_replay import ModelReplay, load_case  # noqa: E402
from benchmarks.regression.archive import restore_frozen_corpus  # noqa: E402


def source_identity():
    paths = [p for area in ('agent', 'orchestrator', 'shared') for p in (ROOT/area).rglob('*.py')]
    paths += list((ROOT/'agent').rglob('*.txt'))
    paths += [ROOT/name for name in (
        'scripts/run_workflow_replay.py', 'benchmarks/integration/model_replay.py',
        'tests/workflow_replay_support.py', 'tests/capability_runtime_test_support.py',
        'tests/cognitive_runtime_test_support.py', 'tests/cognitive_work_test_support.py',
        'benchmarks/datasets/fast_planner_daily_life/qualification.py',
        'benchmarks/regression/archive.py',
    )]
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}


def run_one_case(job):
    """Process-owned clock, replay service, providers, Goal store and evidence."""
    path, evidence_dir, candidate = job
    for name in list(logging.Logger.manager.loggerDict):
        logging.getLogger(name).setLevel(logging.ERROR)
    case = load_case(path)
    replay = ModelReplay(case, candidate=candidate)
    state = evidence_dir/path.stem
    state.mkdir()
    try:
        result = asyncio.run(run_case(case, state, replay))
    except Exception as exc:
        result = {'case':case['id'], 'passed':False, 'error':f'{type(exc).__name__}: {exc}'}
        failure_path = state/'failure.json'
        if failure_path.exists():
            failure = json.loads(failure_path.read_text())
            result['boundary'] = failure.get('boundary')
            result['verdict'] = failure.get('verdict', 'unexpected_failure')
            result['contract_failure'] = failure.get('contract_failure')
    result['external_candidate_calls'] = replay.candidate_calls
    result['candidate_workload'] = [
        {'sha256': r['workload_sha256'], 'elapsed_ms': r['elapsed_ms']} for r in replay.records
        if r.get('source') == 'candidate' and 'workload_sha256' in r
    ]
    result.update(family=case.get('coverage_family',case['family']), split=case.get('split','prototype'))
    result.setdefault('verdict', 'pass' if result['passed'] else 'unexpected_failure')
    result['case_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    (state/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    return {k:v for k,v in result.items() if k not in {'events','model_records'}}


def compare_runs(control, candidate):
    from shared.chromie_runtime.latency_evidence import distribution

    left, right = control.get('candidate') or {}, candidate['candidate']
    if (not left.get('artifact_sha256') or left['artifact_sha256'] != right.get('artifact_sha256')
            or not left.get('engine_version') or left.get('role') != right.get('role')
            or left.get('timeout') != right.get('timeout')
            or not control.get('source_unchanged') or not candidate['source_unchanged']
            or any(control.get(k) != candidate[k] for k in ('cohort_manifest_sha256', 'source_files'))):
        raise ValueError('model artifact, source or frozen cohort identity mismatch')

    def workload(report):
        return [(row['case_sha256'], [p['sha256'] for p in row['candidate_workload']]) for row in report['cases']]

    if not candidate['cases'] or workload(control) != workload(candidate):
        raise ValueError('actual candidate workload differs between runs')
    reports = [control, candidate]
    times = [[p['elapsed_ms'] for row in run['cases'] for p in row['candidate_workload']] for run in reports]
    if not all(times) or any(len(t) != run['external_candidate_calls'] for t, run in zip(times, reports)):
        raise ValueError('missing measured candidate calls')
    regressions = [b['case'] for a, b in zip(control['cases'], candidate['cases']) if a['passed'] and not b['passed']]
    return {'control_engine': left['engine_version'], 'candidate_engine': right['engine_version'],
            'control_latency_ms': distribution(times[0]), 'candidate_latency_ms': distribution(times[1]),
            'regressions': regressions, 'both_runs_passed': control['passed'] and candidate['passed']}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case-root', type=Path, default=ROOT/'benchmarks/integration/workflow_scenarios')
    parser.add_argument('--workers', type=int, choices=(1,2,4,8), default=1, help='Independent offline episode processes; candidate mode requires 1')
    parser.add_argument('--family', action='append', help='Focused diagnostic family; omit for an aggregate')
    parser.add_argument('--evidence-dir', type=Path, required=True, help='New, unused output directory')
    parser.add_argument('--candidate-role', choices=('umi', 'ga', 'fast'))
    parser.add_argument('--candidate-provider', choices=('ollama', 'anthropic', 'sglang', 'basalt', 'strata'), default='ollama',
                        help='Transport for the selected cognitive role')
    parser.add_argument('--candidate-url', help='Explicit model service base URL (optional base URL override for anthropic); only the selected role is forwarded')
    parser.add_argument('--candidate-model')
    parser.add_argument('--candidate-artifact-sha256', help='Exact weights and quantization artifact identity for comparison')
    parser.add_argument('--candidate-engine-version', help='Pinned engine release, commit or image digest')
    parser.add_argument('--compare-summary', type=Path, help='Compare to an identity-bound control summary')
    parser.add_argument('--candidate-timeout', type=float, default=60)
    args = parser.parse_args()
    selected = (args.candidate_role, args.candidate_url or args.candidate_provider == 'anthropic', args.candidate_model)
    if (args.candidate_role or args.candidate_url or args.candidate_model) and not all(selected):
        parser.error('candidate role, URL and model must be supplied together (anthropic needs no URL)')
    candidate = {'role':args.candidate_role, 'url':args.candidate_url, 'model':args.candidate_model,
                 'timeout':args.candidate_timeout, 'provider':args.candidate_provider} if all(selected) else None
    if args.compare_summary or args.candidate_artifact_sha256 or args.candidate_engine_version:
        import re
        if not candidate or not re.fullmatch(r'[0-9a-f]{64}', args.candidate_artifact_sha256 or '') or not args.candidate_engine_version:
            parser.error('comparison requires a candidate, artifact SHA-256 and engine version')
        candidate.update(artifact_sha256=args.candidate_artifact_sha256, engine_version=args.candidate_engine_version)
    if candidate and args.workers != 1:
        parser.error('candidate inference uses one worker to preserve provider concurrency')
    if sys.flags.optimize:
        parser.error('run without -O: executable assertions are required')
    manifest_path = args.case_root/'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    if 'storage' in manifest:
        restore_frozen_corpus(args.case_root, repo_root=ROOT)
    paths = sorted(args.case_root.glob('workflow-*.json'))
    if not paths:
        parser.error('no workflow cases discovered')
    if {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths} != manifest['case_sha256']:
        parser.error('frozen case identity mismatch; review and freeze explicitly')
    args.evidence_dir.mkdir(parents=True, exist_ok=False)
    for name in list(logging.Logger.manager.loggerDict):
        logging.getLogger(name).setLevel(logging.ERROR)
    source_files = source_identity()
    rows = []
    excluded = []
    jobs = []
    for path in paths:
        case = load_case(path)
        if args.family and case.get('coverage_family',case['family']) not in args.family:
            continue
        if candidate and (any(step.get('fixture_kind', 'authored_reference') != 'authored_reference' for step in case['model_steps'])
                          or not any(step.get('role',step['name'].split('-')[0]) == candidate['role'] for step in case['model_steps'])):
            excluded.append(case['id'])
            continue
        jobs.append((path,args.evidence_dir,candidate))
    if args.workers == 1:
        results = map(run_one_case,jobs)
        for result in results:
            rows.append(result)
            print(f"{result['case']}: {result['verdict']}",flush=True)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for result in pool.map(run_one_case,jobs):
                rows.append(result)
                print(f"{result['case']}: {result['verdict']}",flush=True)
    summary = {
        'evidence_level':'offline_architecture_replay', 'model_ability_evaluated':False,
        'physical_evidence':False, 'native_model_calls':None if candidate else 0,
        'workers':args.workers, 'candidate':candidate, 'excluded_candidate_cases':excluded,
        'external_candidate_calls':sum(row['external_candidate_calls'] for row in rows),
        'source_base':subprocess.check_output(['git','rev-parse','HEAD'], cwd=ROOT, text=True).strip(),
        'source_files':source_files, 'source_unchanged':source_identity() == source_files,
        'cases':rows, 'passed':bool(rows) and all(row['passed'] for row in rows),
        'cohort_manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        'aggregate':not bool(args.family or candidate),
        'counts':{verdict:sum(row['verdict']==verdict for row in rows) for verdict in sorted({row['verdict'] for row in rows})},
    }
    summary['passed'] = summary['passed'] and summary['source_unchanged']
    if args.compare_summary:
        try:
            summary['comparison'] = compare_runs(json.loads(args.compare_summary.read_text()), summary)
        except (ValueError, KeyError) as exc:
            summary['comparison_error'] = str(exc)
            summary['passed'] = False
    (args.evidence_dir/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    return 0 if summary['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
