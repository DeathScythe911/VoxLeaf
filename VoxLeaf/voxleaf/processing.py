"""Document extraction with chapter-aware, paragraph-boundary segmentation."""
import io
import os
import posixpath
import re
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException
from urllib.parse import unquote, urlsplit
import pymupdf as fitz
from bs4 import BeautifulSoup
from docx import Document

MAX_UNCOMPRESSED_ZIP = 85 * 1024 * 1024
MAX_SINGLE_ENTRY = 14 * 1024 * 1024
MAX_TEXT_CHARS = 10_000_000
MAX_SEGMENT_CHARS = 950


@dataclass
class Chapter:
    title: str
    paragraphs: list[str]


@dataclass
class Extracted:
    title: str
    author: str
    language: str
    chapters: list[Chapter]
    needs_ocr: bool = False
    description: str = ""


def clean_text(s: str) -> str:
    s = s.replace('\u00ad', '').replace('\u200b', '').replace('\xa0', ' ')
    s = re.sub(r'[\t\f\v ]+', ' ', s)
    s = re.sub(r'\r\n?', '\n', s)
    s = re.sub(r' *\n *', '\n', s)
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()


def split_plain(text: str, title: str) -> list[Chapter]:
    text = clean_text(text)
    sections = re.split(r'(?im)(?=^(?:chapter|part|section)\s+(?:[0-9]+|[ivxlcdm]+)\b[^\n]*$)', text)
    chapters = []
    for section in sections:
        section = section.strip()
        if not section: continue
        lines = section.splitlines()
        heading = lines[0].strip() if re.match(r'(?i)^(?:chapter|part|section)\s+(?:\d+|[ivxlcdm]+)\b', lines[0].strip()) else None
        body = '\n'.join(lines[1:]) if heading else section
        paragraphs = [clean_text(p) for p in re.split(r'\n\s*\n', body) if clean_text(p)]
        if not paragraphs and heading: paragraphs = [heading]
        if paragraphs:
            chapters.append(Chapter(heading or (title if not chapters else f'Section {len(chapters)+1}'), paragraphs))
    if not chapters and text: chapters.append(Chapter(title, [text]))
    return chapters


def detect_language(text: str, provided: str = '') -> str:
    if provided and re.fullmatch(r'[a-z]{2}(?:-[A-Za-z]{2,4})?', provided):
        return provided.lower()
    sample = text[:5000].lower()
    if re.search(r'[\u4e00-\u9fff]', sample): return 'zh-CN'
    if re.search(r'[\u3040-\u30ff]', sample): return 'ja'
    if re.search(r'[\u0400-\u04ff]', sample): return 'ru'
    if re.search(r'[\u0600-\u06ff]', sample): return 'ar'
    if re.search(r'[\u0900-\u097f]', sample): return 'hi'
    if re.search(r'[\uac00-\ud7af]', sample): return 'ko'
    words = set(re.findall(r"[a-záéíóúüñàèêçãõ]+", sample))
    indicators = {
        'es': {'el','los','las','una','pero','que','para','con','del','como','más'},
        'fr': {'le','les','des','est','avec','pour','dans','une','mais','pas'},
        'pt': {'com','uma','que','não','para','dos','das','pelo','mais','está'},
        'de': {'der','die','das','und','mit','nicht','ist','ein','aber','auf'},
        'en': {'the','and','with','that','this','from','have','for','was','you'},
    }
    return max(indicators, key=lambda lang: len(words & indicators[lang])) if words else 'en'


def zip_safety_check(z):
    members = z.infolist()
    if len(members) > 3500: raise ValueError('Archive has too many entries.')
    if sum(m.file_size for m in members) > MAX_UNCOMPRESSED_ZIP:
        raise ValueError('Archive is too large after unpacking.')
    if any(m.file_size > MAX_SINGLE_ENTRY for m in members):
        raise ValueError('A file within the archive is too large.')
    if any(m.compress_size and m.file_size / max(m.compress_size, 1) > 1200 and m.file_size > 2_000_000 for m in members):
        raise ValueError('Suspicious archive compression ratio.')


