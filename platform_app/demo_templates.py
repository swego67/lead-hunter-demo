"""Original, self-contained demo layouts. No scripts, remote resources or invented claims."""
import base64
import html
import re
from functools import lru_cache
from pathlib import Path

from .domain import text
from .demo_images import validate_image
from .site_brief import validate_brief
from .demo_html import sanitize_html, render_custom
from .demo_families import metadata, FAMILIES, render_family

ASSETS = Path(__file__).with_name('demo_assets')
TEMPLATES = {
    'atelier': {'name':'Atelier', 'category':'Студии · интерьеры · архитектура',
                'description':'Архитектурная редакционная композиция, крупная типографика и широкая фотография.',
                'color':'#ecebe5', 'headline':'Пространство, в котором хочется остаться.', 'eyebrow':'Дизайн с характером'},
    'care': {'name':'Care', 'category':'Клининг · сервис · услуги',
             'description':'Светлый сервисный дизайн, мягкие формы и понятный выбор услуг.',
             'color':'#d5e8a7', 'headline':'Больше пространства для вашей жизни.', 'eyebrow':'Забота в деталях'},
    'bistro': {'name':'Bistro', 'category':'Кафе · рестораны · кофейни',
               'description':'Тёмный кофейный фон, атмосферный первый экран и меню в редакционной подаче.',
               'color':'#211b18', 'headline':'Место для ваших маленьких ритуалов.', 'eyebrow':'Вкус момента'},
}
TEMPLATES.update(metadata())


def catalog():
    return [{'id':key, **value, 'preview_url':f'/template-preview/{key}',
             'image_url':f'/demo-art/{key}.svg' if key in FAMILIES else f'/demo-assets/{key}.jpg'} for key,value in TEMPLATES.items()]


def validate_config(title, description, options=None, *, incomplete=False):
    options = options or {}
    template = options.get('template','atelier')
    if not isinstance(template,str) or template not in (*TEMPLATES,'classic'):
        raise ValueError('Выберите шаблон из коллекции')
    demo_theme=options.get('demo_theme','dark' if template in FAMILIES else 'original')
    demo_accent=options.get('demo_accent','')
    if demo_theme not in ('original','dark','cream','bright'):raise ValueError('Выберите тему демо')
    if not isinstance(demo_accent,str) or demo_accent and not re.fullmatch(r'#[0-9a-fA-F]{6}',demo_accent):raise ValueError('Выберите акцент демо в формате #RRGGBB')
    services = options.get('services',[])
    if isinstance(services,str):
        services = [s.strip() for s in services.splitlines() if s.strip()]
    if not isinstance(services,list) or len(services)>6:
        raise ValueError('Допустимо до 6 услуг, по одной на строку')
    photo=validate_image(text(options.get('photo_data'),'Фото',470_000),'photo')
    logo=validate_image(text(options.get('logo_data'),'Логотип',140_000),'logo')
    style=_image_style(options.get('image_style','none' if template in FAMILIES else 'stock'))
    if style=='custom' and not photo:raise ValueError('Сначала загрузите собственное фото')
    position=options.get('photo_position','center')
    if position not in ('top','center','bottom'):raise ValueError('Выберите кадрирование фото')
    language=options.get('language','ru');mode=options.get('content_mode','template')
    if language not in ('ru','en') or mode not in ('template','html'):raise ValueError('Выберите язык и режим демо')
    custom=text(options.get('custom_html'),'HTML макета',160_000)
    if custom:custom=sanitize_html(custom)['html']
    if mode=='html' and not custom:raise ValueError('Сначала добавьте и проверьте HTML макета')
    gallery=options.get('gallery',[])
    if not isinstance(gallery,list) or len(gallery)>12:raise ValueError('Допустимо до 12 фотографий')
    photos=[]
    for item in gallery:
        if not isinstance(item,dict) or set(item)!={'data','alt'}:raise ValueError('Неверные поля фотографии')
        data=validate_image(text(item['data'],'Фото галереи',107_000,True),'gallery')
        photos.append({'data':data,'alt':text(item['alt'],'Описание фотографии',200)})
    return {'template':template,'demo_theme':demo_theme,'demo_accent':demo_accent.lower(), 'title':text(title,'Заголовок',200,not incomplete),
            'description':text(description,'Описание',2000,not incomplete),
            'about':text(options.get('about'),'О компании',2000),
            'eyebrow':text(options.get('eyebrow'),'Надпись над заголовком',80),
            'services':[text(s,'Услуга',120,True) for s in services],
            'phone':text(options.get('phone'),'Телефон демо',100),
            'address':text(options.get('address'),'Адрес демо',300),
            'hours':text(options.get('hours'),'Часы работы',150),
            'image_style':style,'photo_data':photo,'logo_data':logo,
            'photo_alt':text(options.get('photo_alt'),'Описание фото',200),
            'photo_caption':text(options.get('photo_caption'),'Подпись к фото',200),
            'photo_position':position,'design_brief':validate_brief(options.get('design_brief')),
            'language':language,'content_mode':mode,'custom_html':custom,'gallery':photos}


def _image_style(value):
    if value not in ('stock','none','custom'):
        raise ValueError('Выберите фото шаблона, своё фото или оформление без фотографии')
    return value


def snapshot_company(company):
    return {k:company.get(k,'') for k in ('name','city','country','category')}


@lru_cache(maxsize=3)
def image_data(template):
    if template not in TEMPLATES:
        raise ValueError('Неизвестный шаблон')
    return 'data:image/jpeg;base64,'+base64.b64encode((ASSETS/(template+'.jpg')).read_bytes()).decode('ascii')


def decorative_artwork(template):
    """Original, static contours. No uploaded SVG, scripts or external references."""
    paths = []
    for index in range(20):
        offset = index * 13
        if template == 'atelier':
            shape = f'M {-180 + offset} 600 C {20 + offset} 420 {-80 + offset} 140 {130 + offset} 50 S {470 + offset} 150 {720 + offset} -90'
        elif template == 'care':
            shape = f'M -80 {120 + offset} C 180 {-180 + offset} 240 {600 + offset} 510 {280 + offset} S 780 {80 + offset} 1000 {220 + offset}'
        else:
            shape = f'M {-100 + offset} 650 C {-100 + offset} 180 {140 + offset} -160 {370 + offset} 70 S {520 + offset} 530 {960 + offset} 170'
        paths.append(f'<path d="{shape}"/>')
    return '<div class="artwork" role="img" aria-label="Декоративная композиция"><svg viewBox="0 0 900 600" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false"><g fill="none" stroke="currentColor" stroke-width="1.2">'+''.join(paths)+'</g></svg></div>'


