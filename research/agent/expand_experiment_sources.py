"""Attach up to two retrieved experiment reports; skip overview documents."""
from hashlib import sha256
from pathlib import PurePosixPath
from retrieve import git


def expand(hits,revision,max_reports=2,max_chars=16000):
    if type(max_reports) is not int or not 0<=max_reports<=2:raise ValueError('At most two reports')
    if type(max_chars) is not int or not 0<=max_chars<=16000:raise ValueError('At most16000 characters')
    resolved=git('rev-parse','--verify',revision+'^{commit}').strip()
    available=set(git('ls-tree','-r','--name-only',resolved,'research/agent','results').splitlines())
    reports=[];seen=set();used=0
    for hit in hits[:6]:
        path=hit['path'];parts=PurePosixPath(path).parts
        if path not in available or path in seen or not path.endswith('/README.md'):continue
        if not ((parts[:2]==('research','agent') and len(parts)>=4) or (parts[:1]==('results',) and len(parts)>=3)):continue
        if len(reports)>=max_reports or used>=max_chars:break
        seen.add(path);text=git('show',f'{resolved}:{path}');excerpt=text[:min(8000,max_chars-used)];used+=len(excerpt)
        reports.append(dict(path=path,heading='Retrieved experiment report',line=1,text=excerpt,revision=resolved,truncated=len(excerpt)<len(text),document_sha256=sha256(text.encode()).hexdigest(),sha256=sha256(excerpt.encode()).hexdigest(),authority='retrieved_report_context_only'))
    return dict(reports=reports,added_characters=used,max_reports=max_reports,max_characters=max_chars,selection='First two distinct experiment README sources in top6; skip overview pages;8000 characters per report. No links or label-based selection.')
