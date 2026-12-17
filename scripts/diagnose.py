# -*- coding: utf-8 -*-
"""
诊断模式：基于 cn-math-taxonomy 数据包（CC BY-NC 4.0）的先修图与题库，
从"薄弱知识点"沿 hard 边回溯根因，输出补学顺序、配套题目与课标引用。

与打标模式（recall.py）的关系：
  - recall.py 负责"这道题考哪个考点"（tiku 28 学科细粒度叶子图谱）
  - diagnose.py 负责"这个知识点没学会，根子在哪一步"（本包教材章节型知识点 + 先修图）
  - 两者不做 ID 映射；由教师确认薄弱点后，用知识点名称/ID 调用本脚本

用法:
  # 1. 按名称检索知识点（先找到 ID）
  python diagnose.py --find 配方法
  python diagnose.py --find 二次函数 --subject math --grade 9

  # 2. 诊断一个知识点（回溯根因链 + 补学顺序）
  python diagnose.py --target cnm_221
  python diagnose.py --target 配方法

  # 3. 诊断多个薄弱点，合并补学清单
  python diagnose.py --target cnm_221,cnm_h043

  # 4. 只回溯 hard 边（默认 hard + soft 分层）；限制深度
  python diagnose.py --target 配方法 --hard-only --depth 3

  # 5. 列出某册全部知识点
  python diagnose.py --list --grade 9 --semester 下

  # 6. 输出 JSON 文件
  python diagnose.py --target 配方法 --out 诊断结果.json

输出: JSON（结构见 README 或 --help），含 target / root_causes / learning_path / questions / standards / warnings
"""
import argparse
import json
import os
import sys
from collections import defaultdict

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'data', 'diagnosis')

# 教材版本核实状态：与 README 对齐，仅数学；用于给 chapter 打警示
UNVERIFIED = {
    '九下': '非官方、待核（人教社九下 2024 版尚未发布，预计 2027 春启用，本包目录为第三方推定）',
    '四下': '新版未出，现行版（单元号由本图谱暂定）',
    '六下': '新版未出，现行版（比/扇形统计图/数与形的新去向待核）',
}
SUBJECT_NAMES = {
    'math': '数学', 'chinese': '语文', 'english': '英语', 'physics': '物理',
    'chemistry': '化学', 'biology': '生物', 'history': '历史', 'geography': '地理',
    'morality': '道德与法治', 'politics': '思想政治', 'science': '科学',
    'ai_literacy': '人工智能素养',
}


def load(name):
    with open(os.path.join(DATA_DIR, name), encoding='utf-8') as f:
        return json.load(f)