def render_demo(company, config):
    if config.get('content_mode')=='html':return render_custom(company,config)
    content=render_template(company,config)
    photos=config.get('gallery',[])
    if len(photos)>1:
        # The first photo is the hero. Keep the rest in the reading order,
        # before contact information, never after the site's footer.
        heading='Photos supplied by the author' if config.get('language')=='en' else 'Фотографии автора'
        gallery='<section class="demo-gallery" aria-labelledby="demo-gallery-title"><h2 id="demo-gallery-title">'+heading+'</h2><div class="demo-gallery-grid">'+''.join('<figure><img width="800" height="600" loading="lazy" decoding="async" src="'+p['data']+'" alt="'+html.escape(p['alt'],quote=True)+'"><figcaption>'+html.escape(p['alt'])+'</figcaption></figure>' for p in photos[1:])+'</div></section>'
        contact=re.search(r'<section\b[^>]*\bid="contact"',content)
        position=contact.start() if contact else content.index('</main>')
        content=content[:position]+gallery+content[position:]
        content=content.replace('</style>',GALLERY_CSS+'</style>',1)
    return content


GALLERY_CSS='''
.demo-gallery{padding:clamp(24px,5vw,72px) var(--gutter,5%);border-top:1px solid var(--line,#cdd8cf)}
.demo-gallery h2{font-size:clamp(1.8rem,4vw,3.5rem);margin:0 0 1.5rem;max-width:none;overflow-wrap:anywhere}
.demo-gallery-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:24px}
.demo-gallery-grid figure{margin:0;min-width:0}
.demo-gallery-grid img{display:block;width:100%;height:auto;aspect-ratio:4/3;object-fit:cover;border-radius:12px}
.demo-gallery-grid figcaption{font-size:.85rem;line-height:1.7;margin-top:.75rem;overflow-wrap:anywhere;color:var(--muted,#58625c)}
'''


def render_template(company, config):
    if config.get('gallery'):
        config={**config,'photo_data':config['gallery'][0]['data'],'image_style':'custom','photo_alt':config['gallery'][0]['alt']}
    e = lambda value: html.escape(str(value or ''), quote=True)
    template = config.get('template', 'classic')
    if template == 'classic':
        return render_classic(company, config)
    meta = TEMPLATES[template]
    if template in FAMILIES:return render_family(company,config,meta)
    name = e(company.get('name') or 'Название компании')
    city = e(company.get('city') or 'Город не указан')
    category = e(company.get('category') or 'Ваша сфера деятельности')
    title = e(config.get('title') or 'Здесь появится ваш заголовок')
    description = e(config.get('description') or 'Добавьте описание компании в редакторе. Этот текст — место для ваших сведений.')
    eyebrow = e(config.get('eyebrow') or meta['eyebrow'])
    about = (f'<p>{e(config["about"])}</p>' if config.get('about') else
             '<p class="placeholder">Здесь появится рассказ о компании. Добавьте подтверждённое содержание в поле «О компании» в редакторе.</p>')
    about += '<p class="content-note">Содержание предоставляется и проверяется автором макета.</p>'
    stock = config.get('image_style', 'stock') == 'stock'
    custom = config.get('image_style') == 'custom' and bool(config.get('photo_data'))
    if custom:
        picture = f'<img class="custom-photo crop-{config.get("photo_position", "center")}" src="{config["photo_data"]}" alt="{e(config.get("photo_alt") or "Фотография, добавленная автором макета")}" width="1600" height="1000" fetchpriority="high">'
        caption = e(config.get('photo_caption') or 'Фото добавлено автором макета')
    elif stock:
        picture = f'<img src="{image_data(template)}" alt="Иллюстративная фотография Unsplash; не фотография компании" width="1500" height="1000" fetchpriority="high">'
        caption = 'Иллюстрация настроения · Unsplash · не фото компании'
    else:
        picture = decorative_artwork(template)
        caption = 'Декоративная композиция · Lead Hunter'
    figure = f'<figure class="hero-figure"><div class="picture">{picture}</div><figcaption>{caption}</figcaption></figure>'
    arrow = '<span aria-hidden="true">↗</span>'
    brand_mark = (f'<img class="company-logo" src="{config["logo_data"]}" alt="Логотип компании" width="48" height="48">' if config.get('logo_data') else
                  '<span class="brand-mark" aria-hidden="true">'+{'atelier':'a.','care':'✳','bistro':'b.'}[template]+'</span>')
    brand = f'<a class="brand" href="#content">{brand_mark}<span>{name}</span></a>'
    header = f'<header class="site-header">{brand}<nav aria-label="Навигация демо"><a href="#about">О нас</a><a href="#services">Услуги</a><a class="nav-contact" href="#contact">Контакты {arrow}</a></nav></header>'
    service_items = ''.join(f'<li><h3>{e(service)}</h3>{arrow}</li>' for service in config.get('services', []))
    if service_items:
        services = f'<ul class="service-list">{service_items}</ul>'
    else:
        services = '<p class="empty-services">Добавьте услуги в редакторе — здесь появятся направления вашей работы.</p>'
    facts = ''.join(f'<div><dt>{label}</dt><dd>{e(config.get(key))}</dd></div>' for label, key in
                    [('Телефон', 'phone'), ('Адрес', 'address'), ('Часы работы', 'hours')] if config.get(key))
    if not facts:
        facts = '<div class="placeholder"><dt>Контактные данные</dt><dd>Добавьте подтверждённые сведения в редакторе</dd></div>'
    contact_note = '<p class="contact-caption">Это локальный предпросмотр. Контакты показаны как текст; звонки, заявки и бронирования не отправляются.</p>'
    place = f'<div class="place-line"><span>{category}</span><span>{city}</span></div>'
    if template == 'atelier':
        content = f'''<section class="hero atelier-hero"><div class="atelier-heading"><p class="eyebrow">{eyebrow}</p><h1>{title}</h1></div><div class="atelier-intro"><p class="description">{description}</p><a class="cta" href="#contact">Обсудить проект {arrow}</a></div>{figure}{place}</section>
<section class="about section" id="about"><div class="section-intro"><p class="section-label">Наш подход</p><h2>Внимание к пространству.</h2></div><div class="about-copy">{about}</div></section>
<section class="services section" id="services"><div class="section-intro"><p class="section-label">Что мы делаем</p><h2>Направления работы</h2></div>{services}</section>
<section class="contact section" id="contact"><div><p class="section-label">Начнём с разговора</p><h2>Место для вашей идеи.</h2>{contact_note}</div><dl>{facts}</dl></section>'''
    elif template == 'care':
        content = f'''<section class="hero care-hero"><div class="care-intro"><p class="eyebrow">{eyebrow}</p><h1>{title}</h1><p class="description">{description}</p><a class="cta" href="#services">Выбрать услугу {arrow}</a></div>{figure}{place}</section>
<section class="services section" id="services"><div class="section-intro"><p class="section-label">Чем можем помочь</p><h2>Больше времени для важного.</h2><a class="text-link" href="#contact">Контакты и часы работы {arrow}</a></div>{services}</section>
<section class="about section" id="about"><div class="care-symbol" aria-hidden="true">✳</div><div class="section-intro"><p class="section-label">О компании</p><h2>Забота в простых деталях.</h2></div><div class="about-copy">{about}</div></section>
<section class="contact section" id="contact"><div><p class="section-label">Осталось познакомиться</p><h2>Расскажите о вашей задаче.</h2>{contact_note}</div><dl>{facts}</dl></section>'''
    else:
        content = f'''<section class="hero bistro-hero"><figure class="hero-figure"><div class="bistro-stage"><div class="picture">{picture}</div><div class="bistro-intro"><p class="eyebrow">{eyebrow}</p><h1>{title}</h1><p class="description">{description}</p><a class="cta" href="#services">Познакомиться с нами {arrow}</a></div></div><figcaption>{caption}</figcaption></figure>{place}</section>
<section class="about section" id="about"><div class="section-intro"><p class="section-label">О нашем месте</p><h2>Повод остаться чуть дольше.</h2></div><div class="about-copy">{about}</div></section>
<section class="services section" id="services"><div class="section-intro"><p class="section-label">Меню и впечатления</p><h2>Что вас ждёт</h2></div>{services}</section>
<section class="contact section" id="contact"><div><p class="section-label">До встречи</p><h2>Заходите на чашку и разговор.</h2>{contact_note}</div><dl>{facts}</dl></section>'''
    theme = {'atelier':'#ecebe5', 'care':'#f8faf5', 'bistro':'#211b18'}[template]
    return f'''<!doctype html><html lang="ru" class="demo-v2 {template}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="{theme}"><meta name="robots" content="noindex,nofollow"><title>Демонстрация · {name}</title><style>{CSS_V2}</style></head>
<body><a class="skip" href="#content">Перейти к содержимому</a><div class="demo-notice">ДЕМОНСТРАЦИЯ · Неофициальный макет. Обращения и оплата не подключены.</div>{header}<main id="content" tabindex="-1">{content}</main><footer><a class="footer-name" href="#content">{name}</a><span>{city}</span><span>Концепция {meta['name']}</span></footer><div class="demo-credits">Создано в Lead Hunter · Локальное демо · Не действующий сайт компании{(' · Фото: Unsplash, иллюстрация' if stock else '')}</div></body></html>'''


