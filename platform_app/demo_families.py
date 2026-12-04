"""Original industry concepts: local CSS artwork, explicit content, no claims."""
import html
from .demo_artwork import industry_artwork

FAMILIES={
 'beauty':('Красота','Салоны · ногти · барбершопы','#d4ad8a','Внимание к каждой детали.','Время для себя'),
 'food':('Еда и кафе','Кафе · кофейни · пекарни','#efb75f','Встречи со вкусом.','Ваше любимое место'),
 'auto':('Авто','Автосервис · мойка · шиномонтаж','#ff9a53','Забота о вашем автомобиле.','Понятный подход'),
 'health':('Медицина и ветеринария','Клиники · стоматологии · ветклиники','#65d6c8','Начнём с внимания.','Забота рядом'),
 'services':('Услуги','Клининг · ремонт · мастера','#c0df73','Меньше забот. Больше времени.','Помощь в вашем городе'),
 'fitness':('Спорт','Фитнес · йога · спортивные студии','#c6e55c','Место для вашего движения.','В своём ритме'),
 'lounge':('Отдых','Лаунж · пространства · досуг','#bfa5ef','Вечер с вашим настроением.','Место для встречи'),
 'kids':('Дети и обучение','Детские центры · курсы · школы','#f4c278','Пространство для открытий.','Любопытство каждый день'),
 'hotel':('Гостиницы','Отели · гостевые дома · апартаменты','#dfc58f','Остановитесь на хорошем.','Ваше место в путешествии'),
 'flowers':('Цветы','Флористы · цветочные мастерские','#f0a4a5','Чувства обретают форму.','Для ваших важных моментов'),
}

FAMILIES.update({
 'noir':('Noir Studio','Барбершопы · тату · студии','#d7ec91','Характер виден в деталях.','Независимый стиль'),
 'pulse':('Pulse','Фитнес · движение · спорт','#fa794a','Движение начинается здесь.','Новая энергия'),
 'forma':('Forma','Архитектура · интерьеры · дизайн','#b4c4ef','Форма. Смысл. Пространство.','Архитектура повседневности'),
 'petal':('Petal','Цветы · красота · мастерские','#eebcc9','Маленькие поводы для прекрасного.','Собрано с вниманием'),
 'table':('Table','Кафе · рестораны · гастрономия','#e5b66f','Встретимся за одним столом.','Вкус и настроение'),
 'haven':('Haven','Отели · отдых · гостевые дома','#a8ccbd','Пауза, которую вы заслужили.','Тихий ритм')})
ART_FAMILY={'noir':'beauty','pulse':'fitness','forma':'services','petal':'flowers','table':'food','haven':'hotel'}


def metadata():
    return {k:{'name':v[0],'category':v[1],'description':'Отраслевой концепт с локальной графикой, услугами и контактами автора.',
        'color':v[2],'headline':v[3],'eyebrow':v[4],'family':True} for k,v in FAMILIES.items()}


