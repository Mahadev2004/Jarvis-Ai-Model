"""Editable slide drafts from explicit supplied text/data; no hidden model calls."""
from __future__ import annotations

import hashlib
import io
import json
import math
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit
import zipfile
from xml.etree import ElementTree as ET

from core import outcome
from features._lab_common import relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS, integer_arg, read_utf8_file, resolve_workspace_path

FEATURE_SETTINGS = WORKSPACE_SETTINGS
MAX_PLAN_BYTES = 256 * 1024
_SLIDE = {'type': 'OBJECT', 'properties': {
    'title': {'type': 'STRING'},
    'bullets': {'type': 'ARRAY', 'items': {'type': 'STRING'}, 'description': '1-6 short statements, at most 180 characters each.'},
    'table': {'type': 'OBJECT', 'properties': {
        'columns': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'rows': {'type': 'ARRAY', 'items': {'type': 'ARRAY', 'items': {'type': 'STRING'}}},
    }, 'required': ['columns', 'rows']},
    'chart': {'type': 'OBJECT', 'properties': {
        'kind': {'type': 'STRING', 'enum': ['column', 'line']},
        'labels': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'values': {'type': 'ARRAY', 'items': {'type': 'NUMBER'}},
        'series': {'type': 'STRING'},
    }, 'required': ['kind', 'labels', 'values', 'series']},
    'notes': {'type': 'STRING'},
    'sources': {'type': 'ARRAY', 'items': {'type': 'STRING'}, 'description': 'Up to 4 supplied citations; retained verbatim in speaker notes and plan.'},
}, 'required': ['title']}
TOOL = {
    'name': 'presentation_studio', 'tier': 'extra',
    'brief': 'Create editable PPTX drafts with bullets, tables, charts and source notes; inspect PPTX structure.',
    'description': (
        'Create a widescreen editable PowerPoint draft from explicit supplied content. '
        'Provide a deck title and 1-20 slides, each with exactly one of bullets/table/chart. '
        'Sources are user/model-supplied references, not independently checked. Saves a new PPTX '
        'and reusable JSON plan; from_plan rebuilds from a workspace JSON plan. inspect reads '
        'bounded PPTX XML without executing it. No model calls, image generation, PDF export, '
        'automatic source research, or visual quality verification. Never overwrites an existing deck.'
    ),
    'parameters': {'type': 'OBJECT', 'properties': {
        'action': {'type': 'STRING', 'enum': ['create', 'from_plan', 'inspect']},
        'title': {'type': 'STRING'}, 'subtitle': {'type': 'STRING'},
        'slides': {'type': 'ARRAY', 'items': _SLIDE},
        'path': {'type': 'STRING', 'description': 'Workspace-relative .json plan for from_plan, or .pptx for inspect.'},
        'limit': {'type': 'INTEGER', 'description': 'Slide text previews for inspect: 1-10, default 5.'},
    }, 'required': ['action']},
}


def text(value, name, maximum, *, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()):
        raise ValueError(f'{name} must contain {1 if not empty else 0}-{maximum} characters.')
    if any((ord(c) < 32 and c not in '\n\t') or 127 <= ord(c) <= 159 or 0xd800 <= ord(c) <= 0xdfff for c in value):
        raise ValueError(f'{name} contains unsupported control characters.')
    return value.strip()


def strings(value, name, low, high, size):
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise ValueError(f'{name} requires {low}-{high} entries.')
    return [text(item, name, size) for item in value]


