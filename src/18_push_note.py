# -*- coding: utf-8 -*-
"""18_push_note.py — 向 PushPlus 推送任意文本（用于重大事件提醒/临时消息/报告推送）。
用法:
  python 18_push_note.py "标题" "内容"
  python 18_push_note.py "标题" --file 路径
"""
import json
import os
import sys

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cfg = json.load(open(os.path.join(ROOT, 'state', 'push_config.json'), encoding='utf-8'))
title = sys.argv[1] if len(sys.argv) > 1 else '588200 提醒'
if len(sys.argv) > 3 and sys.argv[2] == '--file':
    content = open(sys.argv[3], encoding='utf-8').read()
else:
    content = sys.argv[2] if len(sys.argv) > 2 else ''
r = requests.post('https://www.pushplus.plus/send',
                  json={'token': cfg['token'], 'title': title, 'content': content, 'template': 'markdown'},
                  timeout=20)
print(r.status_code, r.text[:150])
