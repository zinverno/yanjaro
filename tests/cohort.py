"""Frozen cohort split used by the synthetic leakage regression."""
from hashlib import sha256
import re
import unicodedata

SEED = 46017


def stable(k):
    return int(sha256(f'{SEED}:{k}'.encode()).hexdigest(),16)


def plain(s):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',s).casefold())


def title(s):
    return plain(re.split(r'\s*[(\[]|\s*[-–—]\s+|\b(?:remaster\w*|remix|radio edit|instrumental)\b',
                          s, flags=re.I)[0]) or plain(s)


def split(rows):
    parent = {k:k for k in rows}
    def find(k):
        while parent[k]!=k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    first = {}
    for k,r in rows.items():
        labels = [('audio',r['sha256']),('artist',plain(r['artist'])),('title',title(r['title'])),
                  ('artist-id',r.get('artist_id')),('fma',r['source_id'] if k[0] in 'hf' else None)]
        for label in labels:
            if label[1]:
                a,b = find(k),find(first.setdefault(label,k))
                parent[max(a,b)] = min(a,b)
    human = {find(k) for k in rows if k.startswith('h')}
    return {
        k:('external' if find(k) in human else
           (['train']*6+['dev']*2+['test']*2)[stable(find(k))%10]) for k in rows}
