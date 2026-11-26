from pathlib import Path
from lxml import etree
import zipfile,hashlib,json
ref=Path('/Users/mohit/Downloads/Mini Project Report Template.docx')
with zipfile.ZipFile(ref) as z:
 inventory=[{'path':n,'size':len(z.read(n)),'sha256':hashlib.sha256(z.read(n)).hexdigest(),'classification':'editable' if n in ['word/document.xml','word/settings.xml','word/_rels/document.xml.rels','word/footer2.xml'] else 'preserve-only'} for n in z.namelist()]
 Path('tmp/report/package-inventory.json').write_text(json.dumps(inventory,indent=2))
 xml=etree.fromstring(z.read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
 print('controls',len(xml.xpath('//w:sdt',namespaces=ns)),'textboxes',len(xml.xpath('//w:txbxContent',namespaces=ns)),'fields',xml.xpath('//w:instrText/text()',namespaces=ns))
print('SHA256',hashlib.sha256(ref.read_bytes()).hexdigest())
