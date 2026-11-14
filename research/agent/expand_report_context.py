"""One-hop bounded expansion of local experiment README links, never execution."""
from hashlib import sha256
import posixpath
import re
from urllib.parse import urlsplit, unquote
from retrieve import git


def expand(hits,revision,max_reports=2,max_chars=16000):
    if type(max_reports) is not int or not 0<=max_reports<=2:raise ValueError('At most two reports')
    if type(max_chars) is not int or not 0<=max_chars<=16000:raise ValueError('At most 16000 added characters')
    resolved=git('rev-parse','--verify',revision+'^{commit}').strip()
    available=set(git('ls-tree','-r','--name-only',resolved,'research/agent','results').splitlines())
    reports=[];seen=set();used=0
    for h in hits[:6]:
        if h['path'] not in available:continue
        for link in re.findall(r'\[[^\]]*\]\(([^\s)]+)\)',h['text']):
            url=urlsplit(link)
            if url.scheme or url.netloc or not url.path:continue
            relative=unquote(url.path)
            if relative.startswith('/') or '\\' in relative:continue
            path=posixpath.normpath(posixpath.join(posixpath.dirname(h['path']),relative))
            if path==h['path'] or path in seen or path not in available:continue
            if not path.endswith('/README.md') or not path.startswith(('research/agent/','results/')):continue
            seen.add(path)
            if len(reports)>=max_reports or used>=max_chars:continue
            text=git('show',f'{resolved}:{path}');excerpt=text[:max_chars-used];used+=len(excerpt)
            reports.append(dict(path=path,heading='Linked experiment report',line=1,text=excerpt,revision=resolved,linked_from=h['path'],truncated=len(excerpt)<len(text),document_sha256=sha256(text.encode()).hexdigest(),sha256=sha256(excerpt.encode()).hexdigest(),authority='linked_report_context_only'))
    return dict(reports=reports,added_characters=used,max_reports=max_reports,max_characters=max_chars,selection='One-hop links in top six passages; no question labels or semantic ranking changes')