class Graph:
    def __init__(self):
        self.topics = load('topics.json')
        self.deps = load('dependencies.json')
        self.questions = load('questions.json')
        self.std_all = load('cn-curriculum-standards.json')
        self.by_id = {t['id']: t for t in self.topics}
        self.std_by_id = {}
        items = self.std_all.get('items', [])
        if isinstance(items, list):
            for s in items:
                if isinstance(s, dict) and s.get('id'):
                    self.std_by_id[s['id']] = s
        # 先修邻接：topicId -> [(prerequisiteId, strength, reason)]
        self.pre = defaultdict(list)
        self.post = defaultdict(list)
        for d in self.deps:
            self.pre[d['topicId']].append((d['prerequisiteId'], d.get('strength', 'soft'), d.get('reason', '')))
            self.post[d['prerequisiteId']].append((d['topicId'], d.get('strength', 'soft')))
        # 题库索引
        self.q_by_topic = defaultdict(list)
        for q in self.questions:
            self.q_by_topic[q.get('topicId')].append(q)

    def subject_of(self, t):
        """数学缺 subject 字段，按 id 前缀补齐"""
        return t.get('subject') or ('math' if t['id'].startswith('cnm_') else 'unknown')

    def grade_label(self, g):
        return {
            1: '小学一年级', 2: '小学二年级', 3: '小学三年级', 4: '小学四年级',
            5: '小学五年级', 6: '小学六年级', 7: '初中七年级', 8: '初中八年级',
            9: '初中九年级', 10: '高一', 11: '高二', 12: '选必一', 13: '选必二', 14: '选必三',
        }.get(g, str(g))

    def topic_brief(self, t):
        return {
            'id': t['id'], 'name': t['name'],
            'grade': t.get('grade'), 'grade_label': self.grade_label(t.get('grade')),
            'semester': t.get('semester'), 'chapter': t.get('chapter', ''),
            'subject': self.subject_of(t),
        }

    def find(self, keyword, subject=None, grade=None, limit=20):
        """按名称（子串）或 ID 检索，返回候选列表"""
        kw = keyword.strip()
        out = []
        for t in self.topics:
            if subject and self.subject_of(t) != subject:
                continue
            if grade and t.get('grade') != grade:
                continue
            if t['id'].lower() == kw.lower() or kw in t['name']:
                out.append(self.topic_brief(t))
        out.sort(key=lambda x: (x['grade'] or 0, x['name']))
        return out[:limit]

    def resolve(self, ref, subject=None, grade=None):
        """把用户输入（ID 或名称）解析为唯一 topic；名称歧义时返回 None 并给出候选"""
        ref = ref.strip()
        if ref in self.by_id:
            return self.by_id[ref], None
        cands = self.find(ref, subject=subject, grade=grade, limit=50)
        exact = [c for c in cands if c['name'] == ref]
        if len(exact) == 1:
            return self.by_id[exact[0]['id']], None
        if len(cands) == 1:
            return self.by_id[cands[0]['id']], None
        return None, cands

    def backtrack(self, tid, hard_only=False, depth=6):
        """从目标沿先修边向上回溯，返回分层根因与拓扑补学顺序"""
        layers, visited, frontier = [], set(), [tid]
        visited.add(tid)
        for _ in range(depth):
            nxt = []
            layer = []
            for cur in frontier:
                for pid, strength, reason in self.pre.get(cur, []):
                    if hard_only and strength != 'hard':
                        continue
                    layer.append({'id': pid, 'strength': strength, 'depends_on': cur, 'reason': reason})
                    if pid not in visited:
                        visited.add(pid)
                        nxt.append(pid)
            if not layer:
                break
            layers.append(layer)
            frontier = nxt
        # 补学顺序：去重后按"先修在前"的拓扑顺序，同级按年级低到高
        nodes = [tid]
        for layer in layers:
            for e in layer:
                if e['id'] not in nodes:
                    nodes.append(e['id'])
        indeg = {n: 0 for n in nodes}
        out = defaultdict(list)
        for layer in layers:
            for e in layer:
                if e['id'] in indeg and e['depends_on'] in indeg:
                    indeg[e['id']] += 1
                    out[e['depends_on']].append(e['id'])
        ready = [n for n in nodes if indeg[n] == 0]
        order = []
        while ready:
            ready.sort(key=lambda n: (self.by_id[n].get('grade') or 99, self.by_id[n].get('name', '')))
            n = ready.pop(0)
            order.append(n)
            for m in out.get(n, []):
                indeg[m] -= 1
                if indeg[m] == 0:
                    ready.append(m)
        for n in nodes:
            if n not in order:
                order.append(n)
        return layers, [self.topic_brief(self.by_id[n]) for n in order if n in self.by_id]

    def questions_for(self, tid, limit=6):
        qs = []
        dq = self.by_id[tid].get('diagnostic_question') or {}
        if dq.get('question'):
            qs.append({'source': 'diagnostic_question', 'prompt': dq['question'],
                       'answer': dq.get('answer', ''), 'type': '诊断题'})
        for q in self.q_by_topic.get(tid, [])[:limit]:
            qs.append({'source': 'question_bank', 'id': q.get('id'), 'prompt': q.get('prompt', ''),
                       'answer': q.get('answer', ''), 'difficulty': q.get('difficulty', ''),
                       'type': q.get('type', '')})
        return qs

    def standards_for(self, t):
        out = []
        for ref in t.get('standards', []) or []:
            sid = ref.get('id') if isinstance(ref, dict) else ref
            item = self.std_by_id.get(sid)
            if item:
                out.append({'id': sid, 'text': item.get('text', ''),
                            'verbatim': item.get('verbatim'),
                            'confidence': ref.get('confidence') if isinstance(ref, dict) else None})
            else:
                out.append({'id': sid, 'text': '（课标条目未在本包标准表中找到，可能为其他学科分组）',
                            'confidence': ref.get('confidence') if isinstance(ref, dict) else None})
        return out

    def warnings_for(self, t):
        w = []
        ch = t.get('chapter', '')
        for key, msg in UNVERIFIED.items():
            if ch.startswith(key):
                w.append(msg)
        if self.subject_of(t) == 'math' and 'subject' not in t:
            w.append('数据字段提示：数学知识点无 subject 字段，本脚本按 cnm_ 前缀识别为数学')
        return w

    def diagnose(self, tid, hard_only=False, depth=6, with_questions=True, qlimit=6):
        t = self.by_id[tid]
        layers, path = self.backtrack(tid, hard_only=hard_only, depth=depth)
        root_causes = []
        for layer in layers:
            group = []
            for e in layer:
                item = self.topic_brief(self.by_id[e['id']])
                item.update({'strength': e['strength'], 'depends_on': e['depends_on'], 'reason': e['reason']})
                item['warnings'] = self.warnings_for(self.by_id[e['id']])
                group.append(item)
            root_causes.append(group)
        result = {
            'target': self.topic_brief(t),
            'description': t.get('description', ''),
            'mastery_criteria': t.get('mastery_criteria', []),
            'mode': 'hard-only' if hard_only else 'hard+soft',
            'depth': depth,
            'root_causes_by_layer': root_causes,
            'learning_path': path,
            'standards': self.standards_for(t),
            'warnings': self.warnings_for(t),
        }
        if with_questions:
            result['questions'] = self.questions_for(tid, limit=qlimit)
        return result


