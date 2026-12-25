"""Local-only parsers. No fetching, Django ORM, model calls or scheme inference."""
import csv
import io
import os
import re
import statistics
import unicodedata
import zipfile
from pathlib import Path

VERSION='aashraya-document-v1.1'

class ExtractionError(Exception):
    def __init__(self,code):self.code=code;super().__init__(code)

def clean(text):
    text=unicodedata.normalize('NFC',text.replace('\r\n','\n').replace('\r','\n'))
    # Keep Devanagari joiners, digits, punctuation and meaningful line boundaries intact.
    return ''.join(c for c in text if c not in ('\x00','\ufeff') and (c in '\n\t' or unicodedata.category(c)!='Cc')).strip()

def block(text,kind='paragraph',method='native',**extra):
    return {'text':text,'kind':kind,'method':method,**extra}

def sniff(path):
    with open(path,'rb') as f:head=f.read(512)
    if head.startswith(b'%PDF-'):return 'pdf'
    if head.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff',b'II*\x00',b'MM\x00*')) or (head[:4]==b'RIFF' and head[8:12]==b'WEBP'):return 'image'
    if head.startswith(b'PK'):
        with zipfile.ZipFile(path) as z:
            info=z.infolist()
            if len(info)>3000 or sum(i.file_size for i in info)>100*1024*1024 or any(i.file_size>25*1024*1024 or i.file_size/max(i.compress_size,1)>1000 or i.filename.startswith(('/','\\')) or '..' in Path(i.filename).parts for i in info):
                raise ExtractionError('ZIP_LIMIT')
            names=z.namelist()
            if any('vbaProject' in n for n in names):raise ExtractionError('MACROS_UNSUPPORTED')
            if 'word/document.xml' in names:return 'docx'
            if 'xl/workbook.xml' in names:raise ExtractionError('UNSUPPORTED_SPREADSHEET')
        raise ExtractionError('UNSUPPORTED_ARCHIVE')
    if head.startswith(b'\xd0\xcf\x11\xe0'):raise ExtractionError('LEGACY_DOC_REQUIRES_CONVERSION')
    if re.search(br'<(?:!doctype\s+html|html|head|body)\b',head,re.I):raise ExtractionError('CONTENT_TYPE_MISMATCH')
    raise ExtractionError('UNSUPPORTED_FORMAT')

def check_ocr():
    import pytesseract
    if os.environ.get('TESSERACT_CMD'):pytesseract.pytesseract.tesseract_cmd=os.environ['TESSERACT_CMD']
    try:languages=pytesseract.get_languages(config='')
    except Exception:raise ExtractionError('OCR_ENGINE_MISSING')
    if not {'nep','eng'}<=set(languages):raise ExtractionError('OCR_LANG_MISSING')
    return languages