def html_chapters(html: str, fallback_title: str, toc_labels: dict[str, str] | None = None) -> list[Chapter]:
    soup = BeautifulSoup(html, 'lxml')
    for tag in soup(['script','style','nav','iframe','form','noscript','svg']): tag.decompose()
    root = soup.find('body') or soup
    chapters, paragraphs, heading = [], [], fallback_title
    labels = toc_labels or {}
    pending = labels.get('')
    found_anchors = set()
    containers = ('p', 'li', 'blockquote', 'pre')
    text_blocks = ('h1', 'h2', 'h3', *containers)
    epub = toc_labels is not None

    def take_label(tag):
        for anchor in (tag.get('id'), tag.get('name')):
            if anchor in labels and anchor not in found_anchors:
                found_anchors.add(anchor)
                return labels[anchor]
        return None

    for tag in root.find_all(True):
        pending = take_label(tag) or pending
        if tag.name not in text_blocks or tag.find_parent(containers) is not None:
            continue
        content = clean_text(tag.get_text(' ', strip=True))
        if not content:
            continue
        toc_title = pending
        pending = None
        if labels and tag.find(True):
            for child in tag.find_all(attrs={'id': True}) + tag.find_all(attrs={'name': True}):
                label = take_label(child)
                if label is not None:
                    toc_title = toc_title or label
        # Some converted books mark chapter titles as a whole bold paragraph.
        numbered_heading = False
        if epub and tag.name == 'p' and len(content) <= 160:
            bold = tag.find(['b', 'strong'])
            numbered_heading = (
                bold is not None
                and clean_text(bold.get_text(' ', strip=True)) == content
                and re.fullmatch(r'[A-Z][^.!?]{0,110}\s+\d{1,3}\.\d{1,3}', content) is not None
            )
        if toc_title or tag.name in ('h1','h2') or numbered_heading:
            if paragraphs:
                chapters.append(Chapter(heading, paragraphs))
                paragraphs = []
            heading = toc_title or content[:160]
            if toc_title and tag.name not in ('h1','h2') and not numbered_heading and content != toc_title:
                paragraphs.append(content)
        else:
            paragraphs.append(content)
    if paragraphs:
        chapters.append(Chapter(heading, paragraphs))
    if not chapters:
        content = clean_text(root.get_text('\n', strip=True))
        if content:
            chapters = [Chapter(heading, [content])]
    return chapters


def epub_target(document_path: str, href: str) -> tuple[str, str] | None:
    try:
        uri = urlsplit(href)
    except ValueError:
        return None
    if uri.scheme or uri.netloc or uri.path.startswith('/'):
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(document_path), unquote(uri.path))) if uri.path else document_path
    return path, unquote(uri.fragment)


def epub_toc(z, opf, opf_path, manifest):
    labels = {}
    entries = set(z.namelist())

    def add(document_path, href, label):
        target = epub_target(document_path, href)
        label = clean_text(label)
        if target and label:
            path, anchor = target
            labels.setdefault(path, {}).setdefault(anchor, label[:160])

    for item in manifest.values():
        if 'nav' not in item.get('properties', '').split():
            continue
        target = epub_target(opf_path, item.get('href', ''))
        if not target or target[0] not in entries:
            continue
        nav_path = target[0]
        soup = BeautifulSoup(z.read(nav_path), 'lxml')
        for nav in soup.find_all('nav'):
            if 'toc' not in nav.get('epub:type', '').split() and nav.get('role') != 'doc-toc':
                continue
            for link in nav.find_all('a', href=True):
                add(nav_path, link['href'], link.get_text(' ', strip=True))

    spine = opf.find('./{*}spine')
    preferred = manifest.get(spine.get('toc')) if spine is not None else None
    candidates = [preferred] if preferred is not None else [
        item for item in manifest.values() if item.get('media-type') == 'application/x-dtbncx+xml'
    ]
    for item in candidates:
        target = epub_target(opf_path, item.get('href', ''))
        if not target or target[0] not in entries:
            continue
        ncx_path = target[0]
        try:
            ncx = ET.fromstring(z.read(ncx_path))
        except (ET.ParseError, DefusedXmlException):
            continue
        for point in ncx.findall('./{*}navMap//{*}navPoint'):
            link = point.find('./{*}content')
            if link is not None and link.get('src'):
                add(ncx_path, link.get('src'), point.findtext('./{*}navLabel/{*}text') or '')
    return labels


def raster_type(image: bytes) -> str | None:
    if image.startswith(b'\xff\xd8\xff'):
        return 'jpeg'
    if image.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if image.startswith((b'GIF87a', b'GIF89a')):
        return 'gif'
    if image.startswith(b'RIFF') and image[8:12] == b'WEBP':
        return 'webp'
    return None


