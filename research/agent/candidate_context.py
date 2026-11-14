"""Revision-bound report lookup from reviewed evidence, separate from search ranks."""
from hashlib import sha256
from pathlib import PurePosixPath
from retrieve import git


def linked_reports(review, limit=4, max_chars=12000):
    if not 1 <= limit <= 4 or not 1 <= max_chars <= 12000:
        raise ValueError('Report context bounds exceeded')
    revision=review['revision']
    available=set(git('ls-tree','-r','--name-only',revision,'research/agent','results').splitlines())
    reports=[]; seen=set(); missing=[]
    for evidence in [*review.get('evidence',[]), *({'source':path} for path in review.get('related_sources',[]))]:
        source=evidence.get('source')
        if not isinstance(source,str):continue
        path=PurePosixPath(source)
        if path.is_absolute() or '..' in path.parts or not source.startswith(('results/','research/agent/')):
            raise ValueError('Invalid reviewed source path')
        report=str(path.parent/'README.md')
        if report in seen:continue
        seen.add(report)
        if report not in available:
            missing.append(report);continue
        if len(reports)>=limit:continue
        text=git('show',f'{revision}:{report}')
        excerpt=text[:max_chars]
        reports.append(dict(id=f'R{len(reports)+1}',path=report,revision=revision,line=1,text=excerpt,truncated=len(text)>max_chars,sha256=sha256(excerpt.encode()).hexdigest(),document_sha256=sha256(text.encode()).hexdigest(),authority='linked_report_context_only',selection='explicit_review_source_link',evidence_ids=[e['id'] for e in review['evidence'] if e.get('source')==source]))
    return dict(reports=reports,missing_reports=missing,selection='Deterministic source lookup from explicit candidate review; not semantic retrieval success')
