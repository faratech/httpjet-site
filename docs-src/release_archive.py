"""Include per-round release measurements alongside the existing benchmark archive."""
import csv
import html
import math
import re
from pathlib import Path

COLUMNS = ('target', 'protocol', 'vhost', 'size', 'concurrency', 'keepalive',
           'rps', 'p50', 'p90', 'p99', 'max', 'failed')


def include_release_rows(out, raw, files, release):
    """Keep the old report intact and add a filterable run name for every new row."""
    folder = Path(out) / 'benchmarks' / 'data'
    receipts = sorted(folder.glob('release-v*-*.csv'), reverse=True)
    current = f'release-{release}-'
    missing = {current + kind + '.csv' for kind in ('lab', 'controls', 'loopback')} - {p.name for p in receipts}
    if missing:
        raise ValueError(f'Missing release data: {sorted(missing)}')
    columns = ''.join(f'<th>{name}</th>' for name in COLUMNS)
    if raw.count(columns) != 1 or raw.count('<tbody>') != 1:
        raise ValueError('Unexpected benchmark table structure')
    names = {filename for _, filename in files}
    rows = []
    for path in receipts:
        if not re.fullmatch(r'release-v\d+\.\d+\.\d+-\d{8}-(lab|loopback|controls|repeat)\.csv', path.name):
            raise ValueError(f'Unexpected release CSV name {path.name}')
        if path.name in names:
            raise ValueError(f'Duplicate benchmark source {path.name}')
        files.append(('/benchmarks/data/' + path.name, path.name))
        with path.open(newline='') as source:
            measurements = list(csv.DictReader(source))
        if not measurements:
            raise ValueError(f'Empty release CSV {path.name}')
        for row in measurements:
            if row['failed'] == 'SKIPPED':
                continue
            rate = float(row['rps'])
            if row['failed'] != '0' or not math.isfinite(rate) or rate <= 0:
                raise ValueError(f'Invalid measurement in {path.name}')
            fields = (row['run'] + ' · ' + row['round'], *(row[c] or '—' for c in COLUMNS))
            rows.append('<tr>' + ''.join('<td>' + html.escape(v) + '</td>' for v in fields) + '</tr>')
    raw = raw.replace(columns, '<th>run · round</th>' + columns)
    raw = raw.replace('<tr><td>', '<tr><td>Earlier runs</td><td>')
    return raw.replace('<tbody>', '<tbody>' + ''.join(rows))
