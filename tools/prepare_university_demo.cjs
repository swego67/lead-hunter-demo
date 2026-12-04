/* Prepare an offline fictional demo from an already accepted Windows build.
 * Does not read data/, rebuild frontend, contact providers or publish anything.
 * Run: node tools/prepare_university_demo.cjs
 */
const fs = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {execFileSync} = require('node:child_process');
const root = path.resolve(__dirname, '..');
const version = '0.28.1';
const name = `Lead-Hunter-DEMO-${version}`;
const parent = path.join(root, '.runtime', 'university-demo');
const folder = path.join(parent, name);
const archive = path.join(parent, `${name}.zip`);

async function main() {
  const source = path.join(root, '.runtime', `desktop-release-${version}`, 'win-unpacked');
  const driver = path.join(root, '.venv/Lib/site-packages/playwright/driver/package');
  const python = path.join(root, '.venv/Scripts/python.exe');
  await fs.access(path.join(source, 'Lead Hunter.exe'));
  await fs.access(python);
  const {_electron} = require(driver);
  for (const target of [folder, archive]) {
    try { await fs.access(target); throw new Error(`Already exists; keep the previous demo: ${target}`); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
  }
  await fs.mkdir(parent, {recursive:true});
  await fs.mkdir(folder); // Never merge an existing workspace or private database.
  await fs.cp(source, path.join(folder, 'app'), {recursive:true, errorOnExist:true, force:false});
  await fs.writeFile(path.join(folder, 'start-demo.cmd'),
    '@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\nstart "" "%~dp0app\\Lead Hunter.exe" "--data-dir=%~dp0demo-data"\r\n', 'ascii');
  await fs.copyFile(path.join(root, 'docs/UNIVERSITY_DEMO.md'), path.join(folder, 'READ-ME.md'));
  const env = {...process.env}; delete env.ELECTRON_RUN_AS_NODE;
  const report = {version, fictional_only:true, external_requests:[], errors:[]};
  let app, origin;
  const launch = async () => {
    origin = undefined;
    app = await _electron.launch({executablePath:path.join(folder, 'app/Lead Hunter.exe'),
      args:[`--data-dir=${path.join(folder, 'demo-data')}`], env, timeout:45000});
    await app.evaluate(({BrowserWindow}) => BrowserWindow.getAllWindows().forEach(w => w.hide()));
    const page = await app.firstWindow();
    page.on('pageerror', error => report.errors.push(error.message));
    page.on('request', request => {
      const url = request.url();
      if (/^https?:/.test(url) && new URL(url).hostname !== '127.0.0.1') report.external_requests.push(url);
    });
    await page.waitForURL('**/react/**');
    origin = new URL(page.url()).origin;
    await page.locator('.desktop-titlebar').waitFor();
    return page;
  };
  try {
    let page = await launch();
    const info = await page.evaluate(() => window.leadHunterDesktop.info());
    assert.equal(info.version, version); assert.equal(info.packaged, true);
    const seeded = await page.evaluate(async () => {
      const post = async (url, payload) => {
        const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
        const result = await response.json(); if (!response.ok) throw new Error(result.error || url); return result;
      };
      await post('/api/search', {source:'demo', limit:8});
      const state = await (await fetch('/api/state')).json();
      if (state.companies.length !== 8 || state.companies.some(c => !c.is_demo)) throw new Error('Expected only eight fictional fixtures');
      const company = state.companies.find(c => c.name === 'Линия чистоты');
      await post(`/api/companies/${company.id}/demo`, {title:'Чистое пространство для ваших идей',
        description:'DEMO: вымышленный сайт для учебного показа. Услуги и условия приведены как пример.', base_version:0});
      await post(`/api/companies/${company.id}/demo`, {title:'Порядок начинается с первого шага',
        description:'DEMO: второй вариант первого экрана. Можно сравнить версии и восстановить предыдущую.', base_version:1});
      await post(`/api/companies/${company.id}/draft`, {body:'DEMO · учебный черновик, никому не отправлен. Здравствуйте, команда «Линия чистоты»! Подготовлен пример сайта для обсуждения. Это вымышленная компания.', expected_revision:0});
      await post(`/api/companies/${company.id}/contact`, {status:'На рассмотрении', note:'DEMO: учебная заметка. Контакта с реальной организацией не было.', next_contact:''});
      await post(`/api/companies/${company.id}/pipeline`, {stage:'Демо готово', revision:0, operation_id:crypto.randomUUID().replaceAll('-','')});
      const other = state.companies.find(c => c.name === 'Тихий дом');
      await post(`/api/companies/${other.id}/pipeline`, {stage:'Ответил', revision:0, operation_id:crypto.randomUUID().replaceAll('-','')});
      const job = await post(`/api/companies/${company.id}/analyze`, {});
      return {company_id:company.id, job_id:job.job_id};
    });
    // is_demo analysis uses the controlled local fixture and bundled Chromium.
    let job;
    const deadline = Date.now()+115000;
    do {
      job = await page.evaluate(async id => (await (await fetch('/api/state')).json()).jobs.find(j => j.id === id), seeded.job_id);
      if (job && !['queued','running','stopping'].includes(job.status)) break;
      await new Promise(resolve => setTimeout(resolve, 300));
    } while (Date.now() < deadline);
    assert.equal(job?.status, 'completed', JSON.stringify(job));
    report.controlled_demo_analysis = 'completed';
    await app.close(); app = null;
    page = await launch();
    const saved = await page.evaluate(async () => (await (await fetch('/api/state')).json()).companies);
    assert.equal(saved.length, 8); assert.ok(saved.every(c => c.is_demo));
    await page.locator('.sidebar [data-page=pipeline]').click();
    assert.equal(await page.getByLabel('Этап для Линия чистоты', {exact:true}).inputValue(), 'Демо готово');
    assert.equal(await page.getByLabel('Этап для Тихий дом', {exact:true}).inputValue(), 'Ответил');
    const versions = await page.evaluate(async id => {
      const responses = await Promise.all([1,2].map(v => fetch(`/preview/${id}?version=${v}`)));
      return Promise.all(responses.map(async r => ({status:r.status, html:await r.text()})));
    }, seeded.company_id);
    assert.ok(versions.every(v => v.status === 200));
    assert.ok(versions[0].html.includes('Чистое пространство'));
    assert.ok(versions[1].html.includes('Порядок начинается'));
    assert.equal(report.errors.length, 0); assert.equal(report.external_requests.length, 0);
    report.persistence_after_restart = true;
    report.demo_versions = 2;
    await app.close(); app = null;
    assert.equal(await fetch(origin+'/api/health').then(() => true, () => false), false);
    report.backend_stopped = true;
    report.passed = true;
    await fs.writeFile(path.join(folder, 'DEMO-VALIDATION.json'), JSON.stringify(report, null, 2));
    execFileSync(python, ['-c',
      'import shutil,sys; shutil.make_archive(sys.argv[1], "zip", root_dir=sys.argv[2], base_dir=sys.argv[3])',
      archive.slice(0,-4), parent, name], {stdio:'inherit', timeout:300000});
    const bytes = await fs.readFile(archive);
    const result = {...report, archive, bytes:bytes.length, sha256:createHash('sha256').update(bytes).digest('hex')};
    await fs.writeFile(path.join(parent, 'result.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result, null, 2));
  } finally { if (app) await app.close(); }
}
main().catch(error => { console.error(error); process.exitCode=1; });