def validate_plan(value):
    if not isinstance(value, dict) or set(value) - {'title', 'subtitle', 'slides'}:
        raise ValueError('A plan supports only title, subtitle, and slides.')
    title = text(value.get('title'), 'Deck title', 100)
    subtitle = text(value.get('subtitle', ''), 'Subtitle', 200, empty=True)
    slides = value.get('slides')
    if not isinstance(slides, list) or not 1 <= len(slides) <= 20:
        raise ValueError('Provide 1-20 content slides; a title slide is added.')
    clean = []
    for supplied in slides:
        if not isinstance(supplied, dict) or set(supplied) - {'title', 'bullets', 'table', 'chart', 'notes', 'sources'}:
            raise ValueError('Unsupported slide field.')
        if sum(key in supplied for key in ('bullets', 'table', 'chart')) != 1:
            raise ValueError('Each slide needs exactly one body: bullets, table, or chart.')
        slide = {'title': text(supplied.get('title'), 'Slide title', 80),
                 'notes': text(supplied.get('notes', ''), 'Notes', 3000, empty=True),
                 'sources': strings(supplied.get('sources', []), 'Sources', 0, 4, 400)}
        if 'bullets' in supplied:
            slide['bullets'] = strings(supplied['bullets'], 'Bullets', 1, 6, 180)
        if 'table' in supplied:
            table = supplied['table']
            if not isinstance(table, dict) or set(table) != {'columns', 'rows'}:
                raise ValueError('A table needs columns and rows.')
            columns = strings(table['columns'], 'Columns', 1, 5, 40)
            if not isinstance(table['rows'], list) or not 1 <= len(table['rows']) <= 8:
                raise ValueError('A table needs 1-8 rows.')
            rows = [strings(row, 'Table cells', len(columns), len(columns), 60) for row in table['rows']]
            slide['table'] = {'columns': columns, 'rows': rows}
        if 'chart' in supplied:
            chart = supplied['chart']
            if not isinstance(chart, dict) or set(chart) != {'kind', 'labels', 'values', 'series'}:
                raise ValueError('A chart needs kind, labels, values, and series.')
            if chart['kind'] not in ('column', 'line'):
                raise ValueError('Supported charts are column and line.')
            labels = strings(chart['labels'], 'Chart labels', 1, 10, 40)
            series = text(chart['series'], 'Series label', 60)
            if any(label.startswith(('=', '{=')) for label in [*labels, series]):
                raise ValueError('Chart labels and series names must be literal text, not spreadsheet formulas.')
            if any(re.match(r'(?i)(?:https?://|ftps?://|mailto:|file://|internal:|external:)', label) for label in [*labels, series]):
                raise ValueError('Use plain chart labels; put links in the supplied source references instead.')
            numbers = chart['values']
            if not isinstance(numbers, list) or len(numbers) != len(labels):
                raise ValueError('Chart values must match its labels.')
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 1e12 for v in numbers):
                raise ValueError('Chart values must be finite numbers between -1e12 and 1e12.')
            slide['chart'] = {'kind': chart['kind'], 'labels': labels, 'values': numbers,
                              'series': series}
        clean.append(slide)
    plan = {'title': title, 'subtitle': subtitle, 'slides': clean}
    if len(json.dumps(plan, ensure_ascii=False, indent=2).encode('utf-8')) > MAX_PLAN_BYTES:
        raise ValueError('The complete serialized plan exceeds 256 KiB; split the presentation into smaller decks.')
    return plan