def template_preview(template):
    if template not in TEMPLATES:
        raise LookupError('Шаблон не найден')
    meta=TEMPLATES[template]
    if template in FAMILIES:
        config=validate_config(meta['headline'],'Учебный образец оформления. Замените тексты проверенными материалами компании.',{'template':template,'image_style':'none'})
        return render_demo({'name':meta['name']+' · DEMO','city':'Ваш город','category':meta['category']},config)
    descriptions={'atelier':'Свет, фактуры и продуманные детали. Здесь можно рассказать о подходе студии и показать характер будущего проекта.',
                  'care':'Освободите время для того, что вам нравится. Здесь можно рассказать об услугах, подходе и заботе о пространстве.',
                  'bistro':'Аромат свежего кофе, неспешные разговоры и любимое место у окна. Здесь начинается история вашего заведения.'}
    services={'atelier':['Интерьеры','Архитектура','Декор и комплектация'],
              'care':['Уборка дома','Забота об офисе','После ремонта'],
              'bistro':['Кофе и напитки','Завтраки','Сезонное меню']}
    about={'atelier':'Будущий интерьер начинается с ощущения: как в нём падает свет, как звучит тишина, как живут привычные вещи. В этом блоке можно рассказать о философии вашей студии.',
           'care':'Уют складывается из небольших деталей. В этом блоке можно описать, как устроена работа, какие задачи вы решаете и что важно для ваших клиентов.',
           'bistro':'Есть места, куда приходят за настроением. В этом блоке можно рассказать о кухне, пространстве и той атмосфере, которую вы создаёте для гостей.'}
    config=validate_config(meta['headline'],descriptions[template],{'template':template,'services':services[template],'about':about[template]})
    return render_demo({'name':meta['name']+' · DEMO','city':'Ваш город','category':meta['category']},config)


