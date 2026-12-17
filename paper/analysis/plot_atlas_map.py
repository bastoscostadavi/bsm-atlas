#!/usr/bin/env python3
"""Print the two website maps side by side as a vector PDF.

Run after prepare_catalogue_snapshot.py, or use the saved map inputs. Uses
Chrome/Chromium or WeasyPrint for the base map, then Node.js and pdfLaTeX
for the data-driven callouts.
"""
import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent

# Both maps use the full map's coordinate frame, so that their matter rings
# have the same diameter. The website supplies the wedges, colours and keys.
STYLE = """
@page { size: 1200px 642px; margin: 0; }
html, body { margin: 0; width: 1200px; height: 642px; }
body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
#panels { display: flex; justify-content: space-between; }
.panel { width: 592px; height: 584px; display: grid; place-items: center; }
.panel > svg { display: block; height: 584px; width: 584px; }
.map-legend { display: flex; justify-content: center; gap: 38px; margin: 8px 0 0;
              font-size: 16px; line-height: 1.1; }
.map-key-label { font-size: 14px; }
.map-swatch { min-width: 31px; height: 19px; line-height: 19px; font-size: 12px; }
.map-gradient { width: 120px; height: 11px; }
"""

DRAW = """
const {chart, values} = JSON.parse(document.getElementById('payload').textContent);
const panels = [...document.querySelectorAll('.panel')];
// The live canvas adds white dividers to neighbouring arcs that are wide
// enough to distinguish. Preserve those lines in the website's vector export.
const proto = CanvasRenderingContext2D.prototype;
let lines = [], start, end;
for (const method of ['beginPath', 'moveTo', 'lineTo', 'stroke']) {
  const original = proto[method];
  proto[method] = function (...args) {
    if (method === 'beginPath') { start = end = null; }
    if (method === 'moveTo') start = args;
    if (method === 'lineTo') end = args;
    if (method === 'stroke' && start && end) {
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      for (const [key, val] of Object.entries({x1:start[0], y1:start[1], x2:end[0], y2:end[1],
          stroke:this.strokeStyle, 'stroke-width':this.lineWidth})) line.setAttribute(key, val);
      lines.push(line);
    }
    return original.apply(this, args);
  };
}
let frame;
for (const [i, panel] of panels.entries()) {
  lines = [];
  const view = AtlasMap.mount(panel, {data:chart, ...values, semisimpleOnly:i === 1});
  if (i === 0) {
    const legend = panel.querySelector('.map-legend');
    legend.querySelector('.map-download').remove();
    legend.querySelector('.map-note').remove();
    document.body.appendChild(legend);
  }
  const svg = new DOMParser().parseFromString(view.toSVG(), 'image/svg+xml').documentElement;
  if (i === 0) frame = svg.getAttribute('viewBox');
  svg.setAttribute('viewBox', frame);
  svg.querySelectorAll('title').forEach(title => title.remove());
  svg.append(...lines);
  panel.replaceChildren(svg);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chrome', help='Path to Chrome or Chromium')
    parser.add_argument('--engine', choices=('auto', 'chrome', 'weasyprint'), default='auto')
    parser.add_argument('--output', type=Path, default=HERE.parent / 'icml2027/figures/atlas_map.pdf')
    args = parser.parse_args()
    mac_chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    chrome = args.chrome or shutil.which('chromium') or shutil.which('google-chrome')
    if not chrome and mac_chrome.exists():
        chrome = str(mac_chrome)
    if not chrome and args.engine == 'chrome':
        parser.error('Pass --chrome pointing to a Chrome or Chromium executable.')
    with gzip.open(HERE / 'data/atlas_map_inputs.json.gz', 'rt') as handle:
        inputs = json.load(handle)
    renderer = inputs.pop('renderer')
    checksums = inputs.pop('sha256')
    if any(sha256(value.encode()).hexdigest() != checksums[k] for k, value in renderer.items()):
        raise ValueError('The archived website rendering assets have changed.')
    serialized = json.dumps(inputs, ensure_ascii=False).replace('<', r'\u003c')
    payload = json.dumps({**inputs, 'renderer': renderer})
    node_command = ['node', str(HERE / 'render_atlas_map.mjs')]
    output = args.output.resolve()
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        html = work / 'figure.html'
        page = ('<!doctype html><meta charset="utf-8"><title>BSM Atlas</title><style>'
                + renderer['field-catalogue.css'] + STYLE + '</style>')
        html.write_text(page
                        + '<div id="panels"><div class="panel"></div><div class="panel"></div></div>'
                        + '<script id="payload" type="application/json">' + serialized + '</script>'
                        + '<script>' + renderer['atlas-map.js'] + '</script><script>' + DRAW + '</script>')
        target = work / 'atlas_map.pdf'
        if chrome and args.engine != 'weasyprint':
            try:
                subprocess.run([chrome, '--headless', '--disable-gpu', '--no-first-run',
                                '--no-pdf-header-footer', '--user-data-dir=' + str(work / 'profile'),
                                '--print-to-pdf=' + str(target), html.as_uri()], check=True, timeout=120)
            except (subprocess.SubprocessError, OSError):
                if args.engine == 'chrome':
                    raise
                target.unlink(missing_ok=True)
        if not target.exists():
            panels = subprocess.run(node_command, input=payload, text=True, capture_output=True)
            if panels.returncode:
                raise RuntimeError(panels.stderr)
            # Explicit centring also works on paged-media renderers without grid.
            html.write_text(page + '<style>.panel{display:block}.panel svg{margin:0 auto}</style>'
                            + panels.stdout)
            env = os.environ.copy()
            if Path('/opt/homebrew/lib/libpango-1.0.dylib').exists():
                env.setdefault('DYLD_FALLBACK_LIBRARY_PATH', '/opt/homebrew/lib')
            subprocess.run(['weasyprint', '--quiet', str(html), str(target)],
                           check=True, timeout=180, env=env)
        anchors = subprocess.run([*node_command, '--anchors'], input=payload, text=True,
                                 stdout=subprocess.PIPE, check=True)
        (work / 'anchors.tex').write_text(anchors.stdout)
        subprocess.run(['pdflatex', '-halt-on-error', '-interaction=nonstopmode',
                        str(HERE / 'map_annotations.tex')], cwd=work, check=True, timeout=90)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / 'map_annotations.pdf', output)
    print(output)


if __name__ == '__main__':
    main()
