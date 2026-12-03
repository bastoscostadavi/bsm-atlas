"""Tool-free extraction of theory inventories, without the annotation layer."""
from copy import deepcopy
import json
import os
import signal
import subprocess
import time

from .catalogue import ROOT, write_json
from .extraction_quality import assessment
from .harvest import (RESULT_SCHEMA, context, prompt, extracted_entries,
                      check_prompt_size, worker_command, event_usage, digest)
from .joint_harvest import read, now, schema_check

SCOPE = 'entries'
INSTRUCTIONS = '''
THEORY INVENTORY OUTPUT CONTRACT
Read the full usable paper and extract all eligible complete gauge-matter
inventories under the supplied atlas conventions. Review only the gauge–matter content of theories.
Do not assess problems, mechanisms, applications or taxonomy associations.
Return outcome (entries/skip/retry), reason, coverage
(full_text/partial_text/unusable), confidence (high/medium/low),
uncertainty_reason, and the `entries` list. Each theory object has exactly id, name,
specification_json, spacetime_json, nonempty locators and assumed_parts. The latter identifies assumed input factor IDs, zero-based matter row indices and individual representation cells, with coordinates=specification and empty lists for source-complete inventories. For reference_spectrum recipes, indices refer to the fully expanded reference plus additions. Include no annotation fields or
quotations for application claims. Identify source sections/equations/tables
in the inventory locators. Medium/low confidence requires a concrete reason
about the theory inventory. Unread field assignments require retry rather than guessed facts. Genuine Abelian charge freedom and an omitted SM Higgs sector may use the explicit, marked completion policy. Do not invent new-sector fields, multiplicities, non-Abelian representations or scalar reality.

RESOLUTION PASS: avoid repeating formal encoding failures.
- Read the exact full source again. Only source-supported complete inventories
  and the existing explicitly marked completion conventions are eligible.
  Do not invent missing multiplicities, representations or scalar reality;
  retain retry when the paper cannot establish those facts. A repeated attempt
  is not permission to weaken validation or the original admission criteria.
- The unextended SM inventory is excluded, even when its name, gravity or
  interactions change. Both explicit SM tables and R_SM with no additions are
  rejected automatically. Keep the paper and any genuine BSM inventories.
- Atlas theories are four-dimensional: use Lorentz dimension 4 and scheme
  jL_jR with exact rational spins. A higher-dimensional paper qualifies only
  through an explicitly source-specified, complete 4D effective inventory.
  Never reinterpret bulk spinors as 4D fields, invent a compactification or
  infer unspecified zero modes. If only a higher-dimensional inventory is
  supplied, return skip for dimensional scope, not retry. Preserve the paper
  and old paid results; do not publish historical bulk inventories.
- Source-complex scalars with parameter-dependent Abelian charges can have
  different real-module counts where all charges vanish. Preserve the full
  source domain: if necessary return separate exhaustive zero/nonzero branches
  with explicit constraints and unique IDs; do not drop a branch or choose an
  arbitrary benchmark. Use equality constraints for the zero branch and a
  strict bound or !=0 for a nonzero branch when supported by that domain. Code
  now verifies such explicit constraints; it still rejects unsplit families
  whose scalar count can change. Source reality and source copy counts stay
  unchanged; canonical realification is performed by the validator.
- Charge syntax uses declared integer parameters, integer constants, +, -, *,
  ** and parentheses. Constraints use ==, !=, <, <=, >, >= in separate list
  items joined by AND. Do not use LaTeX, ^, Unicode comparison symbols, division
  or interaction parameters as charge expressions. Use unique URL-slug IDs.
- Revisit explicit SM/MSSM inheritance and permitted neutral-sector spectator,
  minimal-Higgs and genuinely free-Abelian completions before concluding that
  inventory data are missing. Preserve exact assumed_parts on all added pieces.

When the paper explicitly inherits the SM or MSSM with the same gauge algebra,
use specification_json encoding {"reference_spectrum":"R_SM","additions":[...]}
or {"reference_spectrum":"R_MSSM","additions":[...]} instead of retranscribing
the inherited inventory. The recipe has exactly those two keys. Code copies
the supplied reference spectrum exactly, then adds the stated matter rows.
Use reference factor keys colour, weak_L, hypercharge and the reference's
integer hypercharge normalization. Do not include inherited rows again in
additions. The unextended SM is excluded; a full MSSM benchmark uses R_MSSM
with empty additions. An altered algebra or inherited charge assignment needs
the complete conventional specification. The fixed R_SM spectator completion
also applies to a fully specified independent SM-neutral sector without an
explicitly inherited SM. Identify that atlas convention in the reason and locators.
New gauge factors require a full specification with explicit neutral spectator
assignments, rather than this two-key recipe. A marked completion may introduce genuinely unspecified integer Abelian charges under the trusted completion policy; unread source facts and unspecified new-sector inventory remain unresolved. Portal interactions and renormalizable mass generation
are not eligibility requirements.
'''


def response_schema():
    schema = deepcopy(RESULT_SCHEMA)
    fields = {'coverage': {'type': 'string', 'enum': ['full_text', 'partial_text', 'unusable']},
              'confidence': {'type': 'string', 'enum': ['high', 'medium', 'low']},
              'uncertainty_reason': {'type': 'string'}}
    schema['properties'].update(fields)
    schema['required'].extend(fields)
    return schema


def assemble(paper, body, instructions):
    numbered = '\n'.join(f'L{i:06d}: {line}' for i, line in enumerate(body.splitlines(), 1))
    bibliography = {k: paper[k] for k in ('id', 'arxiv', 'title', 'authors') if k in paper}
    message = prompt(bibliography, numbered, instructions+'\n\n'+INSTRUCTIONS)
    check_prompt_size(message)
    return message