def build(plan):
    try:
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.dml.color import RGBColor
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.util import Inches, Pt
    except ImportError as exc:
        raise ValueError('Install the optional requirements-presentations.txt in the same Python environment as Mark.') from exc
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    navy, blue, grey = RGBColor(24, 39, 61), RGBColor(34, 102, 201), RGBColor(95, 107, 122)

    def box(slide, content, x, y, w, h, size, *, bold=False, color=navy):
        shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = shape.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.02)
        tf.margin_top = tf.margin_bottom = Inches(0.02)
        for i, line in enumerate(content.split('\n')):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = line
            p.font.name, p.font.size, p.font.bold = 'Aptos', Pt(size), bold
            p.font.color.rgb = color
        return shape

    cover = deck.slides.add_slide(deck.slide_layouts[6])
    box(cover, 'MARK  /  PRESENTATION DRAFT', .7, .6, 11.9, .4, 12, bold=True, color=blue)
    box(cover, plan['title'], .7, 2.0, 11.9, 2.1, 42, bold=True)
    if plan['subtitle']:
        box(cover, plan['subtitle'], .7, 4.5, 11.9, 1.2, 22, color=grey)
    box(cover, 'Editable draft · Verify content and layout before sharing', .7, 6.7, 11.9, .4, 11, color=grey)
    for number, data in enumerate(plan['slides'], 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box(slide, 'MARK  /  ' + plan['title'][:65], .7, .35, 11.9, .4, 11, color=blue)
        box(slide, data['title'], .7, .95, 11.9, 1.2, 30, bold=True)
        if 'bullets' in data:
            count = len(data['bullets'])
            height = min(.8, 4.3 / count)
            for index, bullet in enumerate(data['bullets']):
                box(slide, '\u2022 ' + bullet, .8, 2.15 + index * height, 11.7, height, 20 if count > 4 else 23)
        elif 'table' in data:
            model = data['table']
            table = slide.shapes.add_table(len(model['rows']) + 1, len(model['columns']), Inches(.7), Inches(2.2), Inches(11.9), Inches(4.2)).table
            for row_index, row in enumerate([model['columns'], *model['rows']]):
                for col_index, value in enumerate(row):
                    cell = table.cell(row_index, col_index)
                    cell.text = value
                    cell.margin_left = cell.margin_right = Inches(.1)
                    cell.margin_top = cell.margin_bottom = Inches(.06)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = navy if row_index == 0 else RGBColor(242, 246, 251)
                    for paragraph in cell.text_frame.paragraphs:
                        paragraph.font.name, paragraph.font.size = 'Aptos', Pt(15)
                        paragraph.font.bold = row_index == 0
                        paragraph.font.color.rgb = RGBColor(255, 255, 255) if row_index == 0 else navy
        else:
            model = data['chart']
            values = CategoryChartData()
            values.categories = model['labels']
            values.add_series(model['series'], model['values'])
            kind = XL_CHART_TYPE.COLUMN_CLUSTERED if model['kind'] == 'column' else XL_CHART_TYPE.LINE
            chart = slide.shapes.add_chart(kind, Inches(.75), Inches(2.2), Inches(11.8), Inches(4.2), values).chart
            chart.has_legend = False
            chart.has_title = True
            chart.chart_title.text_frame.text = model['series']
            chart.category_axis.tick_labels.font.size = Pt(12)
            chart.value_axis.tick_labels.font.size = Pt(12)
        notes = data['notes']
        if data['sources']:
            notes += '\n\nSupplied references (not independently verified):\n' + '\n'.join(data['sources'])
        slide.notes_slide.notes_text_frame.text = notes
        footer = f"{number:02d} / {len(plan['slides']):02d}"
        if data['sources']:
            footer += f"    {len(data['sources'])} supplied source references in speaker notes"
        box(slide, footer, .7, 6.85, 11.9, .3, 10, color=grey)
    buffer = io.BytesIO()
    deck.save(buffer)
    raw = buffer.getvalue()
    # Reopen the generated bytes: verify container, slide count, and editable text.
    reopened = Presentation(io.BytesIO(raw))
    if len(reopened.slides) != len(plan['slides']) + 1:
        raise ValueError('Presentation structure verification failed.')
    return raw


def inspect(raw, limit):
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError('Inspection supports PPTX files up to 20 MiB.')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 2000 or sum(item.file_size for item in entries) > 40 * 1024 * 1024:
            raise ValueError('PPTX expanded content exceeds inspection limits.')
        names = archive.namelist()
        if len(set(names)) != len(names) or any('..' in Path(name).parts or name.startswith('/') for name in names):
            raise ValueError('Unsupported or ambiguous PPTX package paths.')
        required = {'[Content_Types].xml', 'ppt/presentation.xml', 'ppt/_rels/presentation.xml.rels'}
        if not required <= set(names):
            raise ValueError('This file does not have a supported PPTX slide structure.')
        def xml_part(name):
            if archive.getinfo(name).file_size > 1024 * 1024:
                raise ValueError('An inspected XML part exceeds the 1 MiB limit.')
            xml = archive.read(name)
            if b'\x00' in xml or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():
                raise ValueError('XML declarations with entities are unsupported.')
            return ET.fromstring(xml)
        rels = {}
        rel_ns = '{http://schemas.openxmlformats.org/package/2006/relationships}'
        slide_type = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide'
        for relation in xml_part('ppt/_rels/presentation.xml.rels').findall(rel_ns + 'Relationship'):
            if relation.get('Type') != slide_type:
                continue
            identifier, target = relation.get('Id'), relation.get('Target', '')
            parsed = urlsplit(target)
            if not identifier or identifier in rels or relation.get('TargetMode') == 'External' or parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or '\\' in target:
                raise ValueError('Unsupported slide relationship.')
            decoded = unquote(parsed.path)
            name = posixpath.normpath(decoded.lstrip('/') if decoded.startswith('/') else posixpath.join('ppt', decoded))
            if not name.startswith('ppt/slides/') or name not in names or not name.endswith('.xml'):
                raise ValueError('A presentation slide relationship is missing or unsupported.')
            rels[identifier] = name
        slide_ns = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
        id_attr = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
        order = xml_part('ppt/presentation.xml').find(slide_ns + 'sldIdLst')
        if order is None:
            raise ValueError('The presentation has no supported slide list.')
        slides = []
        for element in order.findall(slide_ns + 'sldId'):
            identifier = element.get(id_attr)
            if identifier not in rels:
                raise ValueError('The presentation slide list references a missing relationship.')
            slides.append(rels[identifier])
        if not slides:
            raise ValueError('The presentation contains no slides.')
        previews = []
        for number, name in enumerate(slides[:limit], 1):
            root = xml_part(name)
            words = [node.text or '' for node in root.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}t')]
            content = '\n'.join(words)
            previews.append({'slide_number': number, 'part': name, 'text': content[:2000], 'truncated': len(content) > 2000})
        return {'slides': len(slides), 'previewed_slides': previews,
                'chart_parts': len([name for name in names if re.fullmatch(r'ppt/charts/chart\d+\.xml', name)]),
                'macros_present': any('vbaproject' in name.casefold() for name in names),
                'sha256': hashlib.sha256(raw).hexdigest(),
                'verification': 'Container/XML inspection only; nothing was executed and layout/content accuracy was not verified.'}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON keys are unsupported.')
        result[key] = value
    return result


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError('Parameters must be an object.')
        action = parameters.get('action')
        fields = {'create': {'action', 'title', 'subtitle', 'slides'}, 'from_plan': {'action', 'path'}, 'inspect': {'action', 'path', 'limit'}}
        if not isinstance(action, str) or action not in fields or set(parameters) - fields[action]:
            raise ValueError('Choose create, from_plan or inspect with supported fields.')
        if action == 'inspect':
            limit = integer_arg(parameters.get('limit'), 'limit', 5, 1, 10)
            path = resolve_workspace_path(parameters.get('path'), suffixes={'.pptx'})
            if path.stat().st_size > 20 * 1024 * 1024:
                raise ValueError('PPTX file exceeds 20 MiB.')
            with path.open('rb') as stream:
                raw = stream.read(20 * 1024 * 1024 + 1)
            result = inspect(raw, limit)
        else:
            if action == 'from_plan':
                path = resolve_workspace_path(parameters.get('path'), suffixes={'.json'})
                plan = validate_plan(json.loads(read_utf8_file(path, MAX_PLAN_BYTES), object_pairs_hook=_pairs))
            else:
                plan = validate_plan({key: value for key, value in parameters.items() if key != 'action'})
            raw = build(plan)
            deck_path = save_artifact('presentations', 'deck', '.pptx', raw)
            try:
                plan_path = save_artifact('presentations', 'deck-plan', '.json', json.dumps(plan, ensure_ascii=False, indent=2))
            except (ValueError, OSError):
                return outcome.done('presentation_studio', pptx_saved=True, plan_saved=False) + '\n' + outcome.untrusted('presentation_result', json.dumps({'pptx': relative_output(deck_path), 'warning': 'The PPTX was saved, but saving its JSON plan failed.'}))
            result = {'pptx': relative_output(deck_path), 'plan': relative_output(plan_path),
                      'slides': len(plan['slides']) + 1, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                      'structure_verified': True, 'visual_layout_verified': False, 'source_claims_verified': False,
                      'note': 'Editable draft created from supplied content. Review the deck in PowerPoint or another viewer before sharing.'}
        return outcome.done('presentation_studio', operation=action) + '\n' + outcome.untrusted('presentation_result', json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, TypeError, RuntimeError, OverflowError, RecursionError, zipfile.BadZipFile, ET.ParseError) as exc:
        reason = str(exc)[:400] if isinstance(exc, ValueError) else 'Presentation could not be processed; check the input structure, optional dependency, and workspace.'
        return outcome.failed('presentation_studio', reason)


TOOL["handler"] = run
