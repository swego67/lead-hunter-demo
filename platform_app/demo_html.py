"""Inert HTML/CSS subset for reviewed, manually pasted site layouts.

No claim to preserve arbitrary websites. No script, remote resource or form is
ever executed here; the final document is additionally served under sandbox CSP.
"""
import html
import re
import math
from html.parser import HTMLParser

import tinycss2

HTML_LIMIT=160_000
CSS_LIMIT=70_000
TAGS=set('main section article aside header footer nav div span h1 h2 h3 h4 h5 h6 p strong em b i u s small br hr ul ol li dl dt dd blockquote figure figcaption a button table thead tbody tfoot tr th td details summary img pre code time address'.split())
VOID={'br','hr','img'}
DROP=set('script iframe frame frameset object embed svg math canvas audio video source track form input textarea select option link meta base title noscript xmp plaintext template foreignobject'.split())
PROPERTIES=set('color background background-color background-image background-size background-position background-repeat background-clip background-origin display position inset top left right bottom z-index width height min-width max-width min-height max-height margin margin-top margin-bottom margin-left margin-right margin-inline margin-block padding padding-top padding-bottom padding-left padding-right padding-inline padding-block box-sizing border border-width border-color border-style border-top border-bottom border-left border-right border-radius border-top-left-radius border-top-right-radius border-bottom-left-radius border-bottom-right-radius outline outline-offset box-shadow text-shadow opacity overflow overflow-x overflow-y overflow-wrap word-break white-space font font-family font-size font-weight font-style font-variant line-height letter-spacing word-spacing text-align text-transform text-decoration text-underline-offset text-indent vertical-align list-style list-style-type object-fit object-position aspect-ratio content cursor pointer-events user-select flex flex-direction flex-wrap flex-grow flex-shrink flex-basis align-items align-self align-content justify-content justify-items justify-self gap row-gap column-gap order grid grid-template grid-template-columns grid-template-rows grid-auto-columns grid-auto-rows grid-auto-flow grid-column grid-row grid-column-start grid-column-end grid-row-start grid-row-end place-items place-content transform transform-origin transform-style perspective perspective-origin backface-visibility translate rotate scale filter backdrop-filter mix-blend-mode isolation clip-path visibility transition transition-property transition-duration transition-timing-function transition-delay animation animation-name animation-duration animation-timing-function animation-delay animation-iteration-count animation-direction animation-fill-mode animation-play-state will-change scroll-behavior scroll-margin-top'.split())
FUNCTIONS=set('rgb rgba hsl hsla hwb lab lch oklab oklch color color-mix light-dark linear-gradient radial-gradient conic-gradient repeating-linear-gradient repeating-radial-gradient calc min max clamp var translate translatex translatey translatez translate3d rotate rotatex rotatey rotatez rotate3d scale scalex scaley scalez scale3d skew skewx skewy matrix matrix3d perspective blur brightness contrast grayscale hue-rotate invert opacity saturate sepia drop-shadow cubic-bezier steps circle ellipse inset polygon'.split())


def nesting(value):
    # Conservative preflight before recursive token parsing, including quoted text.
    depth=0
    for char in value:
        if char in '([{':
            depth+=1
            if depth>32:raise ValueError('Слишком глубокая вложенность CSS')
        elif char in ')]}':depth=max(0,depth-1)


def safe_tokens(tokens,depth=0):
    if depth>32:return False
    for token in tokens:
        if token.type in ('url','bad-url','error','at-keyword'):return False
        if token.type in ('number','dimension','percentage') and (not math.isfinite(token.value) or abs(token.value)>10000):return False
        if token.type=='function':
            if token.lower_name not in FUNCTIONS or not safe_tokens(token.arguments,depth+1):return False
            if token.lower_name=='blur' and any(t.type not in ('whitespace','dimension','number') or t.type!='whitespace' and abs(t.value)>24 for t in token.arguments):return False
            if token.lower_name.startswith('scale') and any(t.type=='number' and abs(t.value)>4 for t in token.arguments):return False
        elif hasattr(token,'content') and not safe_tokens(token.content,depth+1):return False
    return True


