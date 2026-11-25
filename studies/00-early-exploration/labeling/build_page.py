"""template.html に出題一覧を埋め込んで site/index.html を作る。"""
import json
from pathlib import Path
here = Path(__file__).parent
items = json.load(open(here / 'items_public.json'))
html = (here / 'site' / 'template.html').read_text().replace('__ITEMS__', json.dumps(items, ensure_ascii=False))
(here / 'site' / 'index.html').write_text(html)
print('ok', len(html))
