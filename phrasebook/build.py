# Inline data.json into src.html -> index.html
# data.json rows: ja,en,de,fr,es,it,ko,zh,th,ar, ko_kana, zh_pinyin, th_roman, ar_roman, ru
import json
d=json.load(open('data.json'));s=open('src.html').read()
open('index.html','w').write(s.replace('/*DATA*/',json.dumps(d,ensure_ascii=False,separators=(',',':'))))
