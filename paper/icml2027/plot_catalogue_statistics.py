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
    keyword_topics = frozen.get('topic_method') == 'title-abstract-keywords-1'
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
            row[kind + '_coverage'] = ('available_metadata' if keyword_topics else 'assessed') if key in coverage[kind] else 'unassessed'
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
        'definition': ('Distinct topics matched in available titles and abstracts of linked papers. All entries are counted; missing abstracts can reduce counts.' if keyword_topics else 'Union of positive paper-specific associations; unassessed entries excluded.'),
        'topic_method': frozen.get('topic_method'),
        'topic_summary': frozen.get('topic_summary'),
        'complete_metadata_models': sum(r.get('topic_coverage', {}).get('complete') == r.get('topic_coverage', {}).get('papers') for r in frozen['models']) if keyword_topics else None,
    }
    (HERE / 'data/catalogue_statistics.json').write_text(json.dumps(summary, indent=2) + '\n')
    plt.rcParams.update({
        'font.family': 'serif',
        'font.serif': ['STIXGeneral'],  # Times-like, bundled with Matplotlib
        'mathtext.fontset': 'stix', 'font.size': 7.5, 'axes.titlesize': 8,
        'axes.linewidth': .5, 'xtick.major.width': .5, 'ytick.major.width': .5,
        'xtick.minor.width': .4, 'xtick.major.size': 2.5, 'ytick.major.size': 2.5,
        'xtick.minor.size': 1.5, 'xtick.color': '#444444', 'ytick.color': '#444444',
        'axes.edgecolor': '#444444', 'pdf.fonttype': 42, 'svg.fonttype': 'none'})
    ink, rule = '#225ea8', '#e6e6e6'  # ink: atlas-map rank-4 tone, the SM gauge algebra
    fig, axes = plt.subplots(1, 4, figsize=(6.75, 1.72), sharey=True,
                             gridspec_kw={'wspace': .12}, layout='constrained')
    top = 3e4
    for i, ax in enumerate(axes):
        ax.set_yscale('log')
        ax.set_ylim(.4, top)
        ax.yaxis.set_major_formatter(LogFormatterMathtext(base=10))
        ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.spines[['top', 'right']].set_visible(False)
        if i:
            ax.spines['left'].set_visible(False)
            ax.tick_params(axis='y', length=0)
        for k in range(5):
            ax.axhline(10**k, color=rule, lw=.5, zorder=0)
        ax.set_axisbelow(True)

    def title(ax, letter, text):
        ax.set_title(f'({letter}) {text}', loc='left', pad=4)

    def integer_bars(ax, frequency, xs):
        ax.bar(xs, [frequency[x] for x in xs], width=.72, linewidth=0,
               color=ink)

    ax = axes[0]
    title(ax, 'a', 'Theories per paper')
    most_models = max(model_frequency)
    integer_bars(ax, model_frequency, range(1, most_models + 1))
    ax.set_xlim(.2, most_models + .8)
    ax.set_xticks([1, 10, 20, 30])

    ax = axes[1]
    title(ax, 'b', 'Papers per theory')
    bins = [(1, 1), (2, 2)] + [(2**k + 1, 2**(k + 1)) for k in range(1, most_papers.bit_length())]
    frequencies = [sum(lo <= int(m['papers']) <= hi for m in models) for lo, hi in bins]
    assert sum(frequencies) == len(models)
    # Doubling ranges, with equal fractional gaps in log coordinates.
    lefts = [(lo - .5) * ((hi + .5) / (lo - .5)) ** .14 for lo, hi in bins]
    rights = [(hi + .5) / ((hi + .5) / (lo - .5)) ** .14 for lo, hi in bins]
    ax.bar(lefts, frequencies, width=[r - l for l, r in zip(lefts, rights)], align='edge', linewidth=0,
           color=ink)
    ax.set_xscale('log')
    ax.set_xlim(.5, bins[-1][1] * 1.15)
    ax.set_xticks([10**k for k in range(len(str(bins[-1][1])))])
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())

    ax = axes[2]
    title(ax, 'c', 'Problems per theory')
    integer_bars(ax, problem_frequency, range(len(problem_ids) + 1))
    ax.set_xlim(-.8, len(problem_ids) + .8)
    ax.set_xticks([0, 4, 8, 12])

    ax = axes[3]
    title(ax, 'd', 'Mechanisms per theory')
    integer_bars(ax, mechanism_frequency, range(most_mechanisms + 1))
    ax.set_xlim(-.8, most_mechanisms + .8)
    ax.set_xticks(range(0, most_mechanisms + 1, 10))

    (HERE / 'figures').mkdir(exist_ok=True)
    for ax in axes:
        assert max(bar.get_height() for bar in ax.patches) < ax.get_ylim()[1], 'Histogram clips a bar'
    for extension in ['pdf', 'png']:
        fig.savefig(HERE / f'figures/catalogue_statistics.{extension}', dpi=300)
    plt.close(fig)
    print(f"Verified {len(papers)} linked papers and {len(models)} theories; {len(assessed)} problem-topic and {len(mechanism_covered)} mechanism-topic theories. Maxima: {most_papers} papers, {most_problems} problem types and {most_mechanisms} mechanism types.")


if __name__ == '__main__':
    main()