def ocr(image,page,bbox=None,rotation_fallback=True):
    import pytesseract
    from PIL import ImageOps
    check_ocr()
    if image.width*image.height>25_000_000:raise ExtractionError('PIXEL_LIMIT')
    # Rotation follows reliable orientation detection only; no invented corrections.
    warnings=['OCR_REVIEW_REQUIRED','TABLE_LAYOUT_UNVERIFIED']
    try:
        orientation=pytesseract.image_to_osd(image,output_type=pytesseract.Output.DICT,timeout=20)
        if orientation.get('orientation_conf',0)>=8 and orientation.get('rotate'):
            image=image.rotate(-orientation['rotate'],expand=True)
            warnings.append('ROTATION_CORRECTED')
    except Exception:pass
    image=ImageOps.autocontrast(ImageOps.grayscale(image))
    try:data=pytesseract.image_to_data(image,lang='nep+eng',config='--psm 3',output_type=pytesseract.Output.DICT,timeout=90)
    except RuntimeError:raise ExtractionError('OCR_TIMEOUT')
    lines={}
    for i,text in enumerate(data['text']):
        if not text.strip():continue
        key=(data['block_num'][i],data['par_num'][i],data['line_num'][i])
        lines.setdefault(key,[]).append((i,text))
    results=[]
    for tokens in lines.values():
        ids=[i for i,t in tokens];confs=[float(data['conf'][i]) for i in ids if float(data['conf'][i])>=0]
        x=min(data['left'][i] for i in ids);y=min(data['top'][i] for i in ids)
        right=max(data['left'][i]+data['width'][i] for i in ids);bottom=max(data['top'][i]+data['height'][i] for i in ids)
        results.append(block(' '.join(t for i,t in tokens),method='ocr',page_number=page,bbox=[x,y,right,bottom],coordinate_space='image_pixels',confidence=statistics.mean(confs) if confs else None,warnings=warnings,locator='OCR line; image region '+str(bbox or 'full page')))
    if not results and rotation_fallback:
        candidates=[]
        for angle in (90,180,270):
            rotated=image.rotate(angle,expand=True)
            try:
                candidate,candidate_flags=ocr(rotated,page,bbox,rotation_fallback=False)
                score=sum(len(b['text'].split())*(b.get('confidence') or 0) for b in candidate)
                candidates.append((score,candidate,candidate_flags,angle))
            except ExtractionError:pass
            finally:rotated.close()
        if candidates:
            _,results,warnings,angle=max(candidates,key=lambda item:item[0])
            warnings=sorted(set(warnings+['ROTATION_CANDIDATE_REVIEW']))
            for item in results:
                item['warnings']=warnings
                item['locator']+='; candidate rotation '+str(angle)+' degrees counterclockwise'
    if not results:raise ExtractionError('OCR_NO_TEXT')
    return results,warnings

def image_extract(path):
    from PIL import Image,ImageSequence
    Image.MAX_IMAGE_PIXELS=25_000_000
    blocks=[];warnings=[];pages=0
    with Image.open(path) as original:
        for frame in ImageSequence.Iterator(original):
            pages+=1
            if pages>200:raise ExtractionError('PAGE_LIMIT')
            result,flags=ocr(frame.copy(),pages);blocks.extend(result);warnings.extend(flags)
    return {'blocks':blocks,'warnings':sorted(set(warnings)),'page_count':pages}

def useful_native(text):
    meaningful=sum(c.isalpha() for c in text)
    broken=sum(c=='\ufffd' or 0xE000<=ord(c)<=0xF8FF for c in text)
    return meaningful>=20 and broken/max(len(text),1)<.01

