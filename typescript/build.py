# Uso (dalla cartella typescript/): tsc -p . && python3 build.py
# Aggiorna l'ultimo <script> di index.html con dist/main.js: HTML e CSS restano come sono.
import pathlib
here = pathlib.Path(__file__).parent
p = here / 'index.html'
html = p.read_text()
js = (here / 'dist' / 'main.js').read_text()
start = html.rindex('<script>'); end = html.rindex('</script>')
p.write_text(html[:start] + '<script>\n{\n' + js + '\n}\n' + html[end:])
