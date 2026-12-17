# -*- coding: utf-8 -*-
"""安装前先运行：把分块文件合并为完整 JSON（Python 标准库即可）"""
import json, os
here = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(os.path.join(here, 'merge_manifest.json'), encoding='utf-8'))
for target, info in m.items():
    out = []
    for part in info['parts']:
        with open(os.path.join(here, part), encoding='utf-8') as f:
            out.append(f.read())
    merged = ''.join(out)
    assert len(merged) == info['chars'], f'{target} 长度不符'
    with open(os.path.join(here, target), 'w', encoding='utf-8') as f:
        f.write(merged)
    print('merged', target, len(merged))
print('全部合并完成，现在可按 INSTALL.md 安装。')