def declarations(tokens,counter):
    output=[]
    for item in tinycss2.parse_blocks_contents(tokens,skip_comments=True,skip_whitespace=True):
        if item.type!='declaration':continue
        counter[0]+=1
        if counter[0]>2048:raise ValueError('В HTML слишком много правил оформления')
        if item.lower_name not in PROPERTIES and not re.fullmatch(r'--[a-z][a-z0-9-]{0,47}',item.name):continue
        if not safe_tokens(item.value):continue
        if 'shadow' in item.lower_name and any(t.type in ('number','dimension') and abs(t.value)>80 for t in item.value):continue
        value=tinycss2.serialize(item.value)
        if len(value)>2500:continue
        output.append(item.name+':'+value+('!important' if item.important else '')+';')
    return ''.join(output)


def clean_css(value):
    if len(value)>CSS_LIMIT:raise ValueError('CSS превышает 70 000 символов')
    nesting(value);counter=[0];rules=[0]
    def walk(items,depth=0,keyframes=False):
        if depth>6:raise ValueError('Слишком много вложенных CSS-блоков')
        out=[]
        for item in items:
            rules[0]+=1
            if rules[0]>400:raise ValueError('В HTML слишком много CSS-блоков')
            if item.type=='qualified-rule':
                selector=tinycss2.serialize(item.prelude).strip()
                if not selector or len(selector)>500 or not safe_tokens(item.prelude):continue
                if keyframes and not re.fullmatch(r'(?:from|to|\d{1,3}(?:\.\d+)?%)(?:\s*,\s*(?:from|to|\d{1,3}(?:\.\d+)?%))*',selector):continue
                content=declarations(item.content,counter)
                if content:out.append(selector+'{'+content+'}')
            elif item.type=='at-rule' and item.content is not None:
                name=item.lower_at_keyword
                prelude=tinycss2.serialize(item.prelude).strip()
                if len(prelude)>300 or not safe_tokens(item.prelude):continue
                if name=='media' or name in ('keyframes','-webkit-keyframes') and re.fullmatch('[a-zA-Z_][a-zA-Z0-9_-]{0,60}',prelude):
                    content=walk(tinycss2.parse_blocks_contents(item.content,skip_comments=True,skip_whitespace=True),depth+1,name!='media')
                    if content:out.append('@'+name+' '+prelude+'{'+content+'}')
        return ''.join(out)
    result=walk(tinycss2.parse_stylesheet(value,skip_comments=True,skip_whitespace=True))
    # Style is a raw-text HTML element: never allow a literal closing tag to form.
    return result.replace('<',r'\3c ')