def render_classic(company, config):
    e=lambda value:html.escape(str(value or ''))
    logo=f'<img class="company-logo" src="{config["logo_data"]}" alt="Логотип компании">' if config.get('logo_data') else ''
    photo=f'<img class="classic-photo" style="width:100%;max-height:500px;object-fit:cover;object-position:center {config.get("photo_position","center")}" src="{config["photo_data"]}" alt="{e(config.get("photo_alt") or "Фото автора макета")}">' if config.get('image_style')=='custom' and config.get('photo_data') else '' 
    return f'''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Демонстрация · {e(company.get('name'))}</title><style>{CSS}body{{background:#f6f4ed;color:#17362d}}.classic-main{{padding:70px 8%;max-width:1200px;margin:auto}}.classic-main h1{{font:clamp(36px,7vw,80px)/1.1 Georgia,serif}}.classic-main p{{line-height:1.8;white-space:pre-wrap;margin:25px 0}}.classic-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin-top:50px}}.classic-grid article{{padding:25px;border:1px solid #cdd8cf;border-radius:18px}}</style><body><div class="demo-notice">ДЕМОНСТРАЦИЯ · Неофициальный макет, не действующий сайт компании. Контактные формы и оплата отключены.</div><header class="site-header"><strong>{logo}{e(company.get('name'))}</strong><span>{e(company.get('city'))}</span></header><main class="classic-main"><p class="eyebrow">{e(company.get('category'))}</p><h1>{e(config.get('title'))}</h1>{photo}<p>{e(config.get('description'))}</p><span class="cta">Здесь будет обращение к компании</span><section class="classic-grid"><article>01<h3>Услуги</h3><p>Содержание добавляется после подтверждения.</p></article><article>02<h3>Подход</h3><p>Факты и материалы предоставляются компанией.</p></article><article>03<h3>Контакты</h3><p>В этой демонстрации обращения отключены.</p></article></section></main><footer>Подготовлено в Lead Hunter · Локальный предпросмотр · Публикация не выполнена</footer></body></html>'''


