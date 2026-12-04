"""Bounded local raster uploads. Saved demos contain normalized data URLs only."""
import base64
import binascii
import io
import warnings
from functools import lru_cache

INPUT_LIMIT=5_000_000
LIMITS={'photo':(1600,350_000,'JPEG','image/jpeg'),'logo':(512,100_000,'PNG','image/png'),
        'gallery':(1280,80_000,'JPEG','image/jpeg')}


def decode_data(value,limit):
    if not isinstance(value,str) or len(value)>((limit+2)//3)*4+40:
        raise ValueError('Изображение превышает допустимый размер')
    prefix,sep,encoded=value.partition(',')
    if not sep or prefix not in ('data:image/jpeg;base64','data:image/png;base64','data:image/webp;base64'):
        raise ValueError('Поддерживаются только JPEG, PNG и WebP; SVG и ссылки не принимаются')
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):raise ValueError('Некорректные данные изображения') from None
    if not raw or len(raw)>limit:raise ValueError('Изображение превышает допустимый размер')
    return raw


def pillow():
    try:
        from PIL import Image,ImageOps
        return Image,ImageOps
    except ImportError:raise ValueError('Для обработки фото установите зависимости через setup.cmd') from None


def normalize_image(value,role):
    if not isinstance(role,str) or role not in LIMITS:raise ValueError('Выберите фото или логотип')
    raw=decode_data(value,INPUT_LIMIT)
    Image,ImageOps=pillow()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw),formats=['JPEG','PNG','WEBP']) as source:
                if source.width*source.height>20_000_000 or max(source.size)>10_000 or getattr(source,'n_frames',1)!=1:
                    raise ValueError('Нужно неподвижное изображение до 20 мегапикселей и 10 000 px по стороне')
                source.load()
                corrected=ImageOps.exif_transpose(source)
                image=corrected.convert('RGBA')
                side,maximum,format_,mime=LIMITS[role]
                image.thumbnail((side,side),Image.Resampling.LANCZOS)
                # New pixel buffer discards EXIF, ICC, PNG text and file names.
                clean=Image.new('RGBA',image.size,(255,255,255,0));clean.paste(image)
                if role!='logo':
                    background=Image.new('RGB',clean.size,'white');background.paste(clean,mask=clean.getchannel('A'));clean=background
                while True:
                    output=io.BytesIO()
                    clean.save(output,format=format_,**({'quality':85,'optimize':True} if role!='logo' else {'optimize':True}))
                    data=output.getvalue()
                    if len(data)<=maximum:break
                    clean=clean.resize((max(1,int(clean.width*.8)),max(1,int(clean.height*.8))),Image.Resampling.LANCZOS)
                data_url='data:'+mime+';base64,'+base64.b64encode(data).decode('ascii')
                return {'data_url':data_url,'width':clean.width,'height':clean.height,'bytes':len(data)}
    except (ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise ValueError('Проверьте изображение: JPEG/PNG/WebP, без анимации, до 20 мегапикселей и 10 000 px по стороне') from None
    except (OSError,SyntaxError):raise ValueError('Изображение повреждено или формат не поддерживается') from None


@lru_cache(maxsize=32)
def validate_image(value,role):
    if not value:return ''
    side,maximum,format_,mime=LIMITS[role]
    if not isinstance(value,str) or not value.startswith('data:'+mime+';base64,'):
        raise ValueError('Сначала загрузите изображение через редактор демо')
    raw=decode_data(value,maximum);Image,_=pillow()
    try:
        with Image.open(io.BytesIO(raw),formats=[format_]) as checked:checked.verify()
        with Image.open(io.BytesIO(raw),formats=[format_]) as image:
            if max(image.size)>side or image.width*image.height>side*side or getattr(image,'n_frames',1)!=1:
                raise ValueError('Сначала обработайте изображение через редактор демо')
            if image.getexif() or any(k in image.info for k in ('exif','icc_profile','comment','XML:com.adobe.xmp')) or getattr(image,'text',{}):
                raise ValueError('Сначала загрузите изображение через редактор для удаления метаданных')
            image.load()
    except (OSError,SyntaxError):raise ValueError('Изображение повреждено') from None
    return value