def render_family(company,config,meta):
    e=lambda v:html.escape(str(v or ''),quote=True)
    key=config['template'];theme=config.get('demo_theme','dark');accent=config.get('demo_accent') or meta['color']
    en=config.get('language')=='en'
    labels=(['About','Services','Contact','Discuss your request','About the business','What we do','Let’s get in touch',
        'Add verified information in the editor.','No services supplied yet.','Contact details are not supplied.',
        'Phone','Address','Hours','DEMONSTRATION · Unofficial concept. No forms, payments or booking.','Decorative artwork · not a business photo',
        'Content supplied and reviewed by the author.'] if en else
        ['О компании','Услуги','Контакты','Обсудить задачу','Внимание к вашему делу','Направления работы','Начнём с разговора',
        'Добавьте подтверждённые сведения в редакторе.','Услуги пока не указаны.','Контакты пока не указаны.',
        'Телефон','Адрес','Часы работы','ДЕМОНСТРАЦИЯ · Неофициальный макет. Формы, оплата и бронирование не подключены.',
        'Декоративная графика · не фотография компании','Содержание предоставляется и проверяется автором макета.'])
    name=e(company.get('name'));title=e(config.get('title') or meta['headline'])
    location=' · '.join(e(company[k]) for k in ('category','city') if company.get(k))
    picture=industry_artwork(ART_FAMILY.get(key,key))
    photo=config.get('photo_data') if config.get('image_style')=='custom' else ''
    if photo:picture='<img src="'+photo+'" alt="'+e(config.get('photo_alt'))+'" width="1200" height="1000" fetchpriority="high" style="object-position:center '+e(config.get('photo_position','center'))+'">'
    services=''.join('<li><span>'+str(i+1).zfill(2)+'</span><h3>'+e(s)+'</h3><span aria-hidden="true">↗</span></li>' for i,s in enumerate(config.get('services',[])))
    facts=''.join('<div><dt>'+label+'</dt><dd>'+e(config.get(k))+'</dd></div>' for k,label in zip(('phone','address','hours'),labels[10:13]) if config.get(k))
    logo=('<img class="logo" src="'+config['logo_data']+'" width="40" height="40" alt="">' if config.get('logo_data') else '<span class="brand-dot" aria-hidden="true"></span>')
    channels=[int(accent[i:i+2],16)/255 for i in (1,3,5)]
    linear=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in channels]
    luminance=sum(c*w for c,w in zip(linear,(.2126,.7152,.0722)))
    on_accent='#111111' if luminance>.18 else '#ffffff'
    extra=f''':root{{--accent:{accent};--accent-text:{on_accent}}}'''
    return f'''<!doctype html><html lang="{'en' if en else 'ru'}" class="industry theme-{e(theme)} family-{key}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>{name} · DEMO</title><style>{CSS}{PREMIUM_CSS}{extra}</style></head><body>
<div class="notice">{labels[13]}</div><a class="skip" href="#main">{'Skip to content' if en else 'Перейти к содержимому'}</a>
<header><a class="brand" href="#main">{logo}{name}</a><nav aria-label="{'Navigation' if en else 'Навигация'}"><a href="#about">{labels[0]}</a><a href="#services">{labels[1]}</a><a href="#contact" aria-label="{labels[2]}">{labels[2]} ↗</a></nav></header>
<main id="main" tabindex="-1"><section class="hero"><div class="hero-copy"><p class="eyebrow">{e(config.get('eyebrow') or meta['eyebrow'])}</p><p class="location">{location}</p><h1>{title}</h1><p class="description">{e(config.get('description'))}</p><a class="cta" href="#contact">{labels[3]} <span aria-hidden="true">↗</span></a></div><figure><div class="art artwork">{picture}</div><figcaption>{e(config.get('photo_caption') or config.get('photo_alt')) if photo else labels[14]}</figcaption></figure></section>
<section id="services"><p class="eyebrow">{labels[1]}</p><h2>{labels[5]}</h2>{'<ul>'+services+'</ul>' if services else '<p class="muted">'+labels[8]+'</p>'}</section>
<section id="about" class="split"><div><p class="eyebrow">{labels[0]}</p><h2>{labels[4]}</h2></div><div><p class="about">{e(config.get('about')) or labels[7]}</p><p class="muted">{labels[15]}</p></div></section>
<section id="contact" class="split"><div><p class="eyebrow">{labels[2]}</p><h2>{labels[6]}</h2><p class="muted">{labels[13]}</p></div><dl>{facts or '<p class="muted">'+labels[9]+'</p>'}</dl></section></main><footer><strong>{name}</strong><span>Lead Hunter · {e(meta['name'])} · DEMO</span></footer></body></html>'''