def cover_thumbnail(raw: bytes, extension: str) -> bytes | None:
    """Render a small, inert JPEG from the original EPUB or PDF."""
    image = raw
    if extension == '.epub':
        image = epub_cover_image(raw)
        if image is None:
            return None
        filetype = raster_type(image)
        if filetype is None:
            return None
    elif extension == '.pdf':
        filetype = 'pdf'
    else:
        return None

    with fitz.open(stream=image, filetype=filetype) as document:
        if document.needs_pass or not document.page_count:
            return None
        page = document[0]
        bounds = page.rect
        longest = max(bounds.width, bounds.height)
        if not longest or min(bounds.width, bounds.height) <= 0:
            return None
        scale = min(1.0, 480 / longest)
        return page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False).tobytes('jpeg')


def epub_cover_image(raw: bytes) -> bytes | None:
    max_image = 8 * 1024 * 1024
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        zip_safety_check(archive)
        container = ET.fromstring(archive.read('META-INF/container.xml'))
        rootfile = container.find('.//{*}rootfile')
        if rootfile is None:
            return None
        opf_path = rootfile.attrib['full-path']
        opf = ET.fromstring(archive.read(opf_path))
        items = opf.findall('./{*}manifest/{*}item')
        manifest = {item.get('id'): item for item in items}

        def entry(path, limit):
            try:
                info = archive.getinfo(path)
            except KeyError:
                return None
            if info.file_size > limit:
                return None
            return archive.read(info)

        def image_at(base, href):
            location = epub_target(base, href)
            return entry(location[0], max_image) if location else None

        def image_from_page(href, require_cover_only=False):
            location = epub_target(opf_path, href)
            if location is None:
                return None
            page_path = location[0]
            page = entry(page_path, 1024 * 1024)
            if not page:
                return None
            document = BeautifulSoup(page, 'lxml')
            body = document.body or document
            images = body.find_all(['img', 'image'])
            if require_cover_only and images:
                # Untagged cover art can share an opening page with other content.
                first = images[0]
                text_before_image = 0
                for node in body.descendants:
                    if node is first:
                        break
                    if isinstance(node, str):
                        text_before_image += len(node.strip())
                if text_before_image > 100:
                    return None
                images = [first]
            for tag in images:
                src = tag.get('src') or tag.get('href') or tag.get('xlink:href')
                image = image_at(page_path, src) if src else None
                kind = raster_type(image) if image else None
                if kind is None:
                    continue
                if require_cover_only:
                    with fitz.open(stream=image, filetype=kind) as candidate:
                        if not candidate.page_count:
                            continue
                        rect = candidate[0].rect
                        if rect.width < 100 or rect.height < rect.width * 1.15:
                            continue
                return image
            return None

        legacy_ids = {meta.get('content') for meta in opf.findall('./{*}metadata/{*}meta')
                      if meta.get('name', '').lower() == 'cover' and meta.get('content')}
        for item in items:
            if 'cover-image' in item.get('properties', '').split() or item.get('id') in legacy_ids:
                href = item.get('href', '')
                image = (image_at(opf_path, href) if item.get('media-type', '').startswith('image/')
                         else image_from_page(href))
                if image and raster_type(image):
                    return image
        for ref in opf.findall('./{*}guide/{*}reference'):
            if 'cover' in ref.get('type', '').lower().split():
                href = ref.get('href', '')
                image = image_from_page(href)
                if image and raster_type(image):
                    return image
        for item in items:
            href = item.get('href', '')
            target = epub_target(opf_path, href)
            if target and item.get('media-type', '').startswith('image/'):
                stem = posixpath.basename(target[0]).rsplit('.', 1)[0]
                if re.fullmatch(r'(?:book[-_ ]?)?(?:front[-_ ]?)?cover(?:[-_ ]?image)?', stem, re.I):
                    image = image_at(opf_path, href)
                    if image:
                        return image
        first = opf.find('./{*}spine/{*}itemref')
        first_item = manifest.get(first.get('idref')) if first is not None else None
        return image_from_page(first_item.get('href', ''), require_cover_only=True) if first_item is not None else None


