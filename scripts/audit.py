"""Offline structural checks for a compact evidence ledger. No network, no persistence."""
import json
import sys
import argparse
from decimal import Decimal, InvalidOperation


def valid(x):
    return isinstance(x, str) and x.strip() not in ("", "-", "?", "TODO")


def audit(data):
    errors = []
    if not isinstance(data, dict):
        return ["顶层须为对象"]
    def fields(row, keys, label):
        for k in keys.split():
            if not valid(row.get(k)):
                errors.append(f"{label} 缺 {k}")
    fields(data, 'question scope stop', '任务')
    index, seen = {}, set()
    if not isinstance(data.get('evidence'), list) or not isinstance(data.get('claims'), list) or not data.get('claims'):
        return errors + ['需要 evidence 数组和非空 claims 数组']
    for i, e in enumerate(data['evidence']):
        if not isinstance(e, dict):
            errors.append(f'证据第{i+1}行格式错误')
            continue
        fields(e, 'id origin locator kind', f'证据第{i+1}行')
        if e.get('kind') not in ('record','statement','derivative','synthetic','plan'):
            errors.append(f'证据第{i+1}行类别错误')
        key = e.get('id')
        if valid(key):
            if key in index:
                errors.append(f'证据编号重复 {key}')
            index[key] = e
    for i, c in enumerate(data['claims']):
        if not isinstance(c, dict):
            errors.append(f'判断第{i+1}行格式错误')
            continue
        label = c.get('id') if valid(c.get('id')) else f'判断第{i+1}行'
        fields(c, 'id text status test', label)
        if label in seen:
            errors.append(f'{label} 编号重复')
        seen.add(label)
        status = c.get('status')
        if status not in ('fact','limited','unknown','refuted'):
            errors.append(f'{label} 状态错误')
        refs = c.get('refs')
        if not isinstance(refs, list) or not all(valid(x) for x in refs):
            errors.append(f'{label} refs 必须是编号数组')
            continue
        missing = [x for x in refs if x not in index]
        if missing:
            errors.append(f'{label} 引用不存在 {missing}')
        real = [index[x] for x in refs if x in index and index[x].get('kind') in ('record','statement','derivative')]
        if status != 'unknown' and not real:
            errors.append(f'{label} 无实证材料')
        if any(index[x].get('kind') in ('synthetic','plan') for x in refs if x in index):
            errors.append(f'{label} 从实证引用中移除模拟和计划')
        if status == 'fact' and not any(r.get('kind') == 'record' for r in real):
            errors.append(f'{label} 已核实事实需可定位记录，只有自述或转述需缩窄或降级')
        if status in ('limited','unknown'):
            fields(c,'next',label)
        for flag in ('independent','rate','causal'):
            if flag in c and type(c[flag]) is not bool:
                errors.append(f'{label} {flag} 需为布尔值')
        if c.get('independent'):
            origins = {r['origin'].strip() for r in real if valid(r.get('origin')) and r['origin'].strip() not in ('unknown','未知','不明')}
            if len(origins)<2:
                errors.append(f'{label} 不足两个已知独立源头')
            fields(c,'independence_basis',label)
        if c.get('rate') and status != 'unknown':
            fields(c,'denominator period',label)
        if c.get('causal') and status != 'unknown':
            fields(c,'alternative identification',label)
    return errors


def bounds(n, yes, no, threshold):
    t = Decimal(threshold)
    if n <= 0 or min(yes,no)<0 or yes+no>n or not t.is_finite() or not 0<=t<=100:
        raise ValueError('检查固定队列总数、已达标、未达标人数及百分比门槛')
    lo, hi = 100*yes, 100*(n-no)
    verdict = '确定达到' if lo>=t*n else '确定未达到' if hi<t*n else '未决'
    return dict(n=n,unknown=n-yes-no,lower_pct=lo/n,upper_pct=hi/n,threshold_pct=str(t),result=verdict)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd',required=True)
    sub.add_parser('check')
    bp = sub.add_parser('bounds')
    for arg in ('n','yes','no'):
        bp.add_argument(arg,type=int)
    bp.add_argument('threshold')
    a = ap.parse_args()
    try:
        result = bounds(a.n,a.yes,a.no,a.threshold) if a.cmd=='bounds' else {'errors':audit(json.load(sys.stdin))}
    except (ValueError, InvalidOperation, OverflowError) as exc:
        result = {'errors':[str(exc)]}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    sys.exit(1 if result.get('errors') else 0)
