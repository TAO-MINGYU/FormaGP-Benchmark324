"""Recheck saved formulas that need native operator semantics. No refits."""

import ast
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import math
import mmap
import os
from pathlib import Path
import re
import socket
import sys

import numpy as np

from audit_uniform import RUN, engine, expression_rows, physical_cpus


def protected_divide(x, y):
    return np.where(np.abs(y) > 0.001, np.divide(x, y), 1.0)


def protected_log(x):
    magnitude = np.abs(x)
    return np.where(magnitude > 0.001, np.log(magnitude), 0.0)


GP = dict(add=np.add, sub=np.subtract, mul=np.multiply, div=protected_divide,
          sin=np.sin, cos=np.cos, log=protected_log, sqrt=lambda x: np.sqrt(np.abs(x)),
          exp=np.exp)
GP_GLOBALS = {'__builtins__': {}, **GP}
GP_CALL_ARITY = {name: 2 if name in ('add', 'sub', 'mul', 'div') else 1 for name in GP}
GP_SYNTAX = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Load, ast.Add, ast.Sub,
             ast.Mult, ast.Div, ast.Pow, ast.UAdd, ast.USub)
VARIABLE = re.compile(r'x\d+\Z')
MSE = re.compile(rb'\n    "(train|validation)_score": \{\n      "mse": ([^,\n]+),')
NONFINITE = b'\n    "reason": "Nonfinite predictions/score",'


def gp_formula(expression):
    tree = ast.parse(expression, mode='eval')
    for node in ast.walk(tree):
        if isinstance(node, GP_SYNTAX):
            continue
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            continue
        if isinstance(node, ast.Name) and (node.id in GP or VARIABLE.fullmatch(node.id)):
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            if GP_CALL_ARITY.get(node.func.id) == len(node.args):
                continue
        raise ValueError(f'Unsupported native gplearn syntax: {type(node).__name__}')
    return compile(tree, '<saved gplearn formula>', 'eval')


def judge_gp(expression, data):
    try:
        formula = gp_formula(expression)
        sample = data['sample']
        for coords, ref, tol in ((data['sample_coords'], data['ref'][sample], data['tolerance'][sample]),
                                 (data['coords'], data['ref'], data['tolerance'])):
            prediction = eval(formula, GP_GLOBALS, coords)
            error = np.abs(prediction - ref) / tol
            if not np.all(np.isfinite(error)) or np.any(error > 1):
                return dict(verdict='counterexample')
        return dict(verdict='equivalent', max_error_over_tolerance=float(np.max(error)))
    except (ArithmeticError, KeyError, NameError, RecursionError, SyntaxError, TypeError, ValueError) as error:
        return dict(verdict='unresolved', reason=type(error).__name__, detail=str(error)[:240])


def mse_intervals(data, source):
    # Every residual of an equivalent formula against the saved target must
    # be within the pointwise tolerance of the corresponding reference residual.
    bounds = {}
    finite_if_equivalent = True
    float_limit = np.finfo(float).max
    for split in ('train', 'validation'):
        mask = np.array([label.startswith(f'{split}:') for label in data['labels']])
        target = np.genfromtxt(source / f'{split}.csv', names=True, delimiter=',', dtype=float)['target']
        ref = data['ref'][mask]
        tolerance = data['tolerance'][mask]
        assert len(target) == len(ref)
        delta = np.abs(target - ref)
        lower = np.mean(np.maximum(delta - tolerance, 0)**2) * .99
        upper = np.mean((delta + tolerance)**2) * 1.01
        bounds[split.encode()] = float(lower), float(upper)
        finite_if_equivalent &= (upper * len(target) < float_limit / 2 and
                                 np.max(np.abs(ref) + tolerance) < float_limit / 2 and
                                 np.isfinite(np.std(target)))
    return bounds, finite_if_equivalent


def gp_frontier(path, score_bounds):
    # worker.dump uses indented JSON. Skip high-error records without decoding or
    # compiling their (potentially large) trees, using the necessary bound above.
    bounds, finite_if_equivalent = score_bounds
    with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        start = 1
        while True:
            start = raw.find(b'\n  {\n', start)
            if start < 0:
                return
            end = raw.find(b'\n  }', start + 5) + 4
            assert end > start
            if (finite_if_equivalent and raw.find(NONFINITE, start, end) >= 0) or any(
                not bounds[match[1]][0] <= float(match[2]) <= bounds[match[1]][1]
                for match in MSE.finditer(raw, start, end)
            ):
                yield None, None
            else:
                row = json.loads(raw[start:end])
                yield row['candidate_index'], row['expression']
            start = end