def main():
    ap = argparse.ArgumentParser(description='诊断模式：沿先修图回溯薄弱知识点的根因')
    ap.add_argument('--find', help='按名称/ID 检索知识点（返回候选，不做诊断）')
    ap.add_argument('--target', help='要诊断的知识点 ID 或名称，逗号分隔可多个')
    ap.add_argument('--list', action='store_true', help='列出匹配的知识点（配合 --grade/--semester/--subject）')
    ap.add_argument('--subject', help='限定学科，如 math/chinese；数学可省略')
    ap.add_argument('--grade', type=int, help='限定年级（数字 1-14）')
    ap.add_argument('--semester', help='限定册次：上/下/全')
    ap.add_argument('--hard-only', action='store_true', help='只回溯 hard 边')
    ap.add_argument('--depth', type=int, default=6, help='回溯层数（默认 6）')
    ap.add_argument('--no-questions', action='store_true', help='不输出题目')
    ap.add_argument('--q-limit', type=int, default=6, help='每点题库题目数上限（默认 6）')
    ap.add_argument('--out', help='输出 JSON 文件路径（默认 stdout）')
    args = ap.parse_args()

    g = Graph()

    if args.find:
        cands = g.find(args.find, subject=args.subject, grade=args.grade)
        payload = {'query': args.find, 'count': len(cands), 'candidates': cands}
    elif args.list:
        items = []
        for t in g.topics:
            if args.subject and g.subject_of(t) != args.subject:
                continue
            if args.grade and t.get('grade') != args.grade:
                continue
            if args.semester and t.get('semester') != args.semester:
                continue
            items.append(g.topic_brief(t))
        payload = {'count': len(items), 'topics': items[:500]}
    elif args.target:
        diagnoses = []
        ambiguous = []
        for ref in [x.strip() for x in args.target.split(',') if x.strip()]:
            t, cands = g.resolve(ref, subject=args.subject, grade=args.grade)
            if t is None:
                ambiguous.append({'query': ref, 'candidates': cands})
                continue
            diagnoses.append(g.diagnose(t['id'], hard_only=args.hard_only, depth=args.depth,
                                        with_questions=not args.no_questions, qlimit=args.q_limit))
        if not diagnoses and ambiguous:
            payload = {'error': '知识点名称有歧义，请用 --find 确认 ID 后重试', 'ambiguous': ambiguous}
        else:
            payload = {
                'data_source': 'cn-math-taxonomy v2026.12.11（CC BY-NC 4.0，须署名）',
                'note': '根因链为 AI 判断、未经教师审核；教材待核册次已在 warnings 中标注。教学决策前请教师复核。',
                'diagnoses': diagnoses,
            }
            if ambiguous:
                payload['ambiguous'] = ambiguous
    else:
        print(json.dumps({'error': '需要 --find / --target / --list 之一'}, ensure_ascii=False))
        sys.exit(1)

    out_str = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(out_str)
        print('OK -> ' + args.out)
    else:
        print(out_str)


if __name__ == '__main__':
    main()