CSS='''
:root{font-family:"Segoe UI",Arial,sans-serif;--paper:#101113;--ink:#f5f3f0;--muted:#b7b5b1;--line:#ffffff25;--accent:#d4ad8a;--accent-text:#101113;--gutter:clamp(20px,5vw,80px);color-scheme:dark}
.theme-cream{--paper:#f5f1e9;--ink:#28241f;--muted:#635d54;--line:#28241f30;--accent-text:#201b14;color-scheme:light}
.theme-bright{--paper:#171a16;--ink:#f9f9ed;--muted:#c2c7b8;--line:#f9f9ed30}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:24px}body{margin:0;background:var(--paper);color:var(--ink);font-size:16px;line-height:1.6}a{color:inherit;text-decoration:none;touch-action:manipulation}a:focus-visible{outline:3px solid var(--ink);outline-offset:5px}h1,h2,h3,p,figure,ul,dl{margin:0}p,dd,h1,h2,h3,a{overflow-wrap:anywhere}h1,h2{font-family:Georgia,serif;font-weight:400;line-height:1.08;letter-spacing:-.05em;text-wrap:balance}h1{font-size:clamp(40px,5.4vw,88px);margin:26px 0}h2{font-size:clamp(30px,4vw,58px);max-width:16ch;margin:14px 0 30px}h3{font-size:clamp(20px,2.2vw,30px);font-weight:500;line-height:1.3}.notice{padding:10px 20px;font-size:12px;text-align:center;background:var(--ink);color:var(--paper)}.skip{position:absolute;top:-100px}.skip:focus{top:12px;left:12px;padding:12px;background:var(--paper);z-index:3}header,main,footer{max-width:1600px;margin:auto}header{display:flex;justify-content:space-between;gap:24px;align-items:center;padding:24px var(--gutter);border-bottom:1px solid var(--line)}nav{display:flex;gap:24px;font-size:14px}nav a{padding:8px 0}.brand{font-size:20px;font-weight:600;display:flex;gap:12px;align-items:center;min-width:0}.brand-dot{width:18px;height:18px;border-radius:50%;background:var(--accent);flex-shrink:0}.logo{width:40px;height:40px;object-fit:contain}.hero{display:grid;grid-template-columns:1.1fr 1fr;gap:6%;align-items:center;padding:70px var(--gutter) 40px}.hero-copy{min-width:0}.eyebrow{font-size:12px;letter-spacing:.14em;text-transform:uppercase}.location,.description,.muted{color:var(--muted)}.location{font-size:13px;margin-top:12px}.description{font-size:18px;line-height:1.75;white-space:pre-wrap}.cta{display:flex;justify-content:space-between;gap:30px;width:fit-content;max-width:100%;align-items:center;background:var(--accent);color:var(--accent-text);padding:16px 24px;border-radius:10px;margin-top:30px;font-weight:600;min-height:48px}.cta:hover{box-shadow:0 6px 30px color-mix(in srgb,var(--accent) 30%,transparent)}figure{min-width:0}figcaption{font-size:11px;color:var(--muted);margin-top:12px}.art{width:100%;position:relative;isolation:isolate;min-height:420px;aspect-ratio:1/1.1;overflow:hidden;border-radius:120px 120px 20px 20px;background:color-mix(in srgb,var(--accent) 10%,var(--paper));border:1px solid var(--line)}.art>img{position:absolute;width:100%;height:100%;object-fit:cover}.art>svg{position:absolute;inset:0;width:100%;height:100%;color:var(--accent);padding:5%;filter:drop-shadow(0 12px 16px #0002)}.art-solid{fill:currentColor;stroke:none}.art-wash{fill:color-mix(in srgb,var(--accent) 18%,var(--paper))}main:focus-visible{outline:3px solid var(--ink);outline-offset:-3px}figcaption{overflow-wrap:anywhere}.family-auto .art,.family-fitness .art{border-radius:12px;transform:skewY(-3deg)}.family-auto h1,.family-fitness h1,.family-services h1{font-family:"Segoe UI",Arial,sans-serif;font-weight:750;letter-spacing:-.06em}.family-kids .art{border-radius:45% 45% 40% 10%}.family-lounge .art{border-radius:50% 50% 12px 12px}.theme-bright .hero-copy{background:var(--accent);color:var(--accent-text);padding:30px;border-radius:20px}.theme-bright .hero-copy :is(.description,.location){color:var(--accent-text)}.theme-bright .cta{background:#151714;color:#fff;border:1px solid #fff7}.theme-cream .eyebrow{color:var(--ink)}section:not(.hero){padding:65px var(--gutter);border-top:1px solid var(--line)}ul{list-style:none;padding:0}li{display:flex;align-items:center;gap:24px;padding:25px 0;border-top:1px solid var(--line)}li>span:first-child{font-size:12px;color:var(--muted)}li>span:last-child{margin-left:auto}li h3{min-width:0}.split{display:grid;grid-template-columns:1fr 1fr;gap:8%}.about{white-space:pre-wrap;font-size:18px;line-height:1.85}.muted{font-size:13px;margin-top:16px;line-height:1.75}dl>div{padding:18px 0;border-bottom:1px solid var(--line)}dt{font-size:12px;color:var(--muted)}dd{margin:8px 0 0;font-size:20px;white-space:pre-wrap}footer>*{min-width:0;max-width:100%;overflow-wrap:anywhere}footer{display:flex;justify-content:space-between;gap:20px;padding:30px var(--gutter);font-size:12px;border-top:1px solid var(--line)}
@media(max-width:760px){.hero{grid-template-columns:1fr;gap:36px;padding-top:36px}nav{gap:14px;font-size:12px}header{gap:14px;flex-wrap:wrap}.brand{font-size:18px}.art{min-height:260px;max-height:440px;aspect-ratio:1.2}.split{grid-template-columns:1fr;gap:24px}section:not(.hero){padding-block:40px}footer{flex-wrap:wrap}}
@media(prefers-reduced-motion:no-preference){a{transition:background-color .18s,box-shadow .18s,transform .18s}.cta:active{transform:scale(.98)}}@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
'''

