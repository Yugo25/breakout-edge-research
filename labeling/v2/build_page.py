"""template.html に items_public.json を埋め込んで index.html を作る。"""
from pathlib import Path
h = Path(__file__).parent
t = (h / 'template.html').read_text()
(h / 'index.html').write_text(t.replace('/*ITEMS*/null', (h / 'items_public.json').read_text()))
print('ok', round((h / 'index.html').stat().st_size / 1024), 'KB')
