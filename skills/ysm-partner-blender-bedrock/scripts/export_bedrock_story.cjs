#!/usr/bin/env node
// Headless bridge to Blockbench's native project and Bedrock animation codecs.
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const assert = require('node:assert/strict');
const os = require('node:os');

function playwright() {
  const bundled = path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
  for (const name of [process.env.PLAYWRIGHT_MODULE, 'playwright', bundled].filter(Boolean)) {
    try { return require(name); } catch (err) { if (err.code !== 'MODULE_NOT_FOUND') throw err; }
  }
  throw Error('Set PLAYWRIGHT_MODULE or install playwright.');
}

async function localBundle() {
  if (process.env.BLOCKBENCH_LOCAL_URL) {
    const origin = new URL(process.env.BLOCKBENCH_LOCAL_URL);
    if (origin.protocol !== 'http:' || origin.hostname !== '127.0.0.1') throw Error('Expected loopback Blockbench URL.');
    return {origin:origin.origin};
  }
  if (!process.env.BLOCKBENCH_WEB_ROOT) throw Error('Set BLOCKBENCH_WEB_ROOT to the offline Blockbench web build or set BLOCKBENCH_LOCAL_URL.');
  const root = fs.realpathSync(process.env.BLOCKBENCH_WEB_ROOT);
  fs.accessSync(path.join(root, 'index.html'));
  const mime = {'.html':'text/html', '.js':'text/javascript', '.mjs':'text/javascript', '.css':'text/css', '.wasm':'application/wasm', '.json':'application/json'};
  const server = http.createServer((req, res) => {
    try {
      const url = new URL(req.url, 'http://localhost');
      const file = fs.realpathSync(path.resolve(root, '.' + decodeURIComponent(url.pathname)));
      if (!file.startsWith(root + path.sep) || !fs.statSync(file).isFile()) throw Error();
      res.setHeader('content-type', mime[path.extname(file)] || 'application/octet-stream');
      fs.createReadStream(file).on('error', () => res.destroy()).pipe(res);
    } catch { res.writeHead(404).end(); }
  });
  await new Promise((resolve,reject) => server.once('error',reject).listen(0,'127.0.0.1',resolve));
  return {origin:'http://127.0.0.1:' + server.address().port, server};
}

async function run(input, output, mode, story) {
  const pw = playwright();
  const {origin, server} = await localBundle();
  let browser;
  try {
    const chrome = process.env.CHROMIUM_EXECUTABLE || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
    browser = await pw.chromium.launch({headless:true,...(fs.existsSync(chrome) ? {executablePath:chrome} : {}),
      args:['--use-angle=swiftshader','--enable-unsafe-swiftshader','--js-flags=--max-old-space-size=4096']});
    const page = await browser.newPage();
    page.setDefaultTimeout(60000);
    await page.route('**/*', r => r.request().url().startsWith(origin+'/') || r.request().url().startsWith('data:') ? r.continue() : r.abort());
    await page.goto(origin + '/index.html');
    await page.waitForFunction(() => typeof Codecs !== 'undefined' && Codecs.project && AnimationCodec.codecs.bedrock);
    const result = await page.evaluate(({source, mode, story}) => {
      Codecs.project.load(JSON.parse(source), {path:'audit.bbmodel',no_file:true});
      const codec = AnimationCodec.codecs.bedrock;
      if (mode === '--probe') {
        const clips = Animation.all.slice();
        const imported = story ? codec.loadFile({json:JSON.parse(story),path:'story.animation.json'}):[];
        return {bones:Group.all.length,cubes:Cube.all.length,names:clips.map(a=>a.name),
          keys:clips.reduce((s,a)=>s+Object.values(a.animators).reduce((v,tr)=>v+tr.keyframes.length,0),0),
          imported_story:imported.map(a=>({name:a.name,length:a.length}))};
      }
      const val = codec.compileFile(Animation.all);
      return typeof val==='string' ? JSON.parse(val) : val;
    }, {source:fs.readFileSync(input,'utf8'),mode,story:story && fs.readFileSync(story,'utf8')});
    if (story) assert.deepEqual(result.imported_story.map(s=>s.name).sort(),Object.keys(JSON.parse(fs.readFileSync(story)).animations).sort());
    fs.writeFileSync(output,JSON.stringify(result),{flag:'wx'});
  } finally {
    if (browser) await browser.close();
    if (server) await new Promise(resolve=>server.close(resolve));
  }
}
run(...process.argv.slice(2)).catch(err=>{console.error(err.message);process.exitCode=1});
