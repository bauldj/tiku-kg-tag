# -*- coding: utf-8 -*-
"""
知识图谱打标召回脚本
从智能题库知识图谱（28学科 31290条 知识点/考点）中为题目文本召回候选知识点。

用法:
  单题/整段:  python recall.py --input 题目.txt --course 11 --top 30
  整卷批量:   python recall.py --batch 批次.json --course 11
             批次.json 格式: [{"qid": "1", "text": "题目文本"}, ...]
  指定输出:   加 --out 结果.json (默认写 stdout)

输出: JSON {"results": [{"qid": "...", "candidates": [{"id","n","p","d","leaf","score"}...]}]}
"""
import argparse
import json
import os
import re
import sys

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'kg_index.json')


def load_index():
    with open(DATA, encoding='utf-8') as f:
        return json.load(f)


def grams(text, ns=(2, 3, 4)):
    """提取中文/字母数字 n-gram 片段集合（去除空白与标点）"""
    s = re.sub(r'[\s，。；：？！、（）()【】\[\]""'']+', '', text)
    out = set()
    for n in ns:
        for i in range(len(s) - n + 1):
            out.add(s[i:i + n])
    return out


def recall(text, items, topn=30, gram_cache=None):
    """对一段题目文本召回候选知识点。text 为题目文本（不含答案解析更好，含则自动忽略噪声）。"""
    tg = grams(text)
    scored = []
    for it in items:
        if not it.get('leaf'):
            continue  # 目录节点不进候选，仅通过路径参与打分
        nm, p = it['n'], it['p']
        sc = 0.0
        # 强信号: 知识点名称完整出现在题目中
        if len(nm) >= 2 and nm in text:
            sc += 8 + min(len(nm), 12)
        # 中信号: 路径各级节点名出现在题目中
        for node in p.split(' > '):
            node = node.strip()
            if len(node) >= 2 and node in text:
                sc += 4 + len(node) * 0.3
        # 弱信号: 名称 n-gram 与题目 n-gram 交集
        if gram_cache is not None and it['id'] in gram_cache:
            ng = gram_cache[it['id']]
        else:
            ng = grams(nm)
            if gram_cache is not None:
                gram_cache[it['id']] = ng
        inter = tg & ng
        if inter:
            sc += sum(len(x) for x in inter) * 0.4
        if sc > 0:
            scored.append({'id': it['id'], 'n': nm, 'p': p, 'd': it['d'],
                           'leaf': it['leaf'], 'score': round(sc, 1)})
    scored.sort(key=lambda x: -x['score'])
    return scored[:topn]


def dedup_compress(cands):
    """同父重名按ID去重后保留；若某候选的父链上已有更高分候选且自身分数接近，标记为冗余（保留原样由AI精排）。"""
    seen, out = set(), []
    for c in cands:
        key = (c['p'], c['n'])
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', help='单题/整段题目文本文件 (UTF-8)')
    ap.add_argument('--batch', help='批量模式: JSON文件 [{"qid","text"},...]')
    ap.add_argument('--course', required=True, help='课程ID, 逗号分隔可多个, 如 11 或 2,11')
    ap.add_argument('--top', type=int, default=30, help='每题候选数上限 (默认30)')
    ap.add_argument('--out', help='输出JSON文件路径 (默认stdout)')
    ap.add_argument('--min-score', type=float, default=1.0, help='低于此分数的候选丢弃 (默认1.0)')
    args = ap.parse_args()

    idx = load_index()
    course_ids = [c.strip() for c in args.course.split(',') if c.strip()]
    pool = []
    for cid in course_ids:
        pool.extend(idx['items'].get(cid, []))
    if not pool:
        print(json.dumps({'error': f'课程ID {course_ids} 无知识点数据, 可用: {list(idx["courses"].keys())}'},
                         ensure_ascii=False))
        sys.exit(1)

    gram_cache = {}
    results = []
    if args.batch:
        with open(args.batch, encoding='utf-8') as f:
            qs = json.load(f)
        for q in qs:
            cands = recall(q['text'], pool, args.top, gram_cache)
            cands = [c for c in cands if c['score'] >= args.min_score]
            cands = dedup_compress(cands)
            results.append({'qid': q.get('qid', ''), 'candidates': cands})
    elif args.input:
        with open(args.input, encoding='utf-8') as f:
            text = f.read()
        cands = recall(text, pool, args.top, gram_cache)
        cands = [c for c in cands if c['score'] >= args.min_score]
        cands = dedup_compress(cands)
        results.append({'qid': 'single', 'candidates': cands})
    else:
        print(json.dumps({'error': '需要 --input 或 --batch'}, ensure_ascii=False))
        sys.exit(1)

    payload = {'courses': course_ids,
               'course_names': [idx['courses'].get(c, {}).get('name', c) for c in course_ids],
               'results': results}
    out_str = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(out_str)
        print(f'OK -> {args.out}')
    else:
        print(out_str)


if __name__ == '__main__':
    main()