def extract_epub(raw: bytes, fallback: str) -> Extracted:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        zip_safety_check(z)
        container = ET.fromstring(z.read('META-INF/container.xml'))
        rootfile = container.find('.//{*}rootfile')
        if rootfile is None: raise ValueError('EPUB has no package manifest.')
        opf_path = rootfile.attrib['full-path']
        opf = ET.fromstring(z.read(opf_path))
        title_elem = opf.find('.//{http://purl.org/dc/elements/1.1/}title')
        title = (title_elem.text if title_elem is not None else None) or fallback
        author_elem = opf.find('.//{http://purl.org/dc/elements/1.1/}creator')
        author = (author_elem.text if author_elem is not None else None) or ''
        lang_elem = opf.find('.//{http://purl.org/dc/elements/1.1/}language')
        language = (lang_elem.text if lang_elem is not None else None) or ''
        manifest = {item.get('id'): item for item in opf.findall('./{*}manifest/{*}item')}
        spine = opf.findall('./{*}spine/{*}itemref')
        toc = epub_toc(z, opf, opf_path, manifest)
        has_fragment_toc = any(anchor for labels in toc.values() for anchor in labels)
        entries = set(z.namelist())
        chapters = []
        for ref in spine:
            item = manifest.get(ref.get('idref'))
            if item is None or 'nav' in item.get('properties', '').split():
                continue
            target = epub_target(opf_path, item.get('href', ''))
            if not target or target[0] not in entries:
                continue
            internal_path = target[0]
            if not internal_path.lower().endswith(('.xhtml','.html','.htm')) and item.get('media-type') not in ('application/xhtml+xml', 'text/html'):
                continue
            content = z.read(internal_path).decode('utf-8', errors='replace')
            labels = toc.get(internal_path, {})
            fallback_title = f'Chapter {len(chapters) + 1}'
            chunks = html_chapters(content, labels.get('', fallback_title), labels)
            if has_fragment_toc and not labels.get('') and chapters and chunks and chunks[0].title == fallback_title:
                chapters[-1].paragraphs.extend(chunks.pop(0).paragraphs)
            chapters.extend(chunks)
    if not chapters: raise ValueError('No readable text found in this EPUB.')
    return Extracted(clean_text(title), clean_text(author), detect_language(' '.join(c.paragraphs[0] for c in chapters if c.paragraphs), language.split('-')[0].lower()), chapters)


def extract_pdf(raw: bytes, fallback: str) -> Extracted:
    doc = fitz.open(stream=raw, filetype='pdf')
    try:
        if doc.page_count > 1000: raise ValueError('PDF exceeds the 1,000-page limit.')
        title = clean_text(doc.metadata.get('title') or '') or fallback
        author = clean_text(doc.metadata.get('author') or '')
        pages = [p.get_text('blocks', sort=True) for p in doc]
        chunks=[]
        for page in pages:
            blocks=[]
            for b in page:
                if len(b)>4 and isinstance(b[4],str):
                    val=clean_text(b[4]);
                    if val: blocks.append(val)
            chunks.append(blocks)
        # Remove repeated page headers, footers and standalone page numbers.
        repeated={}
        for blocks in chunks:
            for s in ((blocks[0] if blocks else ''), (blocks[-1] if blocks else '')):
                if len(s) < 110: repeated[s] = repeated.get(s,0)+1
        repeated = {s for s,n in repeated.items() if s and n >= 3 and n >= len(chunks)*0.40}
        paragraphs=[]
        for blocks in chunks:
            for j,s in enumerate(blocks):
                if s in repeated and j in (0,len(blocks)-1): continue
                if re.fullmatch(r'\s*[\-–]?\d+[\-–]?\s*',s): continue
                paragraphs.append(s)
        joined = '\n\n'.join(paragraphs)
        if not joined.strip() and doc.page_count > 0:
            return Extracted(title,author,'en',[],needs_ocr=True)
        chapters = split_plain(joined,title)
        return Extracted(title,author,detect_language(joined),chapters)
    finally:
        doc.close()


def extract_docx(raw: bytes, fallback: str) -> Extracted:
    doc=Document(io.BytesIO(raw))
    title=clean_text(doc.core_properties.title or '') or fallback
    author=clean_text(doc.core_properties.author or '')
    chapters=[]; heading=title; paragraphs=[]
    from docx.table import Table
    for para in doc.iter_inner_content():
        if isinstance(para,Table):
            for row in para.rows:
                text=clean_text(' | '.join(cell.text for cell in row.cells))
                if text:paragraphs.append(text)
            continue
        s=clean_text(para.text)
        if not s: continue
        style=para.style.name.lower() if para.style else ''
        if style.startswith('heading') and (style.endswith('1') or style.endswith('2')):
            if paragraphs: chapters.append(Chapter(heading,paragraphs));paragraphs=[]
            heading=s[:160]
        else: paragraphs.append(s)
    if paragraphs: chapters.append(Chapter(heading, paragraphs))
    return Extracted(title,author,detect_language(' '.join(c.paragraphs[0] for c in chapters if c.paragraphs)),chapters)


