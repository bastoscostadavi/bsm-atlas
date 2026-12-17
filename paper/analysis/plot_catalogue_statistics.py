#!/usr/bin/env python3
"""Plot saved, hash-pinned statistics from the published atlas snapshot.

Run prepare_catalogue_snapshot.py to refresh the saved structural and annotation
inputs. The joint topic counts also use the pinned title and abstract metadata.
"""
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
import os
import sys
from pathlib import Path
from statistics import median

os.environ.setdefault('MPLCONFIGDIR', '/tmp/bsm-atlas-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import LogFormatterMathtext, NullLocator, PercentFormatter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def topic_breadth(frozen):
    """Distinguish topics matched across papers from topics in a single paper."""
    sys.path.insert(0, str(ROOT))
    from bsm_atlas.topics import compile_terms, matches

    empirical = {t['id'] for t in frozen['taxonomies']['problems']
                 if t['category_id'] == 'empirical_incompleteness'}
    assert len(empirical) == 3
    dictionary = (HERE / 'data/topic-keywords.json').read_bytes()
    metadata = (ROOT / 'atlas/topic-metadata.json.gz').read_bytes()
    assert sha256(dictionary).hexdigest() == frozen['dictionary_sha256']
    assert sha256(metadata).hexdigest() == frozen['metadata_sha256']
    records = json.loads(gzip.decompress(metadata))['papers']
    terms = compile_terms(json.loads(dictionary))
    subset = {'problems': [(k, v) for k, v in terms['problems'] if k in empirical]}
    # Use the same title-only fallback as the original website index.
    found = {}
    for paper in frozen['papers']:
        pid = paper['paper_id']
        record = records.get(pid)
        if record is None or record['arxiv'] != paper.get('arxiv'):
            record = {'title': paper['title']}
        found[pid] = set(matches(record, subset)['problems'])

    breadth = Counter()
    joint = {p for p, topics in found.items() if topics == empirical}
    same_paper = 0
    for row in frozen['models']:
        topics = set().union(*(found[p] for p in row['paper_ids']))
        assert topics == empirical.intersection(row['problems_ids'])
        breadth[len(topics)] += 1
        same_paper += not joint.isdisjoint(row['paper_ids'])
    return {
        'empirical_topics': sorted(empirical),
        'theories_by_empirical_topic_count': dict(sorted(breadth.items())),
        'papers_matching_all_empirical_topics': len(joint),
        'theories_matching_all_in_one_paper': same_paper,
        'exactly_one_problem_and_one_mechanism': sum(
            len(r['problems_ids']) == len(r['mechanisms_ids']) == 1 for r in frozen['models']),
    }


def landscape(rows, paper_entries, atlas_map, census):
    """Reproduce Section 4 from the same links, dates and spectra as the atlas map."""
    chart = atlas_map['chart']
    entries = chart['entries']
    years = atlas_map['values']['firstYears']
    links = {row['model_id']: set(row['paper_ids']) for row in rows}
    assert len(links) == len(entries) and set(links) == {e['id'] for e in entries}
    assert all(len(links[e['id']]) == e['referenceCount'] for e in entries)
    single = {key for key, ids in links.items() if len(ids) == 1}

    # Count distinct papers in each prefix, even when several theories share a paper.
    ranking = sorted(links, key=lambda key: len(links[key]), reverse=True)  # Stable in catalogue order.
    seen, cumulative = set(), []
    for key in ranking:
        seen.update(links[key])
        cumulative.append(len(seen))
    assert seen == set(paper_entries)

    cohorts = defaultdict(Counter)
    spectra = defaultdict(set)
    for entry, year in zip(entries, years, strict=True):
        assert isinstance(year, int)
        cohort = cohorts[year]
        cohort['theories'] += 1
        cohort['one_paper'] += int(entry['id'] in single)
        spectra[entry['coreId']].update(links[entry['id']])
    assert len(spectra) == census['counts']['cores']
    assert sum(c['one_paper'] for c in cohorts.values()) == len(single)
    early = sum((c for y, c in cohorts.items() if y <= 2000), Counter())

    # One observation per theory here. A paper with several such theories recurs.
    largest = max(map(len, paper_entries.values()))
    sole_papers = [next(iter(links[key])) for key in single]
    sizes = [len(paper_entries[p]) for p in sole_papers]
    sm = next(x for x in census['semisimple_algebras'] if x['algebra'] == 'su(3) ⊕ su(2)')
    return {
        'one_paper_theories': len(single),
        'distinct_sole_papers': len(set(sole_papers)),
        'one_paper_by_paper_size': dict(sorted(Counter(sizes).items())),
        'median_theories_in_sole_paper': median(sizes),
        'sole_paper_at_least': {n: sum(size >= n for size in sizes) for n in (2, 5, 10)},
        'most_theories_in_one_paper': [
            {'paper_id': p, 'theories': len(ids), 'one_paper': len(single & ids)}
            for p, ids in paper_entries.items() if len(ids) == largest],
        'top_n_distinct_papers': {n: cumulative[n-1] for n in (1, 5, 10, 50, 100) if n <= len(links)},
        'earliest_linked_year': dict(sorted(cohorts.items())),
        'earliest_through_2000': early,
        'one_paper_semisimple_spectra': sum(len(ids) == 1 for ids in spectra.values()),
        'sm_semisimple_reduction': sm['entries'] - sm['cores'],
    }, cumulative


def main():
    input_path = HERE / 'data/catalogue_statistics_inputs.json'
    frozen = json.loads(input_path.read_text())
    census = json.loads((HERE / 'census.json').read_text())
    inputs = {str(input_path.relative_to(ROOT)): sha256(input_path.read_bytes()).hexdigest(),
              'paper/analysis/census.json': sha256((HERE / 'census.json').read_bytes()).hexdigest(),
              **frozen['input_sha256']}
    map_path = HERE / 'data/atlas_map_inputs.json.gz'
    map_bytes = map_path.read_bytes()
    inputs[str(map_path.relative_to(ROOT))] = sha256(map_bytes).hexdigest()
    atlas_map = json.loads(gzip.decompress(map_bytes))
    descriptor = frozen['snapshot']
    keyword_topics = frozen.get('topic_method') == 'title-abstract-keywords-1'
    assert census['source_sha256'] == descriptor.get('abelian_basis_consolidation', {}).get(
            'catalogue_sha256', descriptor['sources']['catalogue.json']['sha256'])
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
    stats, cumulative = landscape(frozen['models'], paper_entries, atlas_map, census)
    if keyword_topics:
        stats['topic_breadth'] = topic_breadth(frozen)
        inputs['atlas/topic-metadata.json.gz'] = frozen['metadata_sha256']
        inputs['paper/analysis/data/topic-keywords.json'] = frozen['dictionary_sha256']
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
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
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
        'landscape': stats,
        'catalogue_sha256': census['source_sha256'],
        'source_release': descriptor['tag'],
        'abelian_basis_consolidation': descriptor.get('abelian_basis_consolidation'),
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
    ink, rule, accent = '#225ea8', '#dedede', '#ad4228'
    fig, axes = plt.subplots(1, 4, figsize=(6.75, 1.78))
    fig.subplots_adjust(left=.052, right=.986, top=.86, bottom=.225, wspace=.35)
    for ax in axes:
        ax.spines[['top', 'right']].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis='y', color=rule, lw=.45)
        ax.tick_params(labelsize=7, pad=2)
        ax.xaxis.set_minor_locator(NullLocator())
    for ax in axes[:2]:
        ax.set_yscale('log')
        ax.set_ylim(.45, 3e4)
        ax.set_yticks([10**k for k in range(5)])
        ax.yaxis.set_major_formatter(LogFormatterMathtext(base=10))
        ax.yaxis.set_minor_locator(NullLocator())
    for ax in axes[2:]:
        ax.set_ylim(0, 1.04)
        ax.set_yticks([0, .25, .5, .75, 1])
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))

    ax = axes[0]
    ax.set_title('(a) Papers', loc='left', pad=5)
    ax.set_xlabel('Theories per paper', labelpad=1)
    ax.bar(list(model_frequency), list(model_frequency.values()), width=.84,
           linewidth=0, color=ink)
    ax.set_xlim(.2, max(model_frequency) + 1)
    ax.set_xticks([1, 25, 50, 75, 99])

    ax = axes[1]
    ax.set_title('(b) Theories', loc='left', pad=5)
    ax.set_xlabel('Papers per theory', labelpad=1)
    bins = [(1, 1), (2, 2)] + [(2**k + 1, 2**(k + 1)) for k in range(1, most_papers.bit_length())]
    frequencies = [sum(lo <= m['papers'] <= hi for m in models) for lo, hi in bins]
    assert sum(frequencies) == len(models)
    # Leave equal fractional gaps in log coordinates.
    lefts = [(lo - .5) * ((hi + .5) / (lo - .5)) ** .14 for lo, hi in bins]
    rights = [(hi + .5) / ((hi + .5) / (lo - .5)) ** .14 for lo, hi in bins]
    ax.bar(lefts, frequencies, width=[r - l for l, r in zip(lefts, rights)], align='edge',
           linewidth=0, color=ink)
    ax.set_xscale('log')
    ax.set_xlim(.5, bins[-1][1] * 1.15)
    ax.set_xticks([10**k for k in range(len(str(bins[-1][1])))])
    ax.xaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.xaxis.set_minor_locator(NullLocator())

    ax = axes[2]
    ax.set_title('(c) Share of papers', loc='left', pad=5)
    ax.set_xlabel('Top $N$ theories', labelpad=1)
    ax.set_xscale('log')
    ax.plot(range(1, len(cumulative) + 1), [n / len(papers) for n in cumulative],
            color=ink, lw=1.2)
    ax.set_xlim(1, len(cumulative))
    ax.set_xticks([1, 10, 100, 1000, 10000])
    ax.xaxis.set_minor_locator(NullLocator())
    frac = cumulative[9] / len(papers)
    ax.vlines(10, 0, frac, colors=accent, lw=.65, linestyles='dashed')
    ax.plot(10, frac, 'o', color=accent, ms=3.3)
    ax.annotate(f'{frac:.1%}', (10, frac), xytext=(4, -10),
                textcoords='offset points', color=accent, fontsize=7.5)

    ax = axes[3]
    ax.set_title('(d) One paper only', loc='left', pad=5)
    ax.set_xlabel('Earliest linked year', labelpad=1)
    cohorts = defaultdict(Counter)
    for year, counts in stats['earliest_linked_year'].items():
        cohorts[max(1992, year)].update(counts)
    ax.plot(list(cohorts), [c['one_paper'] / c['theories'] for c in cohorts.values()],
            color=ink, lw=.8, marker='o', ms=1.8)
    ax.set_xlim(1991, max(cohorts) + 1)
    ax.set_xticks([1992, 2000, 2008, 2016, 2024])
    ax.set_xticklabels(['≤1992', '2000', '2008', '2016', '2024'])

    outputs = {'pdf': HERE.parent / 'icml2027/figures', 'png': HERE / 'figures'}
    for directory in outputs.values():
        directory.mkdir(exist_ok=True)
    for ax in axes[:2]:
        assert max(bar.get_height() for bar in ax.patches) < ax.get_ylim()[1], 'Histogram clips a bar'
    for extension, directory in outputs.items():
        fig.savefig(directory / f'catalogue_statistics.{extension}', dpi=300)
    plt.close(fig)

    # Count each theory once per panel. Zero matched topics is a measured
    # category, unlike empty bins at the high end of the mechanism scale.
    fig, axes = plt.subplots(1, 2, figsize=(3.25, 1.48), sharey=True,
                             gridspec_kw={'width_ratios': [1, 1.28]})
    fig.subplots_adjust(left=.154, right=.987, top=.945, bottom=.231, wspace=.14)
    for ax, frequency, terms, title, ticks in (
            (axes[0], problem_frequency, problem_ids, 'Problems per theory', [0, 3, 6, 9, 12]),
            (axes[1], mechanism_frequency, mechanism_ids, 'Mechanisms per theory', range(0, 31, 5))):
        assert sum(frequency.values()) == len(models)
        xs = sorted(frequency)
        ax.set_axisbelow(True)
        ax.grid(axis='y', color=rule, lw=.45)
        ax.spines[['top', 'right']].set_visible(False)
        ax.set_yscale('log')
        ax.set_ylim(.45, 1.6e4)
        ax.set_yticks([10**k for k in range(5)])
        ax.yaxis.set_major_formatter(LogFormatterMathtext(base=10))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.bar(xs, [frequency[x] for x in xs], width=.79, linewidth=0, color=ink)
        ax.set_xlim(-.8, len(terms) + .8)
        ax.set_xticks(ticks)
        ax.tick_params(labelsize=7, pad=2)
        ax.set_xlabel(title, labelpad=1.5)
    axes[0].set_ylabel('Theories', labelpad=1.5)
    axes[1].spines['left'].set_visible(False)
    axes[1].tick_params(axis='y', length=0)
    for extension, directory in outputs.items():
        fig.savefig(directory / f'topic_counts.{extension}', dpi=300)
    plt.close(fig)
    print(f"Verified {len(papers)} linked papers and {len(models)} entries; {len(assessed)} problem-topic and {len(mechanism_covered)} mechanism-topic entries. Maxima: {most_papers} papers, {most_problems} problem types and {most_mechanisms} mechanism types.")


if __name__ == '__main__':
    main()