def validate_response(paper, result, *, legacy=False):
    """Legacy paid responses can retain their inventory without using annotations."""
    if legacy:
        result = deepcopy(result)
        for entry in result.get('entries', []):
            if isinstance(entry, dict):
                entry.pop('problems', None)
                entry.pop('mechanisms', None)
                entry.pop('completion_assumptions', None)
    schema = response_schema()
    # Saved responses from before the spacetime convention remain ingestible.
    schema['properties']['entries']['items']['required'].remove('spacetime_json')
    if legacy:
        # Preserve old paid inventories without inventing a completeness assessment.
        schema['properties']['entries']['items']['required'].remove('assumed_parts')
    schema_check(result, schema)
    if result['confidence'] in ('medium', 'low') and not result['uncertainty_reason'].strip():
        raise ValueError('Medium/low confidence requires a concrete inventory uncertainty reason')
    plain = {key: deepcopy(result[key]) for key in ('outcome', 'reason', 'entries')}
    for entry in plain['entries']:
        specification = json.loads(entry['specification_json'])
        if isinstance(specification, dict) and 'reference_spectrum' in specification:
            if (set(specification) != {'reference_spectrum', 'additions'}
                    or specification['reference_spectrum'] not in ('R_SM', 'R_MSSM')
                    or not isinstance(specification['additions'], list)):
                raise ValueError('Invalid reference-spectrum recipe')
            reference = deepcopy(read(ROOT/'atlas/reference_spectra.json')
                                 [specification['reference_spectrum']]['specification'])
            reference['matter'].extend(specification['additions'])
            entry['specification_json'] = json.dumps(reference)
    entries = extracted_entries(paper, plain)
    if result['coverage'] == 'unusable' and entries:
        raise ValueError('Unusable text cannot establish theory inventories')
    if len({entry['id'] for entry in entries}) != len(entries):
        raise ValueError('Repeated local model ID')
    return entries


def inventory_quality(row):
    quality = deepcopy(row.get('quality') or assessment(row))
    quality['automatic_flags'] = [flag for flag in quality['automatic_flags']
        if not flag.startswith('evidence:') and flag != 'unclear_association']
    quality['needs_followup'] = bool(quality['automatic_flags'])
    return quality


def run_worker(job, paper, body, provenance, instructions, config):
    job.mkdir(parents=True, exist_ok=True)
    write_json(job/'source.json', provenance)
    write_json(job/'state.json', {'state': 'running', 'scope': SCOPE, 'started': now(), 'paper': paper})
    metrics = {'provider': 'openai', 'model': config['model'], 'reasoning': config['reasoning'],
               'scope': SCOPE, 'usage': None}
    started, process = time.monotonic(), None
    try:
        message = assemble(paper, body, instructions)
        metrics.update(prompt_chars=len(message), prompt_bytes=len(message.encode()))
        (job/'prompt.txt').write_text(message)
        command = worker_command(config['executable'], job, job.parent.parent/'response.schema.json',
                                 config['model'], config['reasoning'])
        command[-1:-1] = ['-c', 'model_context_window=500000', '-c', 'model_auto_compact_token_limit=475000']
        with (job/'events.jsonl').open('w') as stdout, (job/'stderr.txt').open('w') as stderr:
            process = subprocess.Popen(command, cwd=job, stdin=subprocess.PIPE, stdout=stdout,
                stderr=stderr, text=True, encoding='utf-8', start_new_session=True)
            try:
                process.communicate(message, timeout=config['timeout'])
            except BaseException:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                raise
        if process.returncode:
            diagnostic = (job/'stderr.txt').read_text(errors='replace')[-1500:]
            for line in (job/'events.jsonl').read_text(errors='replace').splitlines():
                try:
                    event = json.loads(line)
                    if event.get('type') in ('error', 'turn.failed'):
                        diagnostic = str(event.get('message', event.get('error', event)))[:1500]
                except ValueError:
                    pass
            raise RuntimeError('Worker exited '+str(process.returncode)+': '+diagnostic)
        result = read(job/'result.json')
        try:
            entries = validate_response(paper, result)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            # Preserve the paid structured candidate for a later mechanical
            # repair; it is not accepted or applied until validation succeeds.
            write_json(job/'validation-failure.json', {'error': str(error), 'result': result})
            row = {'state': 'invalid', 'reason': str(error), 'paper': paper, 'infrastructure': False}
            row['quality'] = assessment(row, result)
            return row
        row = {key: result[key] for key in ('outcome', 'coverage', 'reason', 'confidence', 'uncertainty_reason')}
        row.update(state='retry' if result['outcome'] == 'retry' else 'ready', scope=SCOPE,
                   paper=paper, entries=entries, result_sha256=digest((job/'result.json').read_bytes()),
                   infrastructure=False)
        row['quality'] = assessment(row, result)
        return row
    except subprocess.TimeoutExpired as error:
        row = {'state': 'retry', 'category': 'worker_timeout', 'reason': str(error),
               'paper': paper, 'infrastructure': False}
        row['quality'] = assessment(row)
        return row
    except Exception as error:
        row = {'state': 'retry', 'reason': str(error), 'paper': paper,
               'infrastructure': process is not None}
        row['quality'] = assessment(row)
        return row
    finally:
        if (job/'events.jsonl').exists():
            metrics['usage'] = event_usage(job/'events.jsonl')
        metrics.update(elapsed_seconds=round(time.monotonic()-started, 3), finished=now())
        write_json(job/'metrics.json', metrics)