CSS_V2 = '''
:root{color-scheme:light;font-family:"Segoe UI",Arial,sans-serif;font-synthesis:none;--paper:#ecebe5;--ink:#252b28;--muted:#58625c;--accent:#68766a;--line:#c6ccc3;--gutter:clamp(1.25rem,4.6vw,5rem)}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:1.5rem}
body{margin:0;background:var(--paper);color:var(--ink);font-size:1rem;line-height:1.6;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none;touch-action:manipulation;-webkit-tap-highlight-color:#68766a35}
a:focus-visible,main:focus-visible{outline:3px solid currentColor;outline-offset:6px}
a:hover{text-decoration:underline;text-underline-offset:.3em}
h1,h2,h3,p,figure,ul{margin:0}
h1,h2,h3{font-weight:400;line-height:1.05;overflow-wrap:anywhere;text-wrap:balance}
h1,h2{font-family:Georgia,"Times New Roman",serif;letter-spacing:-.055em}
h1{font-size:clamp(3rem,6.8vw,6.7rem)}
h2{font-size:clamp(2.2rem,4.5vw,4.5rem)}
p,dd,.brand,.footer-name,.place-line{overflow-wrap:anywhere}
section[id]{scroll-margin-top:1.5rem}
.skip{position:absolute;top:-10rem;left:1rem;z-index:10;padding:1rem;background:var(--ink);color:var(--paper)}
.skip:focus{top:1rem}
.demo-notice{padding:.6rem max(1rem,env(safe-area-inset-right)) .6rem max(1rem,env(safe-area-inset-left));background:#25362f;color:#fff;font-size:.75rem;text-align:center;line-height:1.5}
.site-header,main,footer,.demo-credits{max-width:1600px;margin-inline:auto}
.site-header{display:flex;align-items:center;justify-content:space-between;gap:2rem;padding:1.6rem var(--gutter);border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:.75rem;font-size:1.1rem;font-weight:600;min-width:0;line-height:1.25}
.brand-mark{font:italic 2.4rem/1 Georgia,serif;flex-shrink:0}
.company-logo{display:block;width:3rem;height:3rem;object-fit:contain;flex-shrink:0}
.site-header nav{display:flex;align-items:center;gap:2rem;font-size:.875rem;flex-shrink:0}
.site-header nav a{padding:.5rem 0}
.nav-contact{display:flex;gap:1.5rem;border-bottom:1px solid currentColor}
.hero{padding:3.4rem var(--gutter) 0}
.eyebrow,.section-label{font-size:.85rem;line-height:1.5;margin-bottom:1.5rem}
.description{max-width:42rem;color:var(--muted);line-height:1.8;white-space:pre-wrap}
.cta,.text-link{display:inline-flex;align-items:center;justify-content:space-between;gap:2.5rem;min-height:2.75rem;max-width:100%;overflow-wrap:anywhere;font-size:.9rem;font-weight:600;line-height:1.4}
.cta{margin-top:1.8rem;padding:.9rem 0;border-bottom:1px solid currentColor}
.cta>span,.text-link>span{font-size:1.35rem;flex-shrink:0}
.text-link{margin-top:1.5rem;border-bottom:1px solid currentColor}
.hero-figure{min-width:0}
.picture{position:relative;overflow:hidden;background:#c4cbbd}
.picture>img{display:block;width:100%;height:100%;object-fit:cover;object-position:center}
.hero-figure figcaption{font-size:.75rem;color:var(--muted);line-height:1.6;margin-top:.65rem}
.picture .custom-photo.crop-top{object-position:center top}
.picture .custom-photo.crop-center{object-position:center center}
.picture .custom-photo.crop-bottom{object-position:center bottom}
.artwork{height:100%;width:100%;color:#55674f;background:#d3d9c8}
.artwork svg{display:block;height:100%;width:100%}
.place-line{display:flex;justify-content:space-between;gap:2rem;border-bottom:1px solid var(--line);padding:1.6rem 0;font-size:.8rem;line-height:1.5}
.place-line>span{min-width:0}
.section{padding:6rem var(--gutter)}
.section-intro,.about-copy,.contact>div,.contact dl{min-width:0}
.about-copy>p{font-size:1.1rem;line-height:1.9;white-space:pre-wrap}
.about-copy .content-note{font-size:.75rem;line-height:1.7;color:var(--muted);margin-top:1.5rem}
.placeholder,.empty-services{color:var(--muted)}
.empty-services{padding:1.6rem 0;border-top:1px solid var(--line);line-height:1.8}
.service-list{list-style:none;padding:0;min-width:0}
.service-list li{display:flex;align-items:baseline;justify-content:space-between;gap:1.5rem;min-width:0}
.service-list li>span{flex-shrink:0;font-size:1.5rem}
.service-list h3{font-size:1.8rem;line-height:1.25;min-width:0}
.contact{display:grid;grid-template-columns:1.2fr 1fr;gap:6rem}
.contact h2{max-width:12ch}
.contact-caption{max-width:28rem;font-size:.8rem;line-height:1.8;margin-top:1.75rem}
.contact dl{margin:0;align-self:center}
.contact dl>div{padding:1.25rem 0;border-bottom:1px solid var(--line)}
.contact dt{font-size:.8rem;margin-bottom:.4rem}
.contact dd{font-size:1.3rem;line-height:1.5;margin:0;white-space:pre-wrap}
footer{display:flex;justify-content:space-between;align-items:baseline;gap:1.5rem;padding:2rem var(--gutter);font-size:.8rem}
.footer-name{max-width:55%;font-size:1.1rem;font-weight:600}
.demo-credits{padding:1.2rem var(--gutter) max(1.2rem,env(safe-area-inset-bottom));border-top:1px solid var(--line);color:var(--muted);font-size:.75rem;line-height:1.7;text-align:center}
/* Atelier: a wide architectural photograph and an asymmetric editorial grid. */
.atelier-hero{display:grid;grid-template-columns:1.65fr 1fr;gap:2.75rem 6%}
.atelier-heading,.atelier-intro{min-width:0}
.atelier-intro{align-self:end;padding-bottom:.45rem}
.atelier-hero .hero-figure,.atelier-hero .place-line{grid-column:1/-1}
.atelier-hero .picture{aspect-ratio:2.35}
.atelier-hero .place-line{margin-top:-1.5rem}
.atelier .about{display:grid;grid-template-columns:1fr 1fr;gap:10%}
.atelier .about-copy{padding-top:3rem}
.atelier .services{display:grid;grid-template-columns:1fr 1.3fr;gap:8%;padding-top:1.5rem}
.atelier .services h2{font-size:clamp(2.2rem,3.5vw,3.6rem)}
.atelier .service-list li{padding:1.6rem 0;border-top:1px solid var(--line)}
.atelier .service-list h3{font-family:Georgia,"Times New Roman",serif}
.atelier .contact{background:#293c32;color:#f0f0e7;--line:#718073;--muted:#d7dfd4}
.atelier .contact dt{color:#d7dfd4}
/* Care: a soft split hero, clear service choices and an inset contact panel. */
.care{--paper:#f8faf5;--ink:#183f35;--muted:#496557;--accent:#48735c;--line:#bdcdbd}
.care h1,.care h2,.care h3{font-family:"Segoe UI",Arial,sans-serif;font-weight:550;letter-spacing:-.055em}
.care .brand-mark{font:2.8rem/1 Georgia,serif;color:#48735c}
.care-hero{margin:1.5rem var(--gutter) 0;padding:2.8rem 3rem 0;background:#e6edda;border-radius:2.4rem;display:grid;grid-template-columns:1.1fr 1fr;gap:1.6rem 5%;align-items:center}
.care-intro{min-width:0;padding:.5rem 0}
.care h1{font-size:clamp(2.9rem,5.35vw,5.3rem);line-height:1.05}
.care .eyebrow{display:inline-block;padding:.45rem .9rem;background:#f8faf5;border-radius:2rem;margin-bottom:1.5rem}
.care .description{margin-top:1.6rem}
.care .cta{padding:1rem 1.4rem;border:0;border-radius:2rem;background:#183f35;color:#fff}
.care .cta:hover{background:#2f5948;text-decoration:none}
.care-hero .picture{height:530px;border-radius:10rem 2rem 2rem 2rem}
.care-hero .artwork{color:#437254;background:#d5e8a7}
.care-hero .place-line{grid-column:1/-1;border-top:1px solid var(--line);border-bottom:0;margin-top:.2rem}
.care .services{display:grid;grid-template-columns:1fr 1.2fr;gap:10%}
.care .services h2{max-width:12ch}
.care .service-list{display:grid;gap:.8rem}
.care .service-list li{padding:1.7rem 1.6rem;border-radius:1rem;background:#e9f0e2}
.care .service-list h3{font-size:1.5rem;letter-spacing:-.025em}
.care .about{margin:0 var(--gutter);padding:4rem 3rem;display:grid;grid-template-columns:.25fr 1fr 1.25fr;gap:5%;align-items:start;border-top:1px solid var(--line)}
.care-symbol{font:5rem/1 Georgia,serif;color:#6a8f48}
.care .about h2{font-size:clamp(2rem,3.3vw,3.4rem)}
.care .about-copy{padding-top:.1rem}
.care .contact{margin:2rem var(--gutter) 1.8rem;padding:4rem 3rem;border-radius:2.4rem;background:#d5e8a7;--line:#9bb776;--muted:#34523b;gap:8%}
.care .contact h2{font-size:clamp(2.2rem,4.2vw,4.1rem)}
/* Bistro: a cinematic cafe opening, followed by a menu-like vertical rhythm. */
.bistro{color-scheme:dark;--paper:#211b18;--ink:#efe1c9;--muted:#c4b5a1;--accent:#cc9b68;--line:#645446}
.bistro .demo-notice{background:#352920;color:#f2e9dc}
.bistro .site-header{border-bottom:0;padding-block:1.8rem}
.bistro .brand{font-family:Georgia,"Times New Roman",serif;font-size:1.3rem;font-weight:400}
.bistro .brand-mark{color:#cc9b68}
.bistro-hero{padding-top:0}
.bistro-stage{position:relative;isolation:isolate;min-height:650px;display:grid;align-items:center;background:#2e261e}
.bistro-stage>.picture{position:absolute;inset:0;z-index:-2;background:#2e261e}
.bistro-stage::before{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(90deg,rgba(24,19,15,.97),rgba(24,19,15,.9) 43%,rgba(24,19,15,.3))}
.bistro-intro{width:72%;padding:4rem;min-width:0;color:#fff4e1}
.bistro h1{font-size:clamp(3.2rem,6.3vw,6.1rem);line-height:1.04}
.bistro .eyebrow{color:#e1b88b}
.bistro .description{max-width:35rem;margin-top:1.8rem;color:#e4d8c8}
.bistro .cta{background:#ecd6b6;color:#291f18;border:0;padding:1rem 1.4rem}
.bistro .cta:hover{background:#fff1dc;text-decoration:none}
.bistro-stage .artwork{background:#3a271d;color:#a97547}
.bistro .about,.bistro .services{background:#f4eddf;color:#32251d;--muted:#6b594c;--line:#cdbda9}
.bistro .about{display:grid;grid-template-columns:1fr 1fr;gap:11%;padding-top:6rem;padding-bottom:5.5rem}
.bistro .about-copy{padding-top:3rem}
.bistro .services{display:grid;grid-template-columns:.8fr 1.2fr;gap:10%;padding-top:1rem;padding-bottom:6rem}
.bistro .services h2{font-size:clamp(2.5rem,4.4vw,4.2rem)}
.bistro .service-list li{padding:1.6rem 0;border-bottom:1px solid var(--line)}
.bistro .service-list li:first-child{border-top:1px solid var(--line)}
.bistro .service-list h3{font-family:Georgia,"Times New Roman",serif;font-size:2rem}
.bistro .contact{background:#e8d8be;color:#32251d;--line:#b7a287;--muted:#5f4c3e;gap:10%}
.bistro .contact .section-label{color:#6a4c31}
.bistro .contact h2{font-size:clamp(2.5rem,4.8vw,4.8rem)}
@media(max-width:1000px){
  .site-header nav{gap:1.3rem}.atelier-hero{gap:2rem 5%}.care-hero{padding:2rem 2rem 0}.care-hero .picture{height:460px}.care .about{padding-inline:1rem;grid-template-columns:1fr 1.3fr}.care-symbol{display:none}.contact{gap:3rem}.bistro-intro{width:82%;padding:3rem}
}
@media(max-width:760px){
  :root{--gutter:1.25rem}.site-header{padding-block:1.25rem;gap:1rem}.brand{font-size:1rem;gap:.5rem}.brand-mark{font-size:2rem}.site-header nav>a:not(.nav-contact){display:none}.nav-contact{gap:.65rem;font-size:.8rem}.site-header nav{flex-shrink:0}.company-logo{width:2.5rem;height:2.5rem}
  h1{font-size:clamp(2.8rem,10.5vw,4.6rem)}h2{font-size:clamp(2.2rem,8.5vw,3.2rem)}.eyebrow,.section-label{margin-bottom:1.2rem}.hero{padding-top:2.4rem}.description{line-height:1.8}.section{padding-block:3.4rem}.place-line{padding-block:1.25rem;gap:1.5rem;align-items:baseline}.place-line>span:first-child{max-width:65%}.place-line>span:last-child{text-align:right}.hero-figure figcaption{font-size:.75rem}.about-copy>p{font-size:1rem}.contact{grid-template-columns:1fr;gap:2rem}.contact h2{max-width:16ch}.contact dd{font-size:1.15rem}.contact-caption{font-size:.8rem}.service-list h3{font-size:1.5rem}.content-note{max-width:40rem}
  footer{flex-wrap:wrap;gap:.75rem 1.25rem;padding-block:1.6rem}.footer-name{max-width:100%;flex-basis:100%}.demo-credits{text-align:left}.atelier-hero{grid-template-columns:1fr;gap:1.7rem}.atelier-hero .picture{aspect-ratio:1.15}.atelier-hero .place-line{margin-top:-.6rem}.atelier .about{grid-template-columns:1fr;gap:1.6rem}.atelier .about-copy{padding-top:0}.atelier .services{grid-template-columns:1fr;gap:1.8rem;padding-top:.5rem}.atelier .service-list li{padding:1.3rem 0}.atelier .contact{padding-block:3.5rem}
  .care-hero{margin-top:.5rem;padding:1.6rem 1.35rem 0;border-radius:1.5rem;grid-template-columns:1fr;gap:1.3rem}.care h1{font-size:clamp(2.6rem,10vw,4rem)}.care .description{margin-top:1.4rem}.care-hero .picture{height:360px;border-radius:6rem 1.25rem 1.25rem 1.25rem}.care-hero .place-line{margin-top:0;padding-block:1.1rem}.care .services{grid-template-columns:1fr;gap:1.8rem}.care .services h2{max-width:16ch}.care .service-list li{padding:1.4rem 1.25rem}.care .service-list h3{font-size:1.3rem}.care .about{grid-template-columns:1fr;gap:1.7rem;padding:3rem 0}.care .about h2{font-size:2.4rem}.care .contact{margin-top:.5rem;padding:2.4rem 1.35rem;border-radius:1.5rem;gap:1.5rem}.care .contact h2{font-size:2.6rem}
  .bistro .site-header{padding-block:1.3rem}.bistro .brand{font-size:1.15rem}.bistro-hero{padding-top:.2rem}.bistro-stage{min-height:640px}.bistro-stage::before{background:linear-gradient(90deg,rgba(24,19,15,.94),rgba(24,19,15,.81))}.bistro-intro{width:100%;padding:2rem 1.4rem}.bistro h1{font-size:clamp(2.7rem,10.4vw,4.5rem)}.bistro .description{margin-top:1.4rem}.bistro .about{grid-template-columns:1fr;gap:1.7rem;padding-block:3.4rem}.bistro .about-copy{padding-top:0}.bistro .services{grid-template-columns:1fr;gap:1.8rem;padding-top:.5rem;padding-bottom:3.5rem}.bistro .service-list h3{font-size:1.7rem}.bistro .contact h2{font-size:2.8rem}
}
@media(max-width:760px){
  .site-header{flex-wrap:wrap}.brand{flex:1 1 9rem}.brand>span:last-child{min-width:0}
  .cta,.text-link{gap:.8rem}.care .cta,.bistro .cta{padding-inline:min(1.4rem,5vw)}
}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
@media(prefers-contrast:more){.picture{outline:1px solid currentColor}.content-note,.hero-figure figcaption,.demo-credits{color:var(--ink)}.bistro-stage::before{background:rgba(24,19,15,.95)}}
'''


