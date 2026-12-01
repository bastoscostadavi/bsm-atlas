#!/usr/bin/env python3
"""Plot saved, hash-pinned statistics from the published atlas snapshot.

Run prepare_catalogue_snapshot.py to refresh the saved structural and annotation
inputs. Replotting uses those inputs alone, without model calls or atlas writes.
"""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import os
import re
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', '/tmp/bsm-atlas-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import LogFormatterMathtext

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def main():
    input_path = HERE / 'data/catalogue_statistics_inputs.json'
    frozen = json.loads(input_path.read_text())
    census = json.loads((HERE / 'census.json').read_text())
    inputs = {str(input_path.relative_to(ROOT)): sha256(input_path.read_bytes()).hexdigest(),
              'paper/icml2027/census.json': sha256((HERE / 'census.json').read_bytes()).hexdigest(),
              **frozen['input_sha256']}
    descriptor = frozen['snapshot']
    assert census['source_sha256'] == descriptor['sources']['catalogue.json']['sha256']
    models = [{k: v for k, v in row.items() if k in ['model_id', 'name', 'papers']}
              for row in frozen['models']]
    papers = [{k: v for k, v in row.items() if k != 'entry_ids'} for row in frozen['papers']]
    model_ids = {row['model_id'] for row in models}
    paper_entries = {row['paper_id']: set(row['entry_ids']) for row in frozen['papers']}
    reverse = defaultdict(set)
    for row in frozen['models']:
        assert row['papers'] == len(row['paper_ids']) == len(set(row['paper_ids']))
        for key in row['paper_ids']:
            reverse[key].add(row['model_id'])
    assert dict(reverse) == paper_entries
    assert len(models) == census['counts']['entries']
    assert len(papers) == census['counts']['linkedPapers']
    assert sum(p['models'] for p in papers) == sum(m['papers'] for m in models) == census['counts']['paperLinks']
    annotation_counts, taxonomies, coverage = {}, {}, {}
    for kind in ['problems', 'mechanisms']:
        terms = {t['id'] for t in frozen['taxonomies'][kind]}
        covered = {row['model_id'] for row in frozen['models'] if row[kind + '_ids'] is not None}
        assert covered <= model_ids
        taxonomies[kind] = terms
        coverage[kind] = covered
        annotation_counts[kind] = {}
        for row in frozen['models']:
            ids = row[kind + '_ids']
            if ids is not None:
                assert set(ids) <= terms and len(ids) == len(set(ids))
                annotation_counts[kind][row['model_id']] = len(ids)
    problem_ids, mechanism_ids = taxonomies['problems'], taxonomies['mechanisms']
    problem_counts, mechanism_counts = annotation_counts['problems'], annotation_counts['mechanisms']
    mechanism_covered = coverage['mechanisms']
    assessed = [m for m in models if m['model_id'] in coverage['problems']]
    model_frequency = Counter(p['models'] for p in papers)
    problem_frequency = Counter(problem_counts.values())
    mechanism_frequency = Counter(mechanism_counts.values())
    assert len(problem_ids) == 13 and len(mechanism_ids) == 31
    assert sum(problem_frequency.values()) == len(assessed)
    assert sum(mechanism_frequency.values()) == len(mechanism_covered)

    def save_csv(name, rows):
        with (HERE / 'data' / name).open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    save_csv('catalogue_models_per_paper.csv', papers)
    connections = []
    for model in models:
        row = dict(model)
        for kind in ['problems', 'mechanisms']:
            key = model['model_id']
            row[kind + '_coverage'] = 'assessed' if key in coverage[kind] else 'unassessed'
            row[kind] = annotation_counts[kind].get(key, '')
        connections.append(row)
    save_csv('catalogue_connections_per_model.csv', connections)
    most_papers = max(m['papers'] for m in models)
    most_problems = max(problem_counts.values())
    most_mechanisms = max(mechanism_counts.values())
    summary = {
        'catalogue_sha256': census['source_sha256'],
        'published_release': descriptor['tag'],
        'snapshot_access_date': frozen['snapshot_access_date'],
        'input_sha256': inputs,
        'problem_ids': sorted(problem_ids), 'problem_count': len(problem_ids),
        'linked_papers': len(papers), 'model_entries': len(models),
        'paper_links': census['counts']['paperLinks'],
        'assessed_models': len(assessed), 'unassessed_models': len(models) - len(assessed),
        'models_per_paper_histogram': dict(sorted(model_frequency.items())),
        'papers_per_model_histogram': dict(sorted(Counter(m['papers'] for m in models).items())),
        'maximum_models_per_paper': max(model_frequency),
        'most_models_papers': [p for p in papers if p['models'] == max(model_frequency)],
        'maximum_papers_per_model': most_papers,
        'most_papers_models': [{'id': m['model_id'], 'name': m['name']} for m in models if m['papers'] == most_papers],
        'problems_histogram': dict(sorted(problem_frequency.items())),
        'maximum_problems_per_model': most_problems,
        'most_problems_models': [{'id': m['model_id'], 'name': m['name']} for m in assessed if problem_counts[m['model_id']] == most_problems],
        'mechanism_ids': sorted(mechanism_ids), 'mechanism_count': len(mechanism_ids),
        'mechanism_assessed_models': len(mechanism_covered),
        'mechanism_unassessed_models': len(models) - len(mechanism_covered),
        'mechanisms_histogram': dict(sorted(mechanism_frequency.items())),
        'maximum_mechanisms_per_model': most_mechanisms,
        'most_mechanisms_models': [{'id': m['model_id'], 'name': m['name']} for m in models if mechanism_counts.get(m['model_id']) == most_mechanisms],
        'definition': 'Union of positive paper-specific associations in the active website snapshot, including evidence flags; not numbers of solved problems or simultaneous mechanisms. Each annotation histogram excludes its own unassessed models.',
    }
    (HERE / 'data/catalogue_statistics.json').write_text(json.dumps(summary, indent=2) + '\n')
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9.5,
                         'axes.titlesize': 10, 'pdf.fonttype': 42, 'svg.fonttype': 'none'})
    blue, orange = '#345d81', '#bd5217'
    fig, axes = plt.subplots(2, 2, figsize=(7.1, 6.25), layout='constrained')
    for ax in axes.flat:
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=.18)
        ax.set_axisbelow(True)
        ax.set_ylabel('Number of entries')
    for ax in axes.flat:
        ax.set_yscale('log')
        ax.set_ylim(bottom=.7)
    ax = axes[0, 0]
    ax.set_title('(a) Models in a paper', loc='left')
    xs = range(1, max(model_frequency) + 1)
    ax.bar(xs, [model_frequency[x] for x in xs], width=.8,
           color=[orange if x == max(model_frequency) else blue for x in xs])
    ax.set(xlabel='Model entries per linked paper', ylabel='Number of papers', xlim=(.25, max(model_frequency) + 1), ylim=(.7, max(model_frequency.values()) * 1.7))
    ax.set_xticks(sorted({1, max(model_frequency)} | {x for x in range(5, max(model_frequency), 5) if max(model_frequency) - x >= 4}))
    paper_label = ('QCD axion review' if summary['most_models_papers'][0]['arxiv'].startswith('2003.01100')
                   else summary['most_models_papers'][0]['arxiv'])
    ax.annotate(f'{paper_label}\n{max(model_frequency)} entries', xy=(max(model_frequency), model_frequency[max(model_frequency)]), xytext=(.68, .72),
                textcoords='axes fraction', ha='center', color=orange,
                arrowprops={'arrowstyle': '->', 'color': orange})
    ax = axes[0, 1]
    ax.set_title('(b) Papers about a model', loc='left')
    bins = [(1, 1), (2, 2)] + [(2**k + 1, 2**(k + 1)) for k in range(1, most_papers.bit_length())]
    frequencies = [sum(lo <= int(m['papers']) <= hi for m in models) for lo, hi in bins]
    bin_centres = [((lo - .5) * (hi + .5)) ** .5 for lo, hi in bins]
    # Leave equal fractional gaps in log coordinates between integer-count bins.
    bin_lefts = [(lo - .5) * ((hi + .5) / (lo - .5)) ** .1 for lo, hi in bins]
    bin_rights = [(hi + .5) / ((hi + .5) / (lo - .5)) ** .1 for lo, hi in bins]
    assert sum(frequencies) == len(models)
    ax.bar(bin_lefts, frequencies, width=[right - left for left, right in zip(bin_lefts, bin_rights)], align='edge',
           color=[orange if lo <= most_papers <= hi else blue for lo, hi in bins])
    ax.set_ylim(.7, max(frequencies) * 1.7)
    ax.set_xscale('log')
    ax.set_xlim(.5, bins[-1][1] * 1.08)
    ax.set_xticks([10**k for k in range(len(str(bins[-1][1])))])
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.set_xlabel('Linked papers per entry')
    leader = summary['most_papers_models'][0]['name']
    ax.annotate(f'{leader}\n{most_papers:,} papers', xy=(bin_centres[-1], frequencies[-1]), xytext=(.65, .72),
                textcoords='axes fraction', ha='center', color=orange,
                arrowprops={'arrowstyle': '->', 'color': orange})
    ax = axes[1, 0]
    ax.set_title('(c) Connections to BSM problems', loc='left')
    xs = range(len(problem_ids) + 1)
    ax.bar(xs, [problem_frequency[x] for x in xs], width=.8,
           color=[orange if x == most_problems else blue for x in xs])
    ax.set(xlabel='Distinct problem types per entry', xlim=(-.7, 13.7))
    ax.set_ylim(.7, max(problem_frequency.values()) * 1.7)
    ax.set_xticks(range(0, 14, 2))
    leader = summary['most_problems_models'][0]['name'] if len(summary['most_problems_models']) == 1 else 'Maximum'
    ax.annotate(f'{leader}\n{most_problems} linked types', xy=(most_problems, problem_frequency[most_problems]),
                xytext=(.65, .60), textcoords='axes fraction', ha='center', color=orange,
                arrowprops={'arrowstyle': '->', 'color': orange})
    ax = axes[1, 1]
    ax.set_title('(d) Connections to BSM mechanisms', loc='left')
    xs = range(most_mechanisms + 1)
    ax.bar(xs, [mechanism_frequency[x] for x in xs], width=.8,
           color=[orange if x == most_mechanisms else blue for x in xs])
    ax.set(xlabel='Distinct mechanism types per entry',
           xlim=(-.7, most_mechanisms + .7), ylim=(.7, max(mechanism_frequency.values()) * 1.7))
    ax.set_xticks(sorted(set(range(0, most_mechanisms + 1, 4)) | {most_mechanisms}))
    leader = summary['most_mechanisms_models'][0]['name'] if len(summary['most_mechanisms_models']) == 1 else 'Maximum'
    ax.annotate(f'{leader}\n{most_mechanisms} linked types',
                xy=(most_mechanisms, mechanism_frequency[most_mechanisms]), xytext=(.66, .60),
                textcoords='axes fraction', ha='center', color=orange,
                arrowprops={'arrowstyle': '->', 'color': orange})
    (HERE / 'figures').mkdir(exist_ok=True)
    for ax in axes.flat:
        assert max(bar.get_height() for bar in ax.patches) < ax.get_ylim()[1], 'Histogram clips a bar'
    for extension in ['pdf', 'png']:
        fig.savefig(HERE / f'figures/catalogue_statistics.{extension}', dpi=200)
    plt.close(fig)
    print(f"Verified {len(papers)} linked papers and {len(models)} entries; {len(assessed)} problem-assessed and {len(mechanism_covered)} mechanism-assessed entries. Maxima: {most_papers} papers, {most_problems} problem types and {most_mechanisms} mechanism types.")


if __name__ == '__main__':
    main()
