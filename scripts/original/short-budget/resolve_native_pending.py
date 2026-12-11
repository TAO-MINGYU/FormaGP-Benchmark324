"""Resolve the remaining native-review receipts from the saved evidence."""

import gzip
import json
from pathlib import Path
import re
import sys

import numpy as np

from review_native_formulas import GP, GP_GLOBALS, RUN, engine, gp_formula, json_lines


INNER_GROUP = re.compile(r'(?:(?:' + '|'.join(GP) + r')(?=\())?\([^()]*\)')


def evaluate_deep_gp(expression, coords):
    """Reduce innermost calls iteratively so Python's parser depth is irrelevant."""
    env = {name: values.astype(float) for name, values in coords.items()}
    next_slot = 1 + max(map(int, re.findall(r'\bx(\d+)\b', expression)), default=-1)

    def evaluate_group(match):
        nonlocal next_slot
        key = f'x{next_slot}'
        next_slot += 1
        env[key] = eval(gp_formula(match[0]), GP_GLOBALS, env)
        return key

    while '(' in expression:
        expression, count = INNER_GROUP.subn(evaluate_group, expression)
        if not count:
            raise SyntaxError('Unmatched parentheses in native GP expression')
    return eval(gp_formula(expression), GP_GLOBALS, env)


def check_deep_gp(expression, data):
    # A single independent point is a sufficient counterexample. Full-domain
    # evaluation is still required before a match can become a recovery witness.
    for mask in (data['sample'], slice(None)):
        pred = evaluate_deep_gp(expression, {k: v[mask] for k, v in data['coords'].items()})
        ratio = np.abs(pred - data['ref'][mask]) / data['tolerance'][mask]
        ratio = np.where(np.isfinite(ratio), ratio, np.inf)
        if np.max(ratio) > 1:
            index = int(np.argmax(ratio))
            point = int(mask[index]) if isinstance(mask, np.ndarray) else index
            value = np.broadcast_to(pred, ratio.shape)[index]
            return dict(verdict='counterexample', point=data['labels'][point],
                        prediction=float(value) if np.isfinite(value) else None,
                        reference=float(data['ref'][point]), allowed_absolute_error=float(data['tolerance'][point]),
                        max_error_over_tolerance=float(ratio[index]) if np.isfinite(ratio[index]) else None)
    return {'verdict': 'equivalent', 'max_error_over_tolerance': float(np.max(ratio))}


def close(fit_id, result, review, root, references):
    method = result['method']
    if method == 'tf4sr' and result['reason'] == 'TF4SR has no finite legal next token':
        assert result['status'] == 'invalid_output' and result['failure_detail'] == 'InvalidOutput'
        assert not result['selected_expression'] and result['full_frontier'] == []
        return dict(fit_id=fit_id, status='not_recovered', reason='native_decode_stopped_before_any_formula')

    if review.get('reason') == 'missing_frontier':
        return dict(fit_id=fit_id, status='unknown', reason='missing_frontier', fit_status=result['status'])

    task = result['task_id']
    if result.get('component') is not None:
        task += f"__component-{result['component']}"
    data = engine.evaluation_data(task, str(root / references[task]['relative_input']))
    judge = check_deep_gp if method == 'gplearn' else engine.numeric_verdict
    checked = [dict(candidate_index=item['candidate_index'], expression=item['expression'],
                    **judge(item['expression'], data)) for item in review.get('unresolved', ())]
    witness = next((item for item in checked if item['verdict'] == 'equivalent'), None)
    state = 'recovered' if witness else 'unknown' if any(x['verdict'] == 'unresolved' for x in checked) else 'not_recovered'
    return dict(fit_id=fit_id, status=state, witness=witness, reviewed_candidates=checked)


def main():
    root = Path(sys.argv[1])
    references = json.loads((RUN / 'semantic-references.json').read_text())
    engine.initialize()
    functions = dict(tan=np.tan, tanh=np.tanh, cot=lambda x: np.cos(x)/np.sin(x), inf=np.inf)
    engine.rounding.FUNCTIONS.update(functions)
    engine.COMPILED_GLOBALS.update(functions)
    engine.rounding.previous.check.base.REFERENCES.update(references)
    parts = json.loads((RUN / 'parts.json').read_text())
    output = []
    with np.errstate(all='ignore'):
        for node, count in parts.items():
            pending = {d['fit_id']: d for d in json_lines(RUN / f'native-review-{node}.jsonl.gz') if d['status'] == 'unknown'}
            for part in range(count):
                for row in json_lines(RUN / f'terminal-{node}-{part:03d}.jsonl.gz'):
                    fit_id = row['fit_id']
                    if fit_id in pending:
                        output.append(close(fit_id, row['result'], pending.pop(fit_id), root, references))
            assert not pending
    path = RUN / 'native-review-resolutions.jsonl.gz'
    with gzip.open(path, 'wt') as stream:
        for row in output:
            stream.write(json.dumps(row, allow_nan=False, separators=(',', ':')) + '\n')
    print('additional pending resolutions:', len(output), 'remaining:', sum(r['status'] == 'unknown' for r in output))


if __name__ == '__main__':
    main()