def pdf_extract(path):
    import pdfplumber
    import pypdfium2 as pdfium
    blocks=[];warnings=[]
    try:pdf=pdfium.PdfDocument(path)
    except Exception as exc:raise ExtractionError('ENCRYPTED_OR_INVALID_PDF') from exc
    try:
        if len(pdf)>200:raise ExtractionError('PAGE_LIMIT')
        with pdfplumber.open(path) as native:
            for page_index,p in enumerate(native.pages):
                number=page_index+1
                try:
                    words=p.extract_words();text=' '.join(w['text'] for w in words)
                    good=useful_native(text) or bool(text.strip() and not p.images and '\ufffd' not in text)
                    tables=p.find_tables() if good else []
                    table_boxes=[t.bbox for t in tables]
                    native_lines=[]
                    if good:
                        for word in words:
                            if any(box[0]<=word['x0']<=box[2] and box[1]<=word['top']<=box[3] for box in table_boxes):continue
                            if not native_lines or abs(native_lines[-1][0]['top']-word['top'])>3:native_lines.append([])
                            native_lines[-1].append(word)
                        page_blocks=[]
                        for line in native_lines:
                            box=[min(w['x0'] for w in line),min(w['top'] for w in line),max(w['x1'] for w in line),max(w['bottom'] for w in line)]
                            page_blocks.append(block(' '.join(w['text'] for w in line),page_number=number,bbox=box,coordinate_space='pdf_points'))
                        for table in tables:
                            cells=table.extract()
                            value='\n'.join(' | '.join((cell or '').replace('|','\\|') for cell in row) for row in cells)
                            page_blocks.append(block(value,kind='table',page_number=number,bbox=list(table.bbox),coordinate_space='pdf_points',table=cells))
                        page_blocks.sort(key=lambda b:(b['bbox'][1],b['bbox'][0]))
                        blocks.extend(page_blocks)
                    regions=[]
                    if not good:regions=[None]
                    else:
                        for image in p.images:
                            box=[image['x0'],image['top'],image['x1'],image['bottom']]
                            area=(box[2]-box[0])*(box[3]-box[1])
                            overlapping=[w for w in words if box[0]<=w['x0']<=box[2] and box[1]<=w['top']<=box[3]]
                            # Large image regions with no usable text layer need OCR, even on native-text pages.
                            if area>p.width*p.height*.04 and not useful_native(' '.join(w['text'] for w in overlapping)):regions.append(box)
                    if regions:
                        render_page=pdf[page_index]
                        scale=min(300/72,(25_000_000/(p.width*p.height))**.5)
                        bitmap=render_page.render(scale=scale);image=bitmap.to_pil()
                        try:
                            for box in regions:
                                crop=image if box is None else image.crop(tuple(round(v*scale) for v in box))
                                result,flags=ocr(crop,number,box);blocks.extend(result);warnings.extend(flags)
                            if good:warnings.append('MIXED_REGION_ORDER_REVIEW')
                        finally:image.close();bitmap.close();render_page.close()
                    if not good and not regions:warnings.append('NO_READABLE_TEXT')
                except ExtractionError as exc:
                    warnings.append(f'PAGE_{number}:{exc.code}')
                except Exception:
                    warnings.append(f'PAGE_{number}:PARSE_FAILURE')
        return {'blocks':blocks,'warnings':sorted(set(warnings)),'page_count':len(pdf)}
    finally:pdf.close()

def docx_extract(path):
    from docx import Document
    from docx.text.paragraph import Paragraph
    from docx.table import Table
    from PIL import Image
    document=Document(path);blocks=[];warnings=['DOCX_COMPLEX_LAYOUT_REVIEW'];image_ids=set()
    def paragraphs_tables(parent):
        for node in parent:
            if node.tag.endswith('}p'):
                paragraph=Paragraph(node,document)
                if paragraph.text.strip():blocks.append(block(paragraph.text,method='docx'))
                for blip in node.xpath('.//a:blip'):
                    rel=blip.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')
                    if not rel or rel in image_ids:continue
                    image_ids.add(rel)
                    try:
                        data=document.part.related_parts[rel].blob
                        with Image.open(io.BytesIO(data)) as image:
                            if image.width*image.height<10_000:continue
                            result,flags=ocr(image.copy(),1);blocks.extend(result);warnings.extend(flags)
                    except ExtractionError as exc:warnings.append(exc.code)
                    except Exception:warnings.append('DOCX_IMAGE_UNSUPPORTED')
            elif node.tag.endswith('}tbl'):
                table=Table(node,document);rows=[[cell.text for cell in row.cells] for row in table.rows]
                blocks.append(block('\n'.join(' | '.join(cell.replace('|','\\|') for cell in row) for row in rows),kind='table',method='docx',table=rows))
    for section in document.sections:
        paragraphs_tables(section.header._element)
    paragraphs_tables(document.element.body)
    for section in document.sections:paragraphs_tables(section.footer._element)
    return {'blocks':blocks,'warnings':sorted(set(warnings)),'page_count':None}

def extract(path):
    kind=sniff(path)
    result={'pdf':pdf_extract,'image':image_extract,'docx':docx_extract}[kind](path)
    result['format']=kind;result['extractor_version']=VERSION
    return result
