#!/usr/bin/env node
// Clean-room headless native Blockbench multi-view renderer (Blender-free Stage 1 & QA).
// Loads a saved `.bbmodel` in an offline Blockbench Web build via Playwright,
// hides grid/gizmos/outlines, auto-frames consistent foot-to-head cameras, and
// captures crisp PNG views (`front`, `side`, `side_left`, `back`, `front35`)
// ready for `compare_4view_fidelity.py` (50% blue/green overlay & IoU audit).
//
// Usage:
//   BLOCKBENCH_WEB_ROOT=/path/to/blockbench-web \
//   node render_bb_4view.cjs input.bbmodel ./out_dir [--size 640] [--animation idle --time 0.5]

'use strict';

const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const os = require('node:os');

function loadPlaywright() {
  const bundled = path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
  for (const candidate of [process.env.PLAYWRIGHT_MODULE, 'playwright', bundled].filter(Boolean)) {
    try { return require(candidate); } catch (err) { if (err.code !== 'MODULE_NOT_FOUND') throw err; }
  }
  throw new Error('Set PLAYWRIGHT_MODULE or install playwright.');
}

async function startOfflineServer() {
  if (process.env.BLOCKBENCH_LOCAL_URL) {
    const u = new URL(process.env.BLOCKBENCH_LOCAL_URL);
    if (u.protocol !== 'http:' || u.hostname !== '127.0.0.1') {
      throw new Error('BLOCKBENCH_LOCAL_URL must point to http://127.0.0.1:<port>.');
    }
    return { origin: u.origin, server: null };
  }
  if (!process.env.BLOCKBENCH_WEB_ROOT) {
    throw new Error('Set BLOCKBENCH_WEB_ROOT (offline Blockbench web dir) or BLOCKBENCH_LOCAL_URL.');
  }
  const root = fs.realpathSync(process.env.BLOCKBENCH_WEB_ROOT);
  fs.accessSync(path.join(root, 'index.html'));
  const mime = {
    '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
    '.css': 'text/css', '.wasm': 'application/wasm', '.json': 'application/json',
    '.png': 'image/png', '.svg': 'image/svg+xml', '.woff2': 'font/woff2',
  };
  const server = http.createServer((req, res) => {
    try {
      const url = new URL(req.url, 'http://localhost');
      const file = fs.realpathSync(path.resolve(root, '.' + decodeURIComponent(url.pathname)));
      if (!file.startsWith(root + path.sep) || !fs.statSync(file).isFile()) throw new Error();
      res.setHeader('content-type', mime[path.extname(file)] || 'application/octet-stream');
      fs.createReadStream(file).on('error', () => res.destroy()).pipe(res);
    } catch {
      res.writeHead(404).end();
    }
  });
  await new Promise((resolve, reject) => server.once('error', reject).listen(0, '127.0.0.1', resolve));
  return { origin: 'http://127.0.0.1:' + server.address().port, server };
}

