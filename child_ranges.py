"""Wide OCR plausibility gates, never clinical reference intervals."""
from decimal import Decimal
import json,re
DEFAULTS={
 'GGT':('U/L',1,600),'ALB':('g/L',10,70),'AST':('U/L',2,800),'ALT':('U/L',1,800),
 'CA':('mmol/L',1.2,3.6),'GLU':('mmol/L',1.5,25),'ALP':('U/L',10,1400),
 'CK':('U/L',5,2000),'LDH':('U/L',50,1800),'P':('mmol/L',0.3,3.5),
 'CL':('mmol/L',70,140),'NA':('mmol/L',100,175),'K':('mmol/L',2,7.5),
 'UA':('μmol/L',20,950),'UREA':('mmol/L',0.4,35),'TBIL':('μmol/L',0,350),
 'TP':('g/L',20,110),'CRES':('μmol/L',5,500),'BUN':('mmol/L',0.4,35),
 'HCO3-':('mmol/L',None,None),'RBC':('10¹²/L',1,8),'HGB':('g/L',35,230),
 'WBC':('10⁹/L',0.2,55),'PLT':('10⁹/L',10,1000),'HCT':('%',10,70),
 'RDW-SD':('fL',20,95),'LYMP%':('%',0,100),'MXD%':('%',0,100),
 'NEUT%':('%',0,100),'EOS%':('%',0,30)}
ORIGIN={'HCO3-':'手填'}
def default_rules():
    return {k:[u,'' if a is None else str(a),'' if b is None else str(b)] for k,(u,a,b) in DEFAULTS.items()}

def validate(rules):
    if not isinstance(rules,dict) or set(rules)!=set(DEFAULTS):
        raise ValueError()
    for code,(unit,a,b) in rules.items():
        if not unit.strip() or len(unit)>25 or (a or b) and (
            not all(re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,8})?',s) for s in [a,b]) or Decimal(a)>Decimal(b)):
            raise ValueError(code)
    return rules

def read_settings(settings):
    if settings:
        try:
            rules=json.loads(settings.value('ocrLimits9',settings.value('ocrLimits8','')))
            if 'MONO%' in rules:
                rules.pop('MONO%')
                rules['MXD%']=default_rules()['MXD%']
            return validate(rules)
        except (TypeError,ValueError,AttributeError):
            pass
    return default_rules()

def in_band(cell,rules):
    raw=cell.get('value')
    if not isinstance(raw,str) or not re.fullmatch(r'[+]?\d+(?:\.\d+)?%?',raw):
        return False
    unit,low,high=rules[cell['code']]
    if not low or not high or (raw.endswith('%') and unit!='%'):
        return False
    if any(s.get('unit') and s['unit']!=unit for s in cell.get('sources',())):
        return False
    return Decimal(low)<=Decimal(raw.rstrip('%'))<=Decimal(high)

def needs_check(cell,rules):
    return bool(cell.get('review')) and not in_band(cell,rules)