# Kept intact for Classic. Saved HTML from every renderer is immutable in SQLite.
CSS = '''
:root{color-scheme:light;font-family:"Segoe UI",Arial,sans-serif;font-synthesis:none;--paper:#eeebe4;--ink:#272821;--accent:#737b55;--line:#ccc9bf}*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:35px}body{margin:0;background:var(--paper);color:var(--ink);font-size:15px;-webkit-font-smoothing:antialiased}a{color:inherit;text-decoration:none}a:focus-visible{outline:3px solid var(--accent);outline-offset:5px}h1,h2,h3,p,figure{margin:0}h1,h2{font-family:Georgia,"Times New Roman",serif;font-weight:400;letter-spacing:-.055em}h1{font-size:clamp(48px,6.2vw,92px);line-height:1.04;overflow-wrap:anywhere;text-wrap:balance}h2{font-size:clamp(36px,4.5vw,66px);line-height:1.08}em{font-weight:400;color:var(--accent)}.skip{position:absolute;left:12px;top:-100px;background:var(--paper);padding:15px;z-index:4}.skip:focus{top:35px}.demo-notice{display:flex;align-items:center;justify-content:center;gap:8px;padding:9px 18px;background:#242c28;color:#f5f4e9;font-size:10px;line-height:1.5;text-align:center;letter-spacing:.03em}.demo-dot{width:5px;height:5px;border-radius:50%;background:#c9d1ad;flex-shrink:0}.site-header{max-width:1600px;margin:auto;padding:25px 5%;display:flex;align-items:center;justify-content:space-between;gap:30px;border-bottom:1px solid var(--line)}.brand{display:flex;align-items:center;gap:12px;font-size:17px;font-weight:600;letter-spacing:-.035em;overflow-wrap:anywhere;min-width:0}.brand-mark{display:grid;place-items:center;font:italic 32px Georgia;flex-shrink:0}.site-header nav{display:flex;align-items:center;gap:34px;font-size:12px;flex-shrink:0}.nav-contact{border-bottom:1px solid currentColor;padding:8px 0;display:flex;gap:30px}.hero{max-width:1600px;margin:auto;display:grid;grid-template-columns:1fr 1fr;padding:50px 5% 0;column-gap:6%;align-items:center}.hero-copy{padding:30px 0 45px}.eyebrow{font-size:10px;letter-spacing:.17em;text-transform:uppercase;margin-bottom:30px;line-height:1.7}.description{font-size:15px;line-height:1.8;white-space:pre-wrap;max-width:460px;margin-top:30px;overflow-wrap:anywhere;color:#62645b}.cta{display:inline-flex;align-items:center;gap:45px;padding:16px 0;border-bottom:1px solid currentColor;margin-top:32px;font-size:13px;font-weight:600}.cta span{font-size:22px;font-weight:400}figure{position:relative;min-width:0}figure>img{display:block;width:100%;height:590px;object-fit:cover}.hero figcaption{font-size:9px;line-height:1.5;margin-top:10px;opacity:.65}.hero-bottom{grid-column:1/-1;border-top:1px solid var(--line);margin-top:35px;padding:20px 0;display:flex;justify-content:space-between;gap:25px;font-size:10px;letter-spacing:.04em}.hero-bottom>span:last-child{display:flex;gap:35px}.section{padding:85px 5%;max-width:1600px;margin:auto}.about{display:grid;grid-template-columns:1fr 1fr;gap:8%;border-top:1px solid var(--line)}.about-copy{padding-top:38px;max-width:500px}.about-copy>p{font-size:17px;line-height:1.9;white-space:pre-wrap;overflow-wrap:anywhere}.small-note{display:block;font-size:10px;line-height:1.7;margin-top:18px;opacity:.55}.text-link{display:inline-flex;gap:45px;font-size:12px;margin-top:30px;padding-bottom:8px;border-bottom:1px solid var(--line)}.services{padding-top:35px;padding-bottom:90px}.section-heading{display:flex;align-items:baseline;justify-content:space-between;gap:35px;margin-bottom:38px}.section-heading h2{font-size:clamp(30px,3vw,46px)}.service-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}.service-grid article{position:relative;border-top:1px solid var(--ink);padding:22px 28px 35px 0;min-height:150px;overflow-wrap:anywhere}.number{font-size:10px;opacity:.6;letter-spacing:.1em}.service-grid h3{font:400 27px/1.25 Georgia,serif;letter-spacing:-.03em;margin-top:25px}.service-arrow{position:absolute;right:0;top:20px;font-size:22px}.service-grid p{font-size:11px;line-height:1.7;margin-top:15px;opacity:.65}.placeholder{opacity:.65}.contact{display:grid;grid-template-columns:1.1fr 1fr;gap:10%;background:var(--ink);color:var(--paper)}.contact em{color:#bdc29b}.contact .eyebrow{opacity:.65}.contact-caption{font-size:11px;line-height:1.8;max-width:330px;margin-top:30px;opacity:.65}.contact dl{margin:25px 0 0}.contact dl>div{border-bottom:1px solid #ffffff30;padding:18px 0}.contact dt{font-size:10px;opacity:.6;margin-bottom:10px}.contact dd{font-size:19px;line-height:1.5;margin:0;overflow-wrap:anywhere}footer{max-width:1600px;margin:auto;padding:28px 5%;display:flex;justify-content:space-between;gap:20px;align-items:center;font-size:10px;border-top:1px solid var(--line)}footer .brand{font-size:15px}.demo-credits{padding:14px 5%;border-top:1px solid var(--line);text-align:center;font-size:9px;line-height:1.8;opacity:.6}.artwork{position:relative;min-height:590px;overflow:hidden;background:#d3cfbf;display:grid;place-items:center}.artwork i{position:absolute;width:60%;height:70%;border-radius:50% 50% 0 0;background:#a5ad8b;transform:rotate(-15deg);bottom:-7%;left:-15%}.artwork i:nth-child(2){left:35%;bottom:15%;width:40%;height:55%;background:#eeebe4;transform:rotate(15deg)}.artwork i:nth-child(3){left:60%;bottom:-20%;background:#788261}.artwork>span{z-index:1;align-self:start;margin-top:50px;font:italic 25px Georgia}
/* Care: generous geometry, a reassuring service layout. */
.care{--paper:#fbfcf8;--ink:#193b2e;--accent:#3e7253;--line:#d6dfd2}.care .brand-mark{font:36px Georgia;color:#567b3c}.care .hero{background:#e6eedf;margin:24px auto 0;border-radius:28px;max-width:calc(100% - 6%);padding:35px 3.5% 0;column-gap:5%;row-gap:0}.care h1{font-family:"Segoe UI",Arial,sans-serif;font-size:clamp(45px,5vw,76px);line-height:1.08;font-weight:550;letter-spacing:-.065em}.care .hero .eyebrow{display:inline-flex;border:1px solid #a8bda2;padding:7px 12px;border-radius:30px;letter-spacing:.08em;font-size:10px;margin-bottom:25px}.care .hero figure>img,.care .hero .artwork{height:530px;border-radius:48% 48% 18px 18px;object-position:50% 50%}.care .description{color:#50694c}.care .cta{background:var(--ink);color:var(--paper);border:0;border-radius:30px;padding:15px 23px;gap:25px}.care .hero-bottom{border-top-color:#c4d3bd;margin-top:25px}.care .about{border:0}.care .services{padding-top:10px}.care .service-grid article{padding:28px;background:#edf2e8;border:0;border-radius:16px;min-height:190px}.care .service-arrow{right:23px;top:24px}.care .service-grid h3{font:500 23px/1.3 "Segoe UI",Arial,sans-serif;letter-spacing:-.04em;margin-top:38px}.care .contact{border-radius:30px;max-width:calc(100% - 6%);margin-bottom:45px;background:#193b2e}.care .contact em{color:#bfda96}.care .artwork{background:#cfdebb}.care footer{border-top:0}
/* Bistro: a warm, typographic hospitality concept. */
.bistro{--paper:#f4ecdc;--ink:#5f201d;--accent:#9c523b;--line:#d6c4af}.bistro .brand{font-family:Georgia,serif;font-size:23px}.bistro .brand-mark{font:italic 33px Georgia}.bistro .site-header{padding-top:22px;padding-bottom:22px}.bistro .hero{grid-template-columns:1.05fr 1fr;padding-top:45px;column-gap:5%;row-gap:0;align-items:center}.bistro .hero-copy{padding:20px 0 45px}.bistro h1{font-size:clamp(52px,6.5vw,94px);line-height:1.02}.bistro .eyebrow{letter-spacing:.16em}.bistro figure>img,.bistro .artwork{height:590px;border-radius:48% 48% 3px 3px;object-position:52% center}.bistro .description{color:#88665a}.bistro .cta{border:1px solid var(--ink);border-radius:0;padding:15px 23px;gap:35px}.bistro .hero-bottom{font-size:10px;text-transform:uppercase}.bistro .about{padding-top:85px;padding-bottom:90px}.bistro .about h2{font-size:clamp(38px,4.5vw,68px)}.bistro .service-grid{gap:0;border:1px solid var(--line)}.bistro .service-grid article{border:0;border-right:1px solid var(--line);padding:28px;min-height:200px}.bistro .service-grid article:last-child{border-right:0}.bistro .service-grid h3{font-size:31px;margin-top:45px}.bistro .service-arrow{right:25px;top:25px}.bistro .contact{background:#5f201d}.bistro .contact em{color:#e8ba87}.bistro .artwork{background:#d9b48d}.bistro .artwork i{background:#783b2b}.bistro .artwork i:nth-child(2){background:#eee0bd}.bistro .artwork i:nth-child(3){background:#b47b4d}
@media(min-width:1700px){.hero{padding-top:65px}.hero-copy{padding-right:30px}}
@media(max-width:760px){.site-header{gap:18px;padding:20px 6%}.brand{font-size:15px}.brand-mark{font-size:27px}.site-header nav{gap:18px;font-size:11px}.site-header nav>a:not(.nav-contact){display:none}.nav-contact{gap:14px;white-space:nowrap}.hero,.bistro .hero{grid-template-columns:1fr;padding:35px 6% 0;gap:0}.hero-copy,.bistro .hero-copy{padding:5px 0 35px}.eyebrow{font-size:9px;margin-bottom:24px}h1,.bistro h1{font-size:clamp(45px,10.5vw,72px);line-height:1.07}h2{font-size:39px}.description{font-size:14px;margin-top:22px;line-height:1.8}.cta{margin-top:24px}.hero figure>img,.bistro figure>img,.hero .artwork,.bistro .artwork{height:410px;min-height:0}.hero figcaption{font-size:9px;margin-top:9px}.hero-bottom{font-size:9px;line-height:1.7;margin-top:25px;padding:18px 0}.hero-bottom>span:last-child{gap:15px}.hero-bottom>span:first-child{max-width:65%}.section{padding:55px 6%}.about{grid-template-columns:1fr;gap:0}.about-copy{padding-top:28px}.about-copy>p{font-size:15px}.section-heading{display:block;margin-bottom:26px}.section-heading .eyebrow{margin-bottom:18px}.section-heading h2{font-size:34px}.service-grid{grid-template-columns:1fr;gap:8px}.service-grid article{min-height:130px}.service-grid h3{font-size:27px;margin-top:20px}.contact{grid-template-columns:1fr;gap:5px}.contact-caption{font-size:11px}.contact dd{font-size:17px}.contact dl{margin-top:30px}footer{flex-wrap:wrap;padding:24px 6%;font-size:10px}footer .brand{flex-basis:100%;font-size:16px}.demo-credits{font-size:9px}.care .hero{padding:28px 5% 0;max-width:calc(100% - 8%);border-radius:22px;grid-template-columns:1fr}.care h1{font-size:clamp(43px,10vw,66px);line-height:1.08}.care .hero figure>img,.care .hero .artwork{height:380px}.care .hero-bottom{font-size:9px}.care .service-grid article{min-height:155px;padding:25px}.care .service-grid h3{margin-top:26px;font-size:24px}.care .contact{border-radius:22px;margin-bottom:25px;max-width:calc(100% - 8%);padding:40px 6%}.bistro .brand{font-size:18px}.bistro .about{padding-top:55px;padding-bottom:55px}.bistro .service-grid article{min-height:155px;border-right:0;border-bottom:1px solid var(--line)}.bistro .service-grid article:last-child{border:0}.bistro .service-grid h3{margin-top:25px;font-size:29px}}
@media(max-width:370px){.hero figure>img,.bistro figure>img{height:340px}.hero-bottom{gap:10px}.site-header{padding-left:5%;padding-right:5%}.brand{font-size:14px;gap:8px}.care h1{font-size:41px}}
.company-logo{display:block;width:48px;height:48px;object-fit:contain;flex-shrink:0}.hero img.custom-photo.crop-top{object-position:center top}.hero img.custom-photo.crop-center{object-position:center center}.hero img.custom-photo.crop-bottom{object-position:center bottom}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
'''