function parseArgs(argv) {
  const opts = { model: null, outDir: null, size: 640, animation: null, time: 0, views: 'front,side,side_left,back,front35' };
  const positional = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--size') opts.size = parseInt(argv[++i], 10);
    else if (a === '--animation') opts.animation = argv[++i];
    else if (a === '--time') opts.time = parseFloat(argv[++i]);
    else if (a === '--views') opts.views = argv[++i];
    else positional.push(a);
  }
  opts.model = positional[0];
  opts.outDir = positional[1];
  if (!opts.model || !opts.outDir) {
    throw new Error('Usage: node render_bb_4view.cjs <model.bbmodel> <out_dir> [--size 640] [--animation name --time sec]');
  }
  return opts;
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const pw = loadPlaywright();
  const { origin, server } = await startOfflineServer();
  fs.mkdirSync(opts.outDir, { recursive: true });
  const source = fs.readFileSync(opts.model, 'utf8');
  const viewList = opts.views.split(',').map(s => s.trim()).filter(Boolean);

  let browser;
  try {
    const chrome = process.env.CHROMIUM_EXECUTABLE || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
    browser = await pw.chromium.launch({
      headless: true,
      ...(fs.existsSync(chrome) ? { executablePath: chrome } : {}),
      args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--js-flags=--max-old-space-size=4096'],
    });
    const page = await browser.newPage({ viewport: { width: opts.size + 160, height: opts.size + 160 } });
    page.setDefaultTimeout(60000);
    await page.route('**/*', r => (
      r.request().url().startsWith(origin + '/') || r.request().url().startsWith('data:')
        ? r.continue() : r.abort()
    ));
    await page.goto(origin + '/index.html');
    await page.waitForFunction(() => typeof Codecs !== 'undefined' && typeof Preview !== 'undefined' && Preview.selected);

    const renders = await page.evaluate(async ({ source, size, animation, time, viewList }) => {
      Codecs.project.load(JSON.parse(source), { path: 'render_target.bbmodel', no_file: true });
      if (typeof unselectAllElements === 'function') unselectAllElements();
      if (typeof updateSelection === 'function') updateSelection();

      // Hide helper grids, axes, and outlines for clean silhouette/color renders
      if (typeof Canvas !== 'undefined') {
        if (Canvas.grid_box) Canvas.grid_box.visible = false;
        if (Canvas.outline) Canvas.outline.visible = false;
        if (Canvas.gizmos) Canvas.gizmos.forEach(g => { g.visible = false; });
      }
      if (typeof settings !== 'undefined' && settings.grids) settings.grids.value = false;

      if (animation && typeof Animation !== 'undefined') {
        const clip = Animation.all.find(a => a.name === animation);
        if (!clip) throw new Error('Animation not found: ' + animation);
        if (typeof Modes !== 'undefined' && Modes.options && Modes.options.animate) {
          Modes.options.animate.select();
        }
        clip.select();
        if (typeof Timeline !== 'undefined') {
          Timeline.setTime(time);
          Animator.preview();
        }
      }

      // Compute world bounding box of visible geometry
      const box = new THREE.Box3();
      if (typeof Canvas !== 'undefined' && Canvas.outliner) {
        Canvas.outliner.updateMatrixWorld(true);
      }
      Cube.all.forEach(c => {
        if (c.visibility !== false && c.mesh) {
          c.mesh.updateMatrixWorld(true);
          box.expandByObject(c.mesh);
        }
      });
      if (box.isEmpty()) throw new Error('Loaded .bbmodel has no visible geometry.');

      const center = new THREE.Vector3();
      const dims = new THREE.Vector3();
      box.getCenter(center);
      box.getSize(dims);
      const radius = Math.max(dims.x, dims.y, dims.z) * 0.65;
      const dist = Math.max(radius * 4.5, 40);

      // Standard Bedrock model faces -Z; azimuth angles around +Y
      const camAngles = {
        front:     [0, 0],
        side:      [90, 0],     // right profile (+X)
        side_left: [-90, 0],    // left profile (-X)
        back:      [180, 0],
        front35:   [35, 8],
        top:       [0, 88],
      };

      const prev = Preview.selected;
      prev.resize(size, size);
      const out = {};

      for (const name of viewList) {
        const pair = camAngles[name];
        if (!pair) continue;
        const [yawDeg, pitchDeg] = pair;
        const yaw = THREE.MathUtils.degToRad(yawDeg);
        const pitch = THREE.MathUtils.degToRad(pitchDeg);

        // Front looks from -Z toward origin
        const vx = Math.sin(yaw) * Math.cos(pitch);
        const vy = Math.sin(pitch);
        const vz = -Math.cos(yaw) * Math.cos(pitch);

        prev.setOrthographicMode(true);
        prev.camOrtho.position.set(center.x + vx * dist, center.y + vy * dist, center.z + vz * dist);
        prev.controls.target.copy(center);
        const halfH = Math.max(dims.y, dims.x, dims.z) * 0.62;
        prev.camOrtho.zoom = (prev.height / 2) / (halfH * 16);
        prev.camOrtho.updateProjectionMatrix();
        prev.controls.update();
        prev.render();

        out[name] = prev.canvas.toDataURL('image/png');
      }
      return {
        stats: { cubes: Cube.all.length, groups: Group.all.length, bbox_size: [dims.x, dims.y, dims.z] },
        images: out,
      };
    }, { source, size: opts.size, animation: opts.animation, time: opts.time, viewList });

    for (const [name, dataUrl] of Object.entries(renders.images)) {
      const b64 = dataUrl.replace(/^data:image\/png;base64,/, '');
      fs.writeFileSync(path.join(opts.outDir, `bb_${name}.png`), Buffer.from(b64, 'base64'));
    }
    fs.writeFileSync(path.join(opts.outDir, 'render_manifest.json'), JSON.stringify({
      model: path.resolve(opts.model),
      animation: opts.animation,
      time: opts.time,
      views: Object.keys(renders.images),
      ...renders.stats,
    }, null, 2));
    console.log(JSON.stringify({ ok: true, outDir: opts.outDir, ...renders.stats, views: Object.keys(renders.images) }));
  } finally {
    if (browser) await browser.close();
    if (server) await new Promise(resolve => server.close(resolve));
  }
}

main().catch(err => {
  console.error(err.message || err);
  process.exitCode = 1;
});
