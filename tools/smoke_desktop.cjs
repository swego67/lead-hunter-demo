/* Real packaged Electron, isolated fictional workspace, no external requests. */
const path=require('node:path');
const fs=require('node:fs/promises');
const {randomUUID}=require('node:crypto');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const {_electron}=require(path.join(root,'.venv/Lib/site-packages/playwright/driver/package'));
async function main(){
 const folder=path.join(root,'.runtime','desktop-smoke',randomUUID());await fs.mkdir(folder,{recursive:true});
 const executablePath=process.env.LEAD_HUNTER_SMOKE_EXE||path.join(root,'.runtime','desktop-release-'+require('../desktop/package.json').version,'win-unpacked/Lead Hunter.exe');
 const env={...process.env};delete env.ELECTRON_RUN_AS_NODE;
 let app,origin;const report={packaged:true,external_requests:[],errors:[]};
 const launch=async()=>{
   origin=undefined; // A fresh backend selects a new port on every launch.
   app=await _electron.launch({executablePath,args:[`--data-dir=${folder}`],env,timeout:45000});
   const page=await app.firstWindow();if(process.env.LEAD_HUNTER_SMOKE_BACKGROUND==='1')await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows().forEach(w=>{w.webContents.setBackgroundThrottling(false);w.hide();}));page.on('pageerror',e=>report.errors.push(e.message));
   page.on('request',r=>{if(origin&&!r.url().startsWith(origin)&&!r.url().startsWith('data:'))report.external_requests.push(r.url());});
   await page.waitForURL('**/react/**');origin=new URL(page.url()).origin;
   // This fixture deliberately tests 200% zoom later. Chromium can retain that
   // host preference across the restart, so establish the QA baseline explicitly.
   const contentWidth=await app.evaluate(({BrowserWindow})=>{const w=BrowserWindow.getAllWindows()[0];w.webContents.setZoomFactor(1);return w.getContentSize()[0];});
   await page.waitForFunction(expected=>innerWidth===expected,contentWidth);
   await page.locator('.desktop-titlebar').waitFor();return page;
 };
 try{
   let page=await launch();
   const security=await app.evaluate(({BrowserWindow})=>{const p=BrowserWindow.getAllWindows()[0].webContents.getLastWebPreferences();return {node:p.nodeIntegration,isolated:p.contextIsolation,sandbox:p.sandbox,security:p.webSecurity};});
   assert.deepEqual(security,{node:false,isolated:true,sandbox:true,security:true});report.renderer_security=security;
   const info=await page.evaluate(()=>window.leadHunterDesktop.info());assert.equal(info.packaged,true);report.version=info.version;
   const geometry=await page.evaluate(()=>({sidebar_right:document.querySelector('.sidebar').getBoundingClientRect().right,shell_left:document.querySelector('.app-shell').getBoundingClientRect().left}));
   assert.ok(geometry.shell_left-geometry.sidebar_right>=15);report.workspace_geometry=geometry;
   assert.equal(await page.evaluate(()=>typeof window.require),'undefined');
   assert.equal((await fetch(origin+'/api/state')).status,403);report.other_http_client_denied=true;
   for(let cycle=0;cycle<3;cycle++){
     await page.reload();await page.getByRole('region',{name:'Обзор Lead Hunter',exact:true}).waitFor();
   }
   report.native_reload_cycles=3;
   await page.evaluate(()=>document.fonts.ready);await page.waitForTimeout(1800);
   await page.locator('.sidebar [data-page=overview]').click();
   await page.getByRole('region',{name:'Обзор Lead Hunter',exact:true}).waitFor();
   assert.equal(await page.locator('.studio-live-scene').count(),0);
   const navigationIcons=await page.locator('.sidebar .nav-item > svg').evaluateAll(nodes=>nodes.map(n=>n.innerHTML));
   assert.equal(new Set(navigationIcons).size,11);report.workbench_navigation=true;
   await page.screenshot({path:path.join(folder,'overview.png')});
   await page.getByRole('button',{name:'Показать 3D-композицию',exact:true}).click();
   await page.waitForFunction(()=>['ready','fallback'].includes(document.querySelector('.studio-live-scene')?.dataset.webgl),{},{timeout:20000});
   const sculpture=page.locator('.overview-sculpture'),toggle3d=page.getByRole('button',{name:'Скрыть 3D-композицию',exact:true});
   const sculptureBox=await sculpture.boundingBox(),toggleBox=await toggle3d.boundingBox();
   assert.ok(sculptureBox.y>=toggleBox.y+toggleBox.height);
   const graphicsState=await page.locator('.studio-live-scene').getAttribute('data-webgl');
   if(graphicsState==='ready')await page.getByRole('img',{name:'Интерактивная 3D-модель',exact:true}).press('ArrowRight');
   await page.screenshot({path:path.join(folder,'overview-3d.png'),animations:'disabled'});
   await toggle3d.click();assert.equal(await page.locator('.studio-live-scene').count(),0);
   report.optional_3d_native={state:graphicsState,below_toggle:true,removed_when_hidden:true};
   await page.locator('.sidebar [data-page=companies]').click();
   await page.getByRole('button',{name:'Добавить компанию',exact:true}).click();
   const dialog=page.getByRole('dialog',{name:'Добавить компанию',exact:true});
   await dialog.getByLabel('Название',{exact:true}).fill('Настольная тестовая студия');
   await dialog.getByLabel('Город',{exact:true}).fill('Казань');
   await dialog.getByRole('button',{name:'Добавить компанию',exact:true}).click();await dialog.waitFor({state:'hidden'});
   await page.locator('.sidebar [data-page=pipeline]').click();
   await page.locator('.sales-board').waitFor();
   await fs.writeFile(path.join(folder,'pipeline-debug.json'),JSON.stringify({url:page.url(),selects:await page.locator('select:visible').evaluateAll(nodes=>nodes.map(n=>({outer:n.outerHTML,label:n.labels?.[0]?.innerText}))),text:await page.locator('#main').innerText()}));
   await page.getByLabel('Этап для Настольная тестовая студия',{exact:true}).selectOption('Ответил');
   await page.getByRole('status').filter({hasText:'Настольная тестовая студия'}).waitFor();
   await page.getByLabel('Выбрать в воронке Настольная тестовая студия',{exact:true}).check();
   await page.getByRole('button',{name:'Изменить CRM выбранных',exact:true}).click();
   const bulk=page.getByRole('dialog',{name:'Изменить CRM',exact:true});
   await bulk.getByLabel('Добавить теги',{exact:true}).fill('Нативная приёмка');
   await bulk.getByLabel('Следующий контакт',{exact:true}).selectOption('set');
   await bulk.getByLabel('Дата следующего контакта',{exact:true}).fill('2026-12-12');
   await bulk.getByRole('button',{name:'Сохранить изменения',exact:true}).click();
   await bulk.getByRole('status').filter({hasText:'Изменено компаний: 1 из 1.'}).waitFor();
   await bulk.getByRole('button',{name:'Готово',exact:true}).click();
   report.bulk_crm_native=true;
   await page.screenshot({path:path.join(folder,'pipeline.png')});
   // The new parser and library use the same frozen backend/SQLite, no API mock.
   await page.locator('.sidebar [data-page=research]').click();
   const parser=page.getByRole('region',{name:'Поиск компаний OSM',exact:true});
   await parser.getByRole('button',{name:'Параметры поиска',exact:false}).click();
   const criteria=page.getByRole('dialog',{name:'Где искать клиентов',exact:true});
   await criteria.getByLabel('Сервер OSM',{exact:true}).selectOption('coffee');
   assert.equal(await criteria.getByLabel('Подключение OSM',{exact:true}).count(),0);
   report.osm_server_and_route_controls=true;
   await criteria.getByLabel('Источник',{exact:true}).selectOption('demo');
   await criteria.getByLabel('Найти категорию',{exact:true}).fill('Салон красоты');
   await criteria.getByLabel('Салон красоты',{exact:true}).check();
   await criteria.getByRole('button',{name:'Найти клиентов',exact:true}).click();
   await parser.locator('.parser-candidate').first().waitFor();
   await parser.locator('.source-quality').waitFor();report.source_quality_native=true;
   await parser.getByLabel('Все показанные',{exact:true}).check();
   await parser.getByRole('button',{name:'Добавить выбранные в базу',exact:true}).click();
   await parser.getByRole('link',{name:'Открыть в базе',exact:true}).first().waitFor();
   assert.equal(await parser.getByRole('link',{name:'Открыть в базе',exact:true}).count(),3);
   await page.evaluate(()=>scrollTo(0,0));await page.waitForTimeout(500);await page.screenshot({path:path.join(folder,'parser.png')});
   report.parser_demo_to_base=true;
   await page.locator('.sidebar [data-page=messages]').click();
   const library=page.getByRole('region',{name:'Библиотека сообщений',exact:true});
   await library.getByLabel('Ваше имя',{exact:true}).fill('Настольный тест');
   await library.getByRole('button',{name:'Свой шаблон',exact:true}).click();
   await library.getByLabel('Название шаблона',{exact:true}).fill('Настольный шаблон');
   await library.getByLabel('Текст шаблона',{exact:true}).fill('Здравствуйте, {{name}}! Я {{my_name}}.');
   await library.getByRole('button',{name:'Сохранить библиотеку',exact:true}).click();
   await library.getByRole('status').filter({hasText:'сохранены'}).waitFor();
   const personal=await page.evaluate(async()=>(await(await fetch('/api/state')).json()).companies.find(c=>c.name==='Настольная тестовая студия'));
   await library.getByLabel('Компания для сообщения',{exact:true}).selectOption(String(personal.id));
   await library.getByRole('button',{name:'Сохранить как черновик',exact:true}).click();
   await library.getByRole('status').filter({hasText:'обычный черновик'}).waitFor();
   report.library_to_draft=true;
   const draftLink=page.getByRole('link',{name:'Открыть черновик Настольная тестовая студия',exact:true});
   await draftLink.focus();await draftLink.press('Enter');
   await page.getByRole('region',{name:'Черновик сообщения',exact:true}).waitFor();
   assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('page'),'messages');
   await page.keyboard.press('Escape');
   await page.waitForFunction(()=>document.activeElement?.getAttribute('aria-label')==='Открыть черновик Настольная тестовая студия'&&!document.querySelector('.react-company-dialog[open]'));
   assert.equal(new URLSearchParams(new URL(page.url()).hash.slice(1)).get('page'),'messages');
   report.message_list_focus_return=true;
   // Clipboard is mocked only in this disposable Electron main process: never
   // read or replace the user's real operating-system clipboard during tests.
   await app.evaluate(({clipboard})=>{globalThis.__lhTestClip='';clipboard.readText=()=>globalThis.__lhTestClip;clipboard.writeText=value=>{globalThis.__lhTestClip=value;};});
   await page.goto(origin+'/react/#page=companies&company='+personal.id+'&tab=contacts');
   const contacts=page.getByRole('region',{name:'Контакты компании',exact:true});
   await contacts.getByRole('button',{name:'Редактировать контакты',exact:true}).click();
   await contacts.getByLabel('Телефоны компании',{exact:true}).fill('+79990000000');
   await contacts.getByLabel('Почта компании',{exact:true}).fill('test@example.org');
   await contacts.getByRole('button',{name:'Добавить ссылку',exact:true}).click();
   await contacts.getByLabel('Сеть контакта 1',{exact:true}).selectOption('max');
   await contacts.getByLabel('Ссылка контакта 1',{exact:true}).fill('https://max.ru/u/example');
   await contacts.getByRole('button',{name:'Добавить ссылку',exact:true}).click();
   await contacts.getByLabel('Сеть контакта 2',{exact:true}).selectOption('whatsapp');
   await contacts.getByLabel('Ссылка контакта 2',{exact:true}).fill('https://api.whatsapp.com/send?phone=79990000000&text=Private&token=secret');
   await contacts.getByRole('button',{name:'Сохранить контакты',exact:true}).click();
   await contacts.getByRole('status').filter({hasText:'Контакты сохранены'}).waitFor();
   assert.equal(await contacts.locator('a.contact-whatsapp').getAttribute('href'),'https://wa.me/79990000000');
   await contacts.getByRole('button',{name:'Свернуть редактор',exact:true}).click();
   await page.waitForTimeout(600);await page.screenshot({path:path.join(folder,'contacts.png')});
   report.whatsapp_explicit_query_normalized=true;
   await contacts.getByRole('button',{name:'Копировать Почта: test@example.org',exact:true}).click();
   assert.equal(await app.evaluate(()=>globalThis.__lhTestClip),'test@example.org');report.explicit_contact_editor=true;
   await page.getByRole('button',{name:'Демо',exact:true}).click();
   const wizard=page.getByRole('region',{name:'Мастер сайта с ИИ',exact:true});
   if(process.env.LEAD_HUNTER_SMOKE_GALLERY_FILE){
     // Explicitly synthetic QA image, uploaded through the real file/rights UI.
     await wizard.getByLabel('Фотографии для сайта',{exact:true}).setInputFiles([
       process.env.LEAD_HUNTER_SMOKE_GALLERY_FILE,process.env.LEAD_HUNTER_SMOKE_GALLERY_FILE,
       process.env.LEAD_HUNTER_SMOKE_GALLERY_FILE]);
     await wizard.getByLabel('У меня есть право использовать все выбранные фотографии',{exact:true}).check();
     await wizard.getByRole('button',{name:'Обработать выбранные фото',exact:true}).click();
     await wizard.getByLabel('Описание фото 3',{exact:true}).waitFor();
     await wizard.getByLabel('Описание фото 2',{exact:true}).fill('Вымышленное QA фото <образец>');
     await wizard.getByRole('button',{name:'Далее к промпту',exact:true}).click();
   }else await wizard.getByRole('button',{name:'Продолжить без фото',exact:true}).click();
   await wizard.getByRole('button',{name:'Claude',exact:true}).click();
   await wizard.getByRole('button',{name:'Собрать промпт',exact:true}).click();
   await wizard.getByRole('button',{name:'Скопировать промпт мастера',exact:true}).click();
   await wizard.getByRole('status').filter({hasText:'Промпт скопирован'}).waitFor();
   assert.ok((await app.evaluate(()=>globalThis.__lhTestClip)).includes('Настольная тестовая студия'));
   await app.evaluate(()=>{globalThis.__lhTestClip=JSON.stringify({title:'Настольный учебный макет',description:'Сохранённый результат проверки ручного мастера'});});
   await wizard.getByRole('button',{name:'У меня есть ответ',exact:true}).click();
   await wizard.getByRole('button',{name:'Вставить ответ из буфера',exact:true}).click();
   await wizard.getByRole('button',{name:'Проверить ответ и показать',exact:true}).click();
   await wizard.getByLabel('Проверил содержание и факты, хочу применить этот вариант',{exact:true}).check();
   await wizard.getByRole('button',{name:'Применить к редактору',exact:true}).click();
   await page.getByRole('region',{name:'Редактор демо',exact:true}).getByLabel('Оформление',{exact:true}).selectOption('beauty');
   await page.getByLabel('Тема демо',{exact:true}).selectOption('cream');
   await page.getByRole('button',{name:'Сохранить материалы новой версией',exact:true}).click();
   await page.getByRole('region',{name:'Версии демо',exact:true}).getByText('Версия 1 · текущая',{exact:true}).waitFor();
   if(process.env.LEAD_HUNTER_SMOKE_GALLERY_FILE){
     const saved=await page.evaluate(async id=>{
       const response=await fetch(`/preview/${id}?version=1`);return response.text();
     },personal.id);
     assert.ok(saved.includes('class="demo-gallery"'));
     assert.ok(saved.indexOf('class="demo-gallery"')<saved.indexOf('id="contact"'));
     assert.ok(saved.includes('&lt;образец&gt;')&&!saved.includes('<образец>'));
     assert.equal((saved.match(/loading="lazy"/g)||[]).length,2);
     report.gallery_ui_save=true;
     // Hidden Windows windows can stop repainting after native zoom. Show this
     // disposable QA window without activation so the screenshot proves paint.
     await app.evaluate(({BrowserWindow})=>{const w=BrowserWindow.getAllWindows()[0];w.showInactive();w.webContents.setZoomFactor(2);});
     await page.waitForFunction(()=>innerWidth<1000);
     await page.getByLabel('Заголовок демо',{exact:true}).scrollIntoViewIfNeeded();
     assert.ok(await page.getByLabel('Заголовок демо',{exact:true}).isVisible());
     await page.waitForTimeout(500);
     assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
     // Capture the native surface: Playwright's viewport screenshot can reset
     // device metrics on a zoomed Electron page and return a blank frame.
     const zoomCapture=await app.evaluate(async({BrowserWindow})=>{
       const image=await BrowserWindow.getAllWindows()[0].webContents.capturePage();
       return {png:image.toPNG().toString('base64'),size:image.getSize()};
     });
     await fs.writeFile(path.join(folder,'demo-editor-zoom200.png'),Buffer.from(zoomCapture.png,'base64'));
     report.zoom_capture_size=zoomCapture.size;
     await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].webContents.setZoomFactor(1));
     await page.waitForFunction(()=>innerWidth>=1000);
     if(process.env.LEAD_HUNTER_SMOKE_BACKGROUND==='1')await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].hide());
     report.demo_editor_native_zoom200=true;
   }
   report.manual_wizard_and_mocked_clipboard=true;
   await page.getByRole('button',{name:'Поделиться сохранённой версией',exact:true}).click();
   await page.getByRole('heading',{name:'Показать демо клиенту',exact:true}).waitFor();
   assert.ok(await page.getByRole('button',{name:'Доступ',exact:true}).evaluate(el=>el===document.activeElement));
   assert.equal(await page.locator('.demo-local-tools').evaluate(el=>el.open),false);
   report.customer_delivery_entry=true;
   const hosting=page.getByRole('region',{name:'Внешний хостинг',exact:true});
   await hosting.getByLabel('Я проверил выбранную версию и права на материалы для внешнего размещения.',{exact:true}).check();
   await app.evaluate(({BrowserWindow},file)=>{globalThis.__lhDownload=new Promise(resolve=>{BrowserWindow.getAllWindows()[0].webContents.session.once('will-download',(_event,item)=>{item.setSavePath(file);item.once('done',(_e,state)=>resolve(state));});});},path.join(folder,'demo-site.zip'));
   await hosting.getByText('Скачать сайт для хостинга · ZIP',{exact:true}).click();
   assert.equal(await app.evaluate(()=>globalThis.__lhDownload),'completed');
   assert.ok((await fs.stat(path.join(folder,'demo-site.zip'))).size>1000);report.static_site_download=true;
   const externalDemo=page.getByRole('region',{name:'Опубликованная версия',exact:true});
   await externalDemo.getByLabel('Внешний HTTPS-адрес',{exact:true}).fill('https://desktop-qa.example.org/');
   await externalDemo.getByLabel('Я открыл внешний сайт и сверил его с выбранной версией.',{exact:true}).check();
   await externalDemo.getByRole('button',{name:'Записать внешний адрес',exact:true}).click();
   await externalDemo.getByRole('status').filter({hasText:'Внешний адрес версии записан'}).waitFor();
   report.external_address_fixture_saved=true; // Fictional address, never opened/deployed.
   const share=page.getByRole('region',{name:'QR-карточка демо',exact:true});
   await share.getByRole('button',{name:'Создать QR-карточку',exact:true}).click();
   await share.getByRole('img',{name:'QR-код внешнего адреса демо',exact:true}).waitFor();
   await app.evaluate(({BrowserWindow},file)=>{globalThis.__lhDownload=new Promise(resolve=>{BrowserWindow.getAllWindows()[0].webContents.session.once('will-download',(_event,item)=>{item.setSavePath(file);item.once('done',(_e,state)=>resolve(state));});});},path.join(folder,'demo-qr.png'));
   await share.getByRole('link',{name:'Скачать QR PNG',exact:true}).click();
   assert.equal(await app.evaluate(()=>globalThis.__lhDownload),'completed');
   // Mock only the OS printer outcome; the real IPC/HTTP/card/child are exercised.
   await app.evaluate(({app})=>{app.on('browser-window-created',(_event,child)=>{if(child.getTitle()==='Lead Hunter — печать демо'){
     child.webContents.print=(options,callback)=>{globalThis.__lhPrintPrefs=child.webContents.getLastWebPreferences();globalThis.__lhPrintURL=child.webContents.getURL();globalThis.__lhPrintOptions=options;globalThis.__lhPrintReady=true;globalThis.__lhPrintDone=()=>callback(true);};
   }});});
   const noGesture=await page.evaluate(()=>new Promise(resolve=>setTimeout(()=>window.leadHunterDesktop.printDemoCard({companyId:1,revision:1}).then(()=>resolve('allowed')).catch(e=>resolve(e.message)),6000)));
   assert.match(noGesture,/Нажмите/);
   const printed=app.waitForEvent('window');
   await share.getByRole('button',{name:'Напечатать карточку',exact:true}).click();
   await printed;
   for(let i=0;i<50&&!await app.evaluate(()=>globalThis.__lhPrintReady===true);i++)await new Promise(r=>setTimeout(r,100));
   const print=await app.evaluate(()=>({ready:globalThis.__lhPrintReady,prefs:globalThis.__lhPrintPrefs,url:globalThis.__lhPrintURL,options:globalThis.__lhPrintOptions}));
   assert.equal(print.ready,true);assert.equal(print.prefs.javascript,false);assert.equal(print.prefs.nodeIntegration,false);assert.equal(print.prefs.sandbox,true);assert.equal(print.options.silent,false);assert.ok(print.url.startsWith('data:text/html;'));
   const printWindow=app.windows().find(w=>w!==page&&w.url().startsWith('data:'));assert.ok(printWindow);
   await printWindow.screenshot({path:path.join(folder,'print-card.png')});
   await app.evaluate(()=>globalThis.__lhPrintDone());
   await share.getByRole('status').filter({hasText:'передана системе печати'}).waitFor();
   report.share_card_native={download:true,isolated:true,gesture:true,printer_outcome:'stubbed submitted'};

   await page.getByRole('button',{name:'Закрыть карточку',exact:true}).click();
   await page.locator('.sidebar [data-page=messages]').click();
   await library.getByLabel('Компания для сообщения',{exact:true}).selectOption(String(personal.id));
   await library.getByLabel('Публичная ссылка на демо · необязательно',{exact:true}).waitFor();
   await page.waitForFunction(()=>document.querySelector('[aria-label="Публичная ссылка на демо · необязательно"]').value==='https://desktop-qa.example.org/');
   assert.ok((await library.getByLabel('Текст для ручной отправки',{exact:true}).inputValue()).includes('https://desktop-qa.example.org/'));report.external_address_in_message=true;
   await page.locator('.sidebar [data-page=appearance]').click();
   const studio=page.getByRole('region',{name:'Студия оформления',exact:true});
   await studio.getByRole('button',{name:'Полночный синий',exact:true}).click();
   await studio.getByLabel('Тема',{exact:true}).selectOption('dark');
   await studio.getByRole('button',{name:'Сохранить оформление',exact:true}).click();
   await studio.getByRole('status').filter({hasText:'Оформление сохранено'}).waitFor();
   await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:path.join(folder,'appearance.png')});report.appearance=true;
   // A real same-origin XLSX download, saved into this test's temporary folder.
   await page.locator('.sidebar [data-page=companies]').click();
   await page.getByRole('button',{name:'Карта',exact:true}).click();
   await page.getByRole('region',{name:'Карта результатов',exact:true}).getByRole('heading',{name:'Нет координат для карты',exact:true}).waitFor();
   report.map_unknown_coordinates=true;
   await page.getByRole('button',{name:'Карточки',exact:true}).click();
   await app.evaluate(({BrowserWindow},file)=>{globalThis.__lhDownload=new Promise(resolve=>{BrowserWindow.getAllWindows()[0].webContents.session.once('will-download',(_event,item)=>{item.setSavePath(file);item.once('done',(_e,state)=>resolve(state));});});},path.join(folder,'companies.xlsx'));
   await page.getByRole('link',{name:'Экспортировать компании в XLSX',exact:true}).click();
   assert.equal(await app.evaluate(()=>globalThis.__lhDownload),'completed');
   assert.ok((await fs.stat(path.join(folder,'companies.xlsx'))).size>1000);report.xlsx_download=true;

   // Exercise the frozen worker and bundled Chromium without scraping a website.
   const analysis=await page.evaluate(async()=>{
     const post=async(path,payload)=>{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const v=await r.json();if(!r.ok)throw new Error(v.error);return v;};
     await post('/api/search',{source:'demo',limit:1});
     const state=await(await fetch('/api/state')).json(),company=state.companies.find(c=>c.is_demo);
     return post(`/api/companies/${company.id}/analyze`,{});
   });
   let job;const deadline=Date.now()+115000;
   do{job=await page.evaluate(async id=>(await(await fetch('/api/state')).json()).jobs.find(j=>j.id===id),analysis.job_id);if(job&&!['queued','running','stopping'].includes(job.status))break;await new Promise(r=>setTimeout(r,300));}while(Date.now()<deadline);
   assert.equal(job.status,'completed',JSON.stringify(job));report.bundled_chromium_analysis='completed';
   const previewData=await page.evaluate(async()=>{
     const state=await(await fetch('/api/state')).json(),c=state.companies.find(c=>c.is_demo);
     const post=async(path,payload)=>{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const v=await r.json();if(!r.ok)throw new Error(v.error);return v;};
     await post(`/api/companies/${c.id}/demo`,{title:'Вымышленный макет',description:'Материалы для проверки',base_version:0});
     const p=await post(`/api/companies/${c.id}/publication`,{action:'activate',expected_revision:0,operation_id:crypto.randomUUID().replaceAll('-',''),confirm:true,version:1,hours:1});
     return {saved:`/preview/${c.id}?version=1`,local:p.publication.url};
   });
   for(const url of [origin+previewData.saved,previewData.local]){
     const opened=app.waitForEvent('window');await page.evaluate(url=>window.open(url,'_blank'),url);const preview=await opened;await preview.waitForLoadState();
     assert.equal(await preview.evaluate(()=>typeof window.leadHunterDesktop),'undefined');assert.equal(await preview.evaluate(()=>typeof window.require),'undefined');await preview.close();
   }
   report.read_only_previews=true;
   // Settings use the same profile and parser defaults in the frozen build.
   await page.locator('.sidebar [data-page=settings]').click();
   const settings=page.getByRole('region',{name:'Настройки пространства',exact:true});
   await settings.getByLabel('Ваше имя',{exact:true}).fill('Профиль из настроек');
   await settings.getByRole('button',{name:'Сохранить имя',exact:true}).click();
   await settings.getByRole('button',{name:'Сохранить имя',exact:true}).waitFor({state:'visible'});
   await page.waitForFunction(()=>document.querySelector('.react-settings-page input[aria-label="Ваше имя"]')?.disabled===false);
   await settings.getByLabel('Тема приложения',{exact:true}).selectOption('system');
   await settings.getByRole('button',{name:'Сохранить тему',exact:true}).click();
   await settings.getByText('Параметры новых поисков',{exact:true}).click();
   await settings.getByLabel('Сервер по умолчанию',{exact:true}).selectOption('coffee');
   await settings.getByLabel('Радиус по умолчанию',{exact:true}).selectOption('3000');
   await settings.getByRole('button',{name:'Сохранить параметры поиска',exact:true}).click();
   await page.waitForFunction(()=>document.querySelector('.react-settings-page input[aria-label="Ваше имя"]')?.disabled===false);
   const settingsState=await page.evaluate(async()=>({s:(await(await fetch('/api/settings')).json()).settings,sales:(await(await fetch('/api/sales')).json()).settings,report:(await(await fetch('/api/diagnostics')).json()).report}));
   assert.equal(settingsState.s.profile.sender_name,'Профиль из настроек');assert.equal(settingsState.sales.sender_name,'Профиль из настроек');
   assert.equal(settingsState.s.search.radius,3000);assert.equal(settingsState.s.interface.theme_mode,'system');assert.equal(settingsState.sales.style.accent,'blue');
   assert.equal(settingsState.report.external_requests,0);assert.ok(!JSON.stringify(settingsState.report).includes('Профиль из настроек'));
   await page.evaluate(()=>{document.activeElement.blur();scrollTo(0,0);});await page.screenshot({path:path.join(folder,'settings.png')});
   report.settings_profile_defaults_diagnostics=true;
   report.first_origin=origin;
   await app.close();app=null;
   let closed=false;for(let i=0;i<30;i++){try{await fetch(origin+'/api/health');await new Promise(r=>setTimeout(r,200));}catch{closed=true;break;}}
   assert.ok(closed,'Backend remains alive after closing Electron');report.backend_stopped=true;
   page=await launch();await page.locator('.sidebar [data-page=pipeline]').click();
   assert.equal(await page.getByLabel('Этап для Настольная тестовая студия',{exact:true}).inputValue(),'Ответил');report.persistence_after_restart=true;
   const persisted=await page.evaluate(async()=>({sales:await(await fetch('/api/sales')).json(),parser:await(await fetch('/api/parser')).json()}));
   assert.equal(persisted.sales.settings.style.accent,'blue');
   const restored=await page.evaluate(async id=>(await(await fetch('/api/companies/'+id)).json()).company,personal.id);
   assert.ok(restored.tags.includes('Нативная приёмка'));assert.equal(restored.next_contact,'2026-12-12');report.bulk_crm_persistence=true;
   assert.ok(restored.contact_methods.some(c=>c.kind==='max'));assert.equal(restored.demo.version,1);report.new_features_persistence=true;
   assert.equal(restored.demo.template,'beauty');assert.equal(restored.demo.demo_theme,'cream');report.industry_theme_persistence=true;
   if(process.env.LEAD_HUNTER_SMOKE_GALLERY_FILE){
     assert.equal(restored.demo.gallery.length,3);
     assert.equal(restored.demo.gallery[1].alt,'Вымышленное QA фото <образец>');
     report.gallery_persistence=true;
   }
   const externalRestored=await page.evaluate(async id=>(await(await fetch(`/api/companies/${id}/external-demo`)).json()).external_demo,personal.id);
   assert.equal(externalRestored.current.url,'https://desktop-qa.example.org/');assert.equal(externalRestored.current.version,1);assert.equal(externalRestored.revision,1);report.external_address_persistence=true;
   assert.ok(restored.contact_methods.some(c=>c.kind==='whatsapp'&&c.url==='https://wa.me/79990000000'));
   assert.ok(!JSON.stringify(restored.parser_data.contacts).includes('secret'));
   assert.equal(persisted.sales.settings.sender_name,'Профиль из настроек');assert.equal(persisted.parser.defaults.radius,3000);assert.equal(persisted.parser.defaults.server,'coffee');report.settings_persistence=true;assert.equal(persisted.parser.run.candidates.filter(c=>c.company_id).length,3);report.parser_library_persistence=true;
   await page.locator('.sidebar [data-page=overview]').click();
   await page.getByRole('region',{name:'Обзор Lead Hunter',exact:true}).waitFor();
   await page.evaluate(async()=>{await document.fonts.ready;await Promise.allSettled(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished));});
   await page.screenshot({path:path.join(folder,'overview-populated.png')});
   report.stage='resize-mobile';
   await app.evaluate(({BrowserWindow})=>{const w=BrowserWindow.getAllWindows()[0];w.setContentSize(390,844);w.showInactive();});
   await page.waitForFunction(()=>innerWidth===390);
   assert.equal(await page.locator('.sidebar .nav-item:visible').count(),4);
   report.stage='mobile-menu';
   const more=page.getByRole('button',{name:'Все разделы',exact:true});await more.click();
   assert.equal(await page.locator('.sidebar .nav-item:visible').count(),11);
   await page.keyboard.press('Escape');assert.ok(await more.evaluate(el=>el===document.activeElement));
   const mobileCapture=await app.evaluate(async({BrowserWindow})=>{
     const image=await BrowserWindow.getAllWindows()[0].webContents.capturePage();
     return {png:image.toPNG().toString('base64'),size:image.getSize()};
   });
   await fs.writeFile(path.join(folder,'overview-mobile.png'),Buffer.from(mobileCapture.png,'base64'));
   assert.equal(mobileCapture.size.width,390);report.mobile_menu_native=true;
   report.stage='resize-desktop';
   await app.evaluate(({BrowserWindow})=>{const w=BrowserWindow.getAllWindows()[0];w.setContentSize(1440,960);if(process.env.LEAD_HUNTER_SMOKE_BACKGROUND==='1')w.hide();});
   await page.waitForFunction(()=>innerWidth===1440);
   await page.locator('.sidebar [data-page=analytics]').click();await page.getByRole('heading',{name:'Аналитика',exact:true}).waitFor();
   await app.close();app=null;
   assert.equal(report.errors.length,0);assert.equal(report.external_requests.length,0);report.stage='complete';report.passed=true;report.artifacts=folder;
   await fs.writeFile(path.join(root,'.runtime/desktop-smoke-result.json'),JSON.stringify(report,null,2));process.stdout.write(JSON.stringify(report,null,2)+'\n');
 }catch(e){report.failure=e.message;if(app){try{const p=await app.firstWindow();await fs.writeFile(path.join(folder,'failure.json'),JSON.stringify({url:p.url(),body:await p.locator('body').innerText()},null,2));await p.screenshot({path:path.join(folder,'failure.png')});}catch(captureError){report.capture_failure=captureError.message;}}throw e;}
 finally{await fs.writeFile(path.join(folder,'result.json'),JSON.stringify(report,null,2));if(app)await app.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