def extract_doc(raw: bytes, fallback: str) -> Extracted:
    with tempfile.NamedTemporaryFile(suffix='.doc', delete=False) as temp:
        temp.write(raw); filename=temp.name
    try:
        proc=subprocess.run(['antiword','-w','100',filename], capture_output=True,timeout=15)
        if proc.returncode:
            raise ValueError('Legacy DOC conversion failed. Try saving the file as DOCX.')
        text=proc.stdout.decode('utf-8', errors='replace')
        return Extracted(fallback,'',detect_language(text),split_plain(text,fallback))
    except FileNotFoundError:
        raise ValueError('Legacy DOC requires the antiword utility on the server. Save as DOCX instead.')
    finally:
        os.unlink(filename)


def extract_rtf(raw: bytes, fallback: str) -> Extracted:
    # Simplified RTF text extraction. Rich styles are intentionally discarded.
    source=raw.decode('latin-1',errors='replace')
    if not source.lstrip().startswith('{\\rtf'): raise ValueError('Invalid RTF file.')
    source=re.sub(r"\\'[0-9a-fA-F]{2}",lambda m: bytes([int(m.group()[2:],16)]).decode('cp1252', errors='replace'),source)
    source=re.sub(r'\\u(-?\d+)\??',lambda m: chr(int(m.group(1))%65536),source)
    source=re.sub(r'\\(?:par|line)\b ?', '\n',source)
    source=re.sub(r'\\[a-zA-Z]+-?\d* ?', '',source)
    source=re.sub(r'\\[^a-zA-Z]', '',source)
    source=source.replace('{','').replace('}','')
    return Extracted(fallback,'',detect_language(source),split_plain(source,fallback))


def extract(raw: bytes, extension: str, filename: str) -> Extracted:
    title=Path(filename).stem.replace('_',' ').replace('-',' ').strip()[:180] or 'Untitled book'
    if extension in ORIGINAL_AUDIO:return imported_audio(raw,extension,title)
    if extension in ('.cbz','.cbr'):
        total=comic(raw,extension)
        if not total:raise ValueError()
        comic(raw,extension,0)
        return Extracted(title,'','en',[Chapter(f'Page {i+1}',[f'Page {i+1}']) for i in range(total)])
    if extension in ('.mobi','.azw3'):
        with fitz.open(stream=raw,filetype='mobi') as doc:
            if doc.needs_pass or doc.page_count>5000:raise ValueError()
            text=clean_text('\n\n'.join(p.get_text() for p in doc))
            if not text:raise ValueError()
            obj=Extracted(title,doc.metadata.get('author',''),detect_language(text),split_plain(text,title))
    elif extension == '.pdf': obj=extract_pdf(raw,title)
    elif extension == '.epub': obj=extract_epub(raw,title)
    elif extension == '.docx': obj=extract_docx(raw,title)
    elif extension == '.doc': obj=extract_doc(raw,title)
    elif extension in ('.html','.htm'):
        s=BeautifulSoup(raw.decode('utf-8-sig',errors='replace'),'lxml')
        title_el=s.find('title'); actual=clean_text(title_el.get_text()) if title_el else title
        chapters=html_chapters(str(s),actual)
        obj=Extracted(actual,'',detect_language(' '.join(c.paragraphs[0] for c in chapters if c.paragraphs)),chapters)
    elif extension == '.rtf': obj=extract_rtf(raw,title)
    elif extension in ('.txt','.md','.markdown'):
        content=raw.decode('utf-8-sig',errors='replace')
        obj=Extracted(title,'',detect_language(content),split_plain(content,title))
    else: raise ValueError('This file format is not supported.')
    if obj.needs_ocr: return obj
    try:
        if extension=='.epub':
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                name=next(n for n in z.namelist() if n.lower().endswith('.opf') and z.getinfo(n).file_size<2000000)
                from defusedxml.ElementTree import fromstring
                desc=fromstring(z.read(name)).find('.//{*}description')
                if desc is not None:obj.description=BeautifulSoup(''.join(desc.itertext()),'html.parser').get_text(' ',strip=True)[:3000]
        elif extension=='.pdf':
            with fitz.open(stream=raw,filetype='pdf') as d:obj.description=(d.metadata.get('subject') or '')[:3000]
        elif extension=='.docx':obj.description=(Document(io.BytesIO(raw)).core_properties.subject or '')[:3000]
    except Exception:pass
    if sum(len(p) for c in obj.chapters for p in c.paragraphs) > MAX_TEXT_CHARS:
        raise ValueError(f'Document has too much text ({MAX_TEXT_CHARS:,} character limit).')
    if not obj.chapters: raise ValueError('No readable text found in the document.')
    return obj