class InertHTML(HTMLParser):
    def __init__(self,photos=None,logo=None,transform_text=None):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.styles=[];self.stack=[];self.dropped=[];self.in_style=False
        self.style_text=[];self.nodes=0;self.visible=0;self.removed=0
        self.photos=photos;self.logo=logo;self.transform_text=transform_text

    def handle_starttag(self,tag,attrs):
        self.nodes+=1
        if self.nodes>2000:raise ValueError('HTML превышает лимит 2000 элементов')
        if self.dropped:
            if tag not in ('input','link','meta','base','embed','source','track','frame'):self.dropped.append(tag)
            return
        if tag in DROP:
            self.removed+=1
            if tag not in ('input','link','meta','base','embed','source','track','frame'):self.dropped.append(tag)
            return
        if tag=='style':self.in_style=True;self.style_text=[];return
        if tag not in TAGS:return
        if len(self.stack)>64:raise ValueError('Слишком глубокая вложенность HTML')
        clean={};attrs=dict(attrs)
        for name,value in attrs.items():
            if value is None or len(value)>4000:continue
            if name in ('id','class') and re.fullmatch('[a-zA-Z0-9_ -]{1,240}',value):clean[name]=value
            elif name in ('title','aria-label','alt') and len(value)<=300:clean[name]=self.transform_text(value) if self.transform_text else value
            elif name=='role' and value in ('img','navigation','banner','main','contentinfo','presentation'):clean[name]=value
            elif name=='style':
                nesting(value);decl=declarations(tinycss2.parse_component_value_list(value),[0])
                if decl:clean[name]=decl
            elif name=='href' and tag=='a' and re.fullmatch('#[a-zA-Z][a-zA-Z0-9_-]{0,100}',value):clean[name]=value
            elif name in ('colspan','rowspan') and tag in ('th','td') and re.fullmatch('[1-9][0-9]?',value):clean[name]=value
        if tag=='button':clean['type']='button'
        if tag=='img':
            marker=attrs.get('data-lh-photo','')
            if not re.fullmatch(r'[0-9]|1[01]',marker) and attrs.get('data-lh-logo')!='true':self.removed+=1;return
            if self.photos is None:
                clean['data-lh-photo']=marker if marker else '0'
                if attrs.get('data-lh-logo')=='true':clean.pop('data-lh-photo',None);clean['data-lh-logo']='true'
            else:
                src=self.logo if attrs.get('data-lh-logo')=='true' else self.photos[int(marker)] if marker and int(marker)<len(self.photos) else ''
                if not src:self.parts.append('<span class="lh-photo-placeholder">Фото автора не добавлено</span>');return
                clean['src']=src
            clean['alt']=clean.get('alt','Фото автора макета')
        attrs_text=''.join(' '+name+'="'+html.escape(value,quote=True)+'"' for name,value in clean.items())
        self.parts.append('<'+tag+attrs_text+'>')
        if tag not in VOID:self.stack.append(tag)

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)

    def handle_endtag(self,tag):
        if self.dropped:
            if tag in self.dropped:
                at=len(self.dropped)-1-self.dropped[::-1].index(tag);del self.dropped[at:]
            return
        if tag=='style' and self.in_style:
            self.styles.append(clean_css(''.join(self.style_text)));self.in_style=False;self.style_text=[];return
        if tag in self.stack:
            index=len(self.stack)-1-self.stack[::-1].index(tag)
            for opened in reversed(self.stack[index:]):self.parts.append('</'+opened+'>')
            del self.stack[index:]

    def handle_data(self,data):
        if self.dropped:return
        if self.in_style:self.style_text.append(data);return
        if self.transform_text:data=self.transform_text(data)
        self.visible+=len(data.strip())
        self.parts.append(html.escape(data,quote=False))


def sanitize_html(value,*,photos=None,logo='',transform_text=None):
    if not isinstance(value,str) or not value.strip() or len(value)>HTML_LIMIT:raise ValueError('Добавьте HTML до 160 000 символов')
    parser=InertHTML(photos,logo,transform_text)
    try:parser.feed(value);parser.close()
    except (RecursionError,AssertionError) as exc:raise ValueError('Слишком сложный или повреждённый HTML') from exc
    if parser.visible<3:raise ValueError('В HTML не найдено видимого текстового содержания')
    for tag in reversed(parser.stack):parser.parts.append('</'+tag+'>')
    styles=''.join(parser.styles)
    if len(styles)>CSS_LIMIT:raise ValueError('Суммарный CSS превышает лимит')
    result=('<style>'+styles+'</style>' if styles else '')+''.join(parser.parts)
    if len(result)>HTML_LIMIT and photos is None:raise ValueError('Очищенный HTML превышает лимит')
    return {'html':result,'removed_elements':parser.removed,'policy':'inert-html-v1'}


def render_custom(company,config):
    gallery=config.get('gallery',[])
    photos=[item['data'] for item in gallery] or ([config.get('photo_data')] if config.get('photo_data') else [])
    cleaned=sanitize_html(config['custom_html'],photos=photos,logo=config.get('logo_data',''))['html']
    name=html.escape(company.get('name','Демо'))
    language=config.get('language','ru')
    return f'''<!doctype html><html lang="{language}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-src 'none'; object-src 'none'"><title>Демонстрация · {name}</title><style>*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,sans-serif}}img{{max-width:100%;height:auto}}@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important;scroll-behavior:auto!important}}}}</style></head><body>{cleaned}<footer style="padding:16px;background:#102e29;color:white;font:13px system-ui">DEMO · Lead Hunter · Неофициальный макет. Отправка заявок и оплата не подключены.</footer></body></html>'''
