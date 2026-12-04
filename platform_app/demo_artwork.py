"""Original, static industry illustrations. No user SVG or external resources."""


def industry_artwork(family):
    """Keep every composition self-contained, recolourable and non-interactive."""
    if family == 'beauty':
        shapes = ''.join(f'<path d="M {130+i*13} 440 V 230 A {170-i*13} {170-i*13} 0 0 1 {470-i*13} 230 V 440"/>' for i in range(10))
        shapes += '<ellipse class="art-solid" cx="300" cy="472" rx="190" ry="14"/>'
    elif family == 'food':
        shapes = '<path class="art-wash" d="M145 205 H420 V340 A137 137 0 0 1 145 340 Z"/><path d="M420 230 H450 A55 55 0 0 1 450 340 H420"/>'
        shapes += ''.join(f'<path d="M{225+i*65} 170 C{185+i*65} 132 {265+i*65} 105 {225+i*65} 65"/>' for i in range(3))
        shapes += '<path d="M100 475 H480"/><ellipse cx="290" cy="470" rx="180" ry="22"/>'
    elif family == 'auto':
        shapes = ''.join(f'<circle cx="300" cy="300" r="{r}"/>' for r in (92,109,169,188,207))
        shapes += ''.join(f'<path d="M300 104 V188 M284 104 H316" transform="rotate({i*45} 300 300)"/>' for i in range(8))
        shapes += '<circle class="art-solid" cx="300" cy="300" r="18"/>'
    elif family == 'health':
        shapes = '<path class="art-wash" d="M255 105 Q245 105 245 125 V245 H125 Q105 245 105 265 V335 Q105 355 125 355 H245 V475 Q245 495 265 495 H335 Q355 495 355 475 V355 H475 Q495 355 495 335 V265 Q495 245 475 245 H355 V125 Q355 105 335 105 Z"/>'
        shapes += ''.join(f'<circle cx="300" cy="300" r="{r}" opacity=".35"/>' for r in (225,245,265))
    elif family == 'services':
        shapes = ''.join(f'<rect x="{100+x*140}" y="{100+y*140}" width="120" height="120" rx="{60 if (x+y)%2 else 8}" class="{"art-wash" if (x+y)%2 else "art-line"}"/>' for x in range(3) for y in range(3))
    elif family == 'fitness':
        shapes = ''.join(f'<path d="M{-100+i*36} 500 L{170+i*36} 100 H{260+i*36} L{-10+i*36} 500 Z"/>' for i in range(10))
        shapes += '<circle class="art-solid" cx="440" cy="410" r="52"/>'
    elif family == 'lounge':
        shapes = ''.join(f'<ellipse cx="300" cy="300" rx="{70+i*23}" ry="{48+i*19}" transform="rotate(-25 300 300)"/>' for i in range(9))
        shapes += '<circle class="art-solid" cx="300" cy="300" r="35"/>'
    elif family == 'kids':
        shapes = '<rect class="art-wash" x="95" y="280" width="180" height="180" rx="25" transform="rotate(-12 185 370)"/><circle class="art-solid" cx="390" cy="365" r="103"/><path d="M155 230 L270 65 L350 230 Z"/>'
        shapes += '<path d="M385 125 V205 M345 165 H425"/><circle cx="120" cy="160" r="18"/>'
    elif family == 'hotel':
        shapes = ''.join(f'<path d="M{115+i*30} 495 V260 A{185-i*30} {185-i*30} 0 0 1 {485-i*30} 260 V495"/>' for i in range(6))
        shapes += '<path d="M70 495 H530 M115 450 H485 M145 410 H455"/><circle class="art-solid" cx="300" cy="260" r="30"/>'
    elif family == 'flowers':
        shapes = ''.join(f'<ellipse class="art-wash" cx="300" cy="205" rx="65" ry="130" transform="rotate({i*60} 300 300)"/>' for i in range(6))
        shapes += '<circle class="art-solid" cx="300" cy="300" r="38"/>'
    else:
        raise ValueError('Неизвестное направление декоративной графики')
    return ('<svg viewBox="0 0 600 600" aria-hidden="true" focusable="false">'
            '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            + shapes + '</g></svg>')
