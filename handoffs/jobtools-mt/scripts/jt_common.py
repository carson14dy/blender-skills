"""Shared helpers for the job-tools builders (Phase 4, data lane).

Value labels (owner rules): Draft | Inferred | Measured | Illustrative.
Unknown is never zero: use value None with a note that says why.
Warnings never block: validators return a list of problems and the builders print them.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..'))
DEFAULT_SITE = os.path.normpath(os.path.join(ROOT, '..', 'studio-lab', 'site'))
VALUE_LABELS = ('Draft', 'Inferred', 'Measured', 'Illustrative')
STATUSES = ('confirmed', 'to-confirm', 'owner-entry')
UA = 'roof-studio-lab (public repo)'  # generic; never an email


def out_dir(site=None):
    d = os.path.join(site or DEFAULT_SITE, 'catalog', 'jobtools')
    os.makedirs(d, exist_ok=True)
    return d


def write_json(path, doc):
    with open(path, 'w', encoding='utf8') as f:
        json.dump(doc, f, separators=(',', ':'), ensure_ascii=False)
    return os.path.getsize(path)


def src(name, url):
    return {'name': name, 'url': url}


def fact(key, label, value, status, value_label, source, fetched_at, note='', unit=None):
    """One code-sheet fact. status confirmed|to-confirm|owner-entry."""
    return {'key': key, 'label': label, 'value': value, 'unit': unit, 'status': status,
            'valueLabel': value_label, 'source': source, 'fetched_at': fetched_at, 'note': note}


def check_fact(f, where=''):
    """Return a list of problems for one fact (empty list = fine)."""
    p = []
    for k in ('key', 'label', 'value', 'unit', 'status', 'valueLabel', 'source', 'fetched_at', 'note'):
        if k not in f:
            p.append(f'{where} missing {k}')
    if f.get('status') not in STATUSES:
        p.append(f'{where}{f.get("key")}: bad status {f.get("status")}')
    if f.get('valueLabel') not in VALUE_LABELS:
        p.append(f'{where}{f.get("key")}: bad valueLabel {f.get("valueLabel")}')
    s = f.get('source') or {}
    if not s.get('name') or not str(s.get('url', '')).startswith('http'):
        p.append(f'{where}{f.get("key")}: source needs name and http url')
    if f.get('value') is None and not f.get('note'):
        p.append(f'{where}{f.get("key")}: null value needs a note saying why')
    return p