def segments_for_chapter(chapter: Chapter):
    """Never merge across paragraphs; split long paragraphs on sentence boundaries."""
    segments=[]
    for p_idx, p in enumerate(chapter.paragraphs):
        if not p.strip(): continue
        sentences=re.split(r'(?<=[.!?。！？])\s+',p.strip())
        current=''
        for sentence in sentences:
            while len(sentence)>MAX_SEGMENT_CHARS:
                if current: segments.append((p_idx,current));current=''
                split=sentence.rfind(' ',0,MAX_SEGMENT_CHARS)
                if split<MAX_SEGMENT_CHARS//3: split=MAX_SEGMENT_CHARS
                segments.append((p_idx,sentence[:split].strip()))
                sentence=sentence[split:].strip()
            if not sentence: continue
            if current and len(current)+1+len(sentence)>MAX_SEGMENT_CHARS:
                segments.append((p_idx,current));current=''
            current=(current+' '+sentence).strip()
        if current: segments.append((p_idx,current))
    return segments


def validate_file_bytes(ext: str, raw: bytes):
    if not raw: raise ValueError('File is empty.')
    if ext=='.pdf' and not raw.lstrip().startswith(b'%PDF-'):
        raise ValueError('The file does not appear to be a valid PDF.')
    if ext in ('.docx','.epub','.cbz'):
        if not zipfile.is_zipfile(io.BytesIO(raw)):
            raise ValueError('The document archive is invalid.')
        with zipfile.ZipFile(io.BytesIO(raw)) as z: zip_safety_check(z)
    if ext=='.doc' and not raw[:8] == bytes.fromhex('D0CF11E0A1B11AE1'):
        raise ValueError('The DOC file format signature is invalid.')
    if ext in ('.txt','.md','.markdown','.html','.htm') and b'\x00' in raw[:1000]:
        raise ValueError('Binary files cannot be uploaded as text.')

ORIGINAL_AUDIO={'.mp3':'audio/mpeg','.wav':'audio/wav','.ogg':'audio/ogg','.flac':'audio/flac','.m4a':'audio/mp4','.m4b':'audio/mp4'}
def comic(raw,ext,page=None):
    def order(name):
        return [int(p) if p.isdigit() else p.casefold() for p in re.split(r'(\d+)',name)]
    def legal(name):return name.lower().endswith(('.png','.jpg','.jpeg','.webp'))
    if ext=='.cbz':
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            zip_safety_check(z)
            entries=sorted([e for e in z.infolist() if legal(e.filename)],key=lambda x:order(x.filename))
            if page is None:return len(entries)
            data=z.read(entries[page])
    else:
        import libarchive
        images=[]
        size=0
        with libarchive.memory_reader(raw,format_name='rar5' if raw.startswith(b'Rar!\x1a\x07\x01') else 'rar') as archive:
            for i,e in enumerate(archive):
                if i>3500:raise ValueError()
                if e.isfile and legal(e.pathname):
                    data=bytearray()
                    for chunk in e.get_blocks():
                        data.extend(chunk)
                        size+=len(chunk)
                        if len(data)>MAX_SINGLE_ENTRY or size>MAX_UNCOMPRESSED_ZIP:raise ValueError()
                    images.append((e.pathname,bytes(data)))
        if page is None:return len(images)
        data=sorted(images,key=lambda a:order(a[0]))[page][1]
    typ=raster_type(data)
    if not typ:raise ValueError()
    with fitz.open(stream=data,filetype=typ) as doc:
        p=doc[0]
        if p.rect.width*p.rect.height>45000000:raise ValueError()
        return p.get_pixmap(matrix=fitz.Matrix(min(2,2200/max(p.rect.width,p.rect.height)),min(2,2200/max(p.rect.width,p.rect.height)))).tobytes('jpeg',jpg_quality=90)

def imported_audio(raw,ext,title):
    import av
    with av.open(io.BytesIO(raw),format={'.m4b':'mov','.m4a':'mov'}.get(ext,ext[1:]),options={'protocol_whitelist':'pipe'}) as f:
        if not f.streams.audio:raise ValueError()
        info=f.metadata
        return Extracted(info.get('title') or title,info.get('artist',''),'en',[Chapter('Original recording',['Original recording'])])
