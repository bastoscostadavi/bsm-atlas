/* Mount the archived Atlas renderer without a display server. The website
 * supplies all arcs, strokes, swatch colours, labels, and ordering. */
import fs from 'node:fs';
import vm from 'node:vm';

const {chart, values, renderer} = JSON.parse(fs.readFileSync(0, 'utf8'));
const css = renderer['field-catalogue.css'].match(/:root\s*\{([^}]+)\}/)[1];
const variables = new Map(Array.from(css.matchAll(/(--[\w-]+)\s*:\s*([^;}]+)/g), m => [m[1], m[2]]));
const root = {document: {documentElement: {}}, devicePixelRatio: 1,
  getComputedStyle: () => ({getPropertyValue: name => variables.get(name)}),
  requestAnimationFrame: fn => fn()};
vm.runInNewContext(renderer['atlas-map.js'], root);
// Locate labels in the archived renderer's actual clockwise order. The two
// 584 px panels share a 1028-unit SVG viewBox with centres at x=296 and 904.
function writeAnchors(reduced) {
  const layout = root.AtlasMap.layout(chart, values.firstYears, reduced);
  const n = layout.order.length;
  const count = (name, number) =>
    console.log('\\def\\' + name + 'Count{' + number.toLocaleString('en-US') + '}');
  function pin(name, index, radius) {
    const angle = 2 * Math.PI * index / n, r = radius * 584 / 1028;
    const x = (reduced ? 904 : 296) + r * Math.sin(angle);
    const y = 292 - r * Math.cos(angle);
    console.log('\\coordinate (' + name + ') at (' + x.toFixed(2) + ',' + y.toFixed(2) + ');');
  }
  function arc(name, sector, radius) {
    pin(name, (sector.start + sector.end) / 2, radius);
    count(name, sector.end - sector.start);
  }
  const sm = 'su(3) ⊕ su(2)';
  const find = algebra => (reduced ? layout.sems : layout.fulls).find(s => s.group.algebra === algebra);
  const prefix = reduced ? 'right' : 'left';
  arc(prefix + 'SU', find('su(5)'), reduced ? 157.5 : 177);
  arc(prefix + 'SO', find('so(10)'), reduced ? 157.5 : 177);
  if (reduced) {
    arc('NonAbelian', find(sm), 157.5);
    arc('Largest', layout.cells.reduce((a, b) => a.end - a.start > b.end - b.start ? a : b), 216);
    count('spectra', layout.cells.length);
  } else {
    arc('SM', find(sm + ' ⊕ u(1)'), 177);
    arc('Extra', find(sm + ' ⊕ u(1) ⊕ u(1)'), 177);
    const spike = layout.order.findIndex(i => chart.entries[i].id === 'mssm-matter');
    const refs = chart.entries[layout.order[spike]].referenceCount;
    if (refs !== Math.max(...chart.entries.map(e => e.referenceCount)))
      throw new Error('Check the Figure 1 caption and MSSM spike before replotting');
    pin('MSSM', spike + .5, 490);
    count('MSSM', refs);
    count('theory', n);
  }
}

const element = () => ({style: {}, addEventListener() {}, isConnected: true});
let frame, legend;

function render(semisimpleOnly) {
  const lines = [], canvas = element(), swatches = [], sizeBar = element();
  let start, end;
  const context = {
    beginPath() { start = end = null; },
    moveTo(x, y) { start = [x, y]; }, lineTo(x, y) { end = [x, y]; },
    stroke() {
      if (start && end) lines.push(`<line x1="${start[0]}" y1="${start[1]}" x2="${end[0]}" y2="${end[1]}" stroke="${this.strokeStyle}" stroke-width="${this.lineWidth}"/>`);
    },
    arc() {}, closePath() {}, fill() {}, fillRect() {}, setTransform() {}
  };
  canvas.getContext = () => context;
  const panel = {clientWidth: 592, querySelector: s => s === 'canvas' ? canvas : element(),
    querySelectorAll(selector) {
      if (selector === '.map-size-gradient') return [sizeBar];
      if (selector === '.map-swatch') {
        for (const _ of this.innerHTML.matchAll(/class="map-swatch"/g)) swatches.push(element());
        return swatches;
      }
      return [];
    }};
  const view = root.AtlasMap.mount(panel, {data: chart, ...values, semisimpleOnly});
  if (!semisimpleOnly) {
    let i = 0;
    legend = panel.innerHTML.match(/<figcaption\b.*?<\/figcaption>/s)[0]
      .replace(/<a class="map-download".*?<\/a>/s, '').replace(/<span class="map-note">.*?<\/span>/s, '')
      .replace(/class="map-swatch"/g, () => {
        const {background, color} = swatches[i++].style;
        return `class="map-swatch" style="background:${background};color:${color}"`;
      }).replace(/class="map-gradient map-size-gradient"/,
        `class="map-gradient map-size-gradient" style="background:${sizeBar.style.background}"`);
  }
  let svg = view.toSVG().replace(/<title>.*?<\/title>/gs, '');
  frame ??= svg.match(/viewBox="([^"]+)"/)[1];
  svg = svg.replace(/viewBox="[^"]+"/, `viewBox="${frame}"`).replace('</svg>', lines.join('') + '</svg>');
  const n = view.layout.order.length, arcs = view.layout.sems.length + view.layout.cells.length;
  const expected = arcs + (semisimpleOnly ? 0 : view.layout.fulls.length + n);
  if (n !== chart.entries.length || (svg.match(/<path /g) || []).length !== expected || !lines.length)
    throw new Error('Incomplete map export');
  return '<div class="panel">' + svg + '</div>';
}
if (process.argv.includes('--anchors')) {
  writeAnchors(false);
  writeAnchors(true);
} else {
  const panels = [render(false), render(true)];
  process.stdout.write('<div id="panels">' + panels.join('') + '</div>' + legend);
}