CSS += """
.family-noir{--paper:#12120f;--ink:#f1f0df;--muted:#b7b7a5}.family-noir .hero{grid-template-columns:1.5fr 1fr}.family-noir h1{font-family:Arial,sans-serif;font-weight:900;text-transform:uppercase;letter-spacing:-.075em;font-size:clamp(50px,7vw,118px)}.family-noir .art{border-radius:0 180px 0 0}.family-noir .cta{border-radius:0}
.family-pulse{--paper:#f0eee7;--ink:#161a18;--muted:#525952;--line:#161a1824}.family-pulse h1{font-family:Arial,sans-serif;text-transform:uppercase;font-weight:900;font-style:italic;letter-spacing:-.07em}.family-pulse .art{border-radius:48% 48% 12px 12px;background:#1a2220;color:var(--accent);transform:rotate(4deg)}.family-pulse li{background:var(--accent);padding:24px;margin-top:8px;color:#171c18}.family-pulse li>span{color:#353a33}
.family-forma{--paper:#e9e9e6;--ink:#242a30;--muted:#59616b;--line:#242a3024}.family-forma .hero{grid-template-columns:1fr 1.3fr;gap:3%}.family-forma .art{border-radius:4px;aspect-ratio:1.4;background:#c7cace}.family-forma h1{font-family:Arial,sans-serif;font-size:clamp(42px,5vw,84px);font-weight:500;letter-spacing:-.07em}.family-forma .cta{background:#242a30;color:white;border-radius:100px}.family-forma section:not(.hero){border-top:1px solid #242a3050}
.family-petal{--paper:#f9f2ee;--ink:#4b302f;--muted:#796261;--line:#4b302f25}.family-petal h1{font-style:italic;max-width:11ch}.family-petal .art{border-radius:50% 50% 50% 4px;background:#f1dcd6}.family-petal .brand-dot{border-radius:2px;transform:rotate(45deg)}.family-petal .cta{border-radius:100px;background:#4b302f;color:#fff4ec}.family-petal li{border-radius:20px;padding:24px;background:#f1e4dc;margin-top:10px}
.family-table{--paper:#f4ead8;--ink:#4a241b;--muted:#795e52;--line:#4a241b30}.family-table .hero{grid-template-columns:1fr 1fr}.family-table h1{font-size:clamp(48px,6vw,102px);font-style:italic}.family-table .art{border-radius:50% 50% 8px 8px;background:#a2442e;color:#f4ead8}.family-table .cta{border-radius:3px;background:#a2442e;color:#fff2db}.family-table .split{background:#e8d4b8}
.family-haven{--paper:#e7eeea;--ink:#20352c;--muted:#52685d;--line:#20352c25}.family-haven .hero{padding-block:90px;grid-template-columns:1fr 1.1fr}.family-haven h1{font-size:clamp(44px,6vw,96px)}.family-haven .art{border-radius:200px 200px 8px 8px;background:#bbcbbc}.family-haven .cta{border-radius:100px;background:#20352c;color:#f2f7ee}.family-haven .split{background:#20352c;color:#e7eeea;--muted:#afc2b6;--line:#ffffff30}
@media(prefers-reduced-motion:no-preference){.family-pulse .art svg,.family-petal .art svg{animation:concept-float 8s ease-in-out infinite}@keyframes concept-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-16px)}}}
@media(max-width:760px){.family-noir .hero,.family-pulse .hero,.family-forma .hero,.family-table .hero,.family-haven .hero{grid-template-columns:1fr}.family-haven .hero{padding-block:40px}.family-noir h1{font-size:52px}}
"""


