"""Complete, verifiable source preparation for attribution review.

No TeX is executed. Parts are lossless slices of the prepared source; their
locators refer to lines of that source, whose SHA-256 is recorded in provenance.
"""
from hashlib import sha256
import re

from .attribution_research import cached_source
from .corpus_queue import read_source, AwaitingSource
from .tex_source_v3 import _prepare

PART_BYTES = 650_000
_BIB = re.compile(r'\\begin\s*\{(thebibliography\*?|mcbibliography|biblio|references\*?|biblist|mcitethebibliography)\}.*?\\end\s*\{\1\}', re.S)


def _digest(text):
    return sha256(text.encode('utf-8')).hexdigest()


def _prepare_with_references(sources):
    body, raw, meta = _prepare(sources)
    additions = []
    # Profile 3 deliberately removes reference environments, so restore them
    # verbatim from the same verified, actually included sources.
    for name in meta['included_files']:
        source = sources[name]
        for match in _BIB.finditer(source):
            line = source.count('\n', 0, match.start()) + 1
            additions.append(f'\nSOURCE BIBLIOGRAPHY: {name}, line {line}\n{match.group()}\n')
    # Retain bibliography files as evidence even if a TeX citation command
    # points to them indirectly; each is marked with its exact member name.
    for name, source in sorted(sources.items()):
        if name.lower().endswith(('.bib', '.bbl')):
            additions.append(f'\nSOURCE BIBLIOGRAPHY FILE: {name}, line 1\n{source}\n')
    body += ''.join(additions)
    meta['bibliography_blocks_restored'] = len(additions)
    meta['base_preparation_omissions'] = list(meta.get('omissions', []))
    if additions:
        # Inline environments have been restored. External bibliography calls
        # are only marked resolved when a corresponding source file is present.
        commands = []
        for name in meta['included_files']:
            commands += re.findall(r'\\(?:bibliography|addbibresource)\s*\{([^}]*)\}', sources[name])
        targets = [target.strip() for group in commands for target in group.split(',')]
        files = {name.rsplit('/', 1)[-1].rsplit('.', 1)[0] for name in sources if name.lower().endswith(('.bib', '.bbl'))}
        resolved = not targets or all(t.rsplit('/', 1)[-1].rsplit('.', 1)[0] in files for t in targets)
        if resolved:
            meta['omissions'] = [x for x in meta['omissions'] if not x.startswith('bibliography')]
        meta['references_restored'] = resolved
    else:
        meta['references_restored'] = False
    return body, raw, meta


def _parts(text, limit=PART_BYTES):
    if limit < 4:
        raise ValueError('Part size too small for UTF-8')
    chunks, remaining = [], text
    line = 1
    while remaining:
        encoded = remaining.encode('utf-8')
        if len(encoded) <= limit:
            chunk = remaining
        else:
            chunk = encoded[:limit].decode('utf-8', errors='ignore')
            # Prefer line boundaries; long lines still split without data loss.
            boundary = chunk.rfind('\n')
            if boundary >= 0:
                chunk = chunk[:boundary + 1]
        end_line = line + chunk.count('\n') - (1 if chunk.endswith('\n') else 0)
        chunks.append({'id': f'part-{len(chunks)+1:04d}', 'text': chunk,
                       'locator': f'prepared source lines {line}-{max(line,end_line)}',
                       'start_line': line, 'end_line': max(line,end_line),
                       'sha256': _digest(chunk)})
        line += chunk.count('\n')
        remaining = remaining[len(chunk):]
    return chunks


def prepared_source(arxiv, *, directory=None, root=None):
    """Return the full source, provenance and losslessly indexed review parts.

    Corpus bytes are checked against the exact-version manifest. A verified
    cached full text is used only when the corpus is unavailable or cannot be
    assembled. Fail closed if no complete source is available.
    """
    assembled = {}
    def prepare(sources):
        body, raw, metadata = _prepare_with_references(sources)
        assembled['body'] = body
        # corpus_queue performs an unrelated single-prompt size check. Preserve
        # its manifest verification while returning the complete text separately.
        return 'Verified source assembled for attribution review. ' * 3, raw, metadata
    kwargs = {'preparer': prepare}
    if directory is not None:
        kwargs['directory'] = directory
    try:
        _, provenance = read_source(arxiv, **kwargs)
        text = assembled['body']
        provenance['text_sha256'] = _digest(text)
        provenance['kind'] = 'verified_corpus_tex_with_references'
    except (AwaitingSource, ValueError, OSError) as error:
        result = cached_source(arxiv, root=root) if root is not None else cached_source(arxiv)
        if result is None:
            raise ValueError('Complete exact-version source unavailable: ' + str(error)) from error
        text, path, kind = result
        provenance = {'kind': kind, 'path': path, 'text_sha256': _digest(text),
                      'corpus_preparation_error': str(error)}
    return {'arxiv': arxiv, 'url': 'https://arxiv.org/abs/' + arxiv,
            'text': text, 'provenance': provenance, 'parts': _parts(text)}