def dataset_review(work):
    key, source, rows = work
    with np.errstate(all='ignore'):
        data = engine.evaluation_data(key, str(source))
        native = dict(data, **{name: {col: values.astype(np.float64) for col, values in data[name].items()}
                              for name in ('coords', 'sample_coords')})
        bounds = mse_intervals(data, source) if any(row[1]['method'] == 'gplearn' for row in rows) else None
        return [review_fit(*row, data, native, bounds) for row in rows]


def review_fit(fit_id, result, folder, data, native, bounds):
    gp = result['method'] == 'gplearn'
    judge, points = (judge_gp, native) if gp else (engine.numeric_verdict, data)
    selected = result.get('selected_expression')
    selection = judge(selected, points) if selected else {'verdict': 'no_selection'}
    output = {'fit_id': fit_id, 'selected': selection, 'status': 'not_recovered'}
    if selection['verdict'] == 'equivalent':
        return dict(output, status='recovered', witness={'candidate_index': 'selected', 'expression': selected, **selection})

    frontier = result.get('full_frontier')
    if not isinstance(frontier, str) and result.get('frontier_count') != 0:
        return dict(output, status='unknown', reason='missing_frontier', fit_status=result['status'])

    expressions = gp_frontier(folder / frontier, bounds) if gp and isinstance(frontier, str) else (
        expression_rows(result, folder))
    pending = []
    if selection['verdict'] == 'unresolved':
        pending.append({'candidate_index': 'selected', 'expression': selected, **selection})
    seen = {selected}
    count = 0
    for index, expression in expressions:
        count += 1
        if not expression or expression in seen:
            continue
        seen.add(expression)
        verdict = judge(expression, points)
        if verdict['verdict'] == 'equivalent':
            return dict(output, status='recovered', witness={'candidate_index': index, 'expression': expression, **verdict})
        if verdict['verdict'] == 'unresolved':
            pending.append({'candidate_index': index, 'expression': expression, **verdict})
    if gp and isinstance(frontier, str):
        assert count == result['frontier_count'], (fit_id, count, result['frontier_count'])
    return dict(output, status='unknown', unresolved=pending) if pending else output


def json_lines(path):
    with gzip.open(path, 'rt') as stream:
        yield from map(json.loads, stream)


def main():
    root = Path(sys.argv[1])
    node = socket.gethostname().split('.')[0]
    assert node == sys.argv[2], (node, sys.argv[2])
    refs = json.loads((RUN / 'semantic-references.json').read_text())
    engine.initialize()
    funcs = dict(tan=np.tan, tanh=np.tanh, cot=lambda x: np.cos(x)/np.sin(x),
                 asin=np.arcsin, acos=np.arccos, atan=np.arctan, sinh=np.sinh, cosh=np.cosh,
                 sign=np.sign, erf=np.vectorize(math.erf))
    engine.rounding.FUNCTIONS.update(funcs)
    engine.COMPILED_GLOBALS.update(funcs)
    engine.rounding.previous.check.base.REFERENCES.update(refs)
    original = {row['fit_id']: row['status'] for row in json_lines(RUN / f'semantic-votes-{node}.jsonl.gz')}
    parts = json.loads((RUN / 'parts.json').read_text())[node]
    rows = defaultdict(list)
    for number in range(parts):
        token = f'{node}-{number:03d}'
        part = root / 'parts' / token
        for row in json_lines(part / f'terminal-{token}.jsonl.gz'):
            fit_id, result = row['fit_id'], row['result']
            state = original[fit_id]
            if state != 'unknown' and not (result['method'] == 'gplearn' and state == 'recovered'):
                continue
            key = result['task_id']
            if result.get('component') is not None:
                key += f"__component-{result['component']}"
            rows[key].append((fit_id, result, part / 'fits' / fit_id / 'result'))

    cores = physical_cpus()
    assert cores
    os.sched_setaffinity(0, cores)
    jobs = [(key, root / refs[key]['relative_input'], fits) for key, fits in rows.items()]
    print(node, len(cores), len(jobs), sum(map(len, rows.values())), flush=True)
    output = RUN / f'native-review-{node}.jsonl.gz'
    temp = output.with_suffix(f'.{os.getpid()}.part')
    statuses = Counter()
    with ProcessPoolExecutor(max_workers=min(24, len(cores))) as pool, gzip.open(temp, 'wt') as stream:
        for batch in pool.map(dataset_review, jobs):
            for row in batch:
                stream.write(json.dumps(row, separators=(',', ':'), allow_nan=False) + '\n')
                statuses[row['status']] += 1
    assert sum(statuses.values()) == sum(map(len, rows.values()))
    temp.replace(output)
    print(node, dict(statuses), flush=True)


if __name__ == '__main__':
    main()