PREMIUM_CSS="""
/* Renderer 6. Saved versions retain their stored, immutable HTML. */
body{background-image:radial-gradient(ellipse at 95% 0%,color-mix(in srgb,var(--accent) 8%,transparent),transparent 50%)}header{padding-block:28px}.hero{padding-block:95px 80px;gap:7%}.hero h1{line-height:.98;text-wrap:balance;letter-spacing:-.055em;font-size:clamp(48px,6.6vw,112px);max-width:13ch}.hero .description{max-width:45ch;font-size:17px;line-height:1.9;margin-top:30px}.hero figure{position:relative;margin:0}.hero figure::after{content:'';position:absolute;inset:20px -14px -10px 24px;border:1px solid var(--line);border-radius:inherit;z-index:-1;transform:rotate(5deg)}.art{box-shadow:0 30px 80px #00000014}.cta{border-radius:100px;padding:18px 30px;gap:36px;font-size:14px}.cta span{font-size:21px}.location{letter-spacing:.03em}.eyebrow{font-size:10px;letter-spacing:.22em}.brand{letter-spacing:-.03em}#services{padding-block:80px}#services>ul{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;margin-top:36px}#services li{min-width:0;display:grid;grid-template-columns:1fr auto;align-content:space-between;min-height:170px;padding:25px;border:1px solid var(--line);border-radius:16px;background:color-mix(in srgb,var(--paper) 94%,var(--accent));transition:transform .25s,border-color .25s}#services li h3{grid-row:2;grid-column:1/-1;font-size:24px;line-height:1.2;font-weight:500;overflow-wrap:anywhere}#services li>span:last-child{grid-row:1;grid-column:2}#services li:hover{transform:translateY(-5px);border-color:var(--accent)}.split{gap:12%;padding-block:85px!important}.split h2{font-size:clamp(32px,4vw,60px);letter-spacing:-.05em;line-height:1.05}#contact{background:color-mix(in srgb,var(--accent) 7%,var(--paper));border-radius:32px 32px 0 0}.notice{font-family:Arial,sans-serif;font-size:10px;letter-spacing:.04em;padding:9px 5%;position:relative}.family-noir .hero h1,.family-pulse .hero h1{text-transform:uppercase}.family-forma .hero h1{font-size:clamp(48px,6vw,94px);font-weight:500}.family-petal #services li{border-radius:70px 70px 16px 16px;min-height:210px}.family-table #services li{border-radius:3px}.family-health .art{border-radius:45% 45% 18px 18px}.family-health #contact{background:#e8f2ef;color:#173c36;--muted:#516862;--line:#173c3622}.family-noir #services li{background:#20221a}.family-pulse #services li{background:var(--accent);color:#161a18}.family-pulse #services li span{color:#303a2b}
@media(prefers-reduced-motion:no-preference){.hero-copy{animation:hero-arrival .7s both}.hero figure{animation:art-arrival 1s both}.art svg{animation:art-breath 12s ease-in-out infinite}@keyframes hero-arrival{from{transform:translateY(14px)}to{transform:translateY(0)}}@keyframes art-arrival{from{transform:translateY(22px) rotate(2deg)}to{transform:translateY(0) rotate(0)}}@keyframes art-breath{50%{transform:scale(1.025) translateY(-7px)}}}
@media(max-width:760px){.hero{padding-block:45px;gap:40px}.hero h1{font-size:clamp(42px,12vw,70px)}.hero .description{font-size:16px;margin-top:22px}.hero figure::after{inset:14px 0 -7px 18px;transform:rotate(2deg)}#services>ul{grid-template-columns:minmax(0,1fr);gap:10px}#services li{min-height:125px}.split{padding-block:45px!important;gap:25px}.hero figure{margin-right:8px}#contact{border-radius:22px 22px 0 0}.family-petal #services li{border-radius:20px;min-height:125px}.family-noir .hero h1{font-size:clamp(42px,12vw,60px)}}
"""
