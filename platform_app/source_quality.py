"""Availability of explicit fields, never a verdict about the business."""
from .contacts import contact_methods

FIELDS=('address','country','coordinates','phone','website','social','messenger','email','opening_hours')
SOCIAL={'vk','instagram','ok','facebook','youtube','tiktok'}
MESSENGERS={'max','telegram','whatsapp','viber'}


def summarize(companies):
    counts={field:0 for field in FIELDS};total=0;reachable=0;demo=0
    for company in companies:
        total+=1;demo+=bool(company.get('is_demo'))
        kinds={item['kind'] for item in contact_methods(company)}
        data=company.get('parser_data') or {}
        present={'address':bool(company.get('address')),'country':bool(company.get('country')),
                 'coordinates':bool(company.get('coordinates')),'phone':'phone' in kinds,
                 'website':'website' in kinds,'social':bool(kinds&SOCIAL),
                 'messenger':bool(kinds&MESSENGERS),'email':'email' in kinds,
                 'opening_hours':bool(data.get('opening_hours'))}
        for key,yes in present.items():counts[key]+=bool(yes)
        reachable+=bool(kinds-{'website'})
    return {'total':total,'with_contact':reachable,'demo':demo,'fields':counts}
