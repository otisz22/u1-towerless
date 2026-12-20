"""Per-treatment timing table for a strip test.

  python3 tools/analyze_strip_log.py log/run_raw.csv plan.csv [--list]

Reads the raw file written by u1_swaplog.py and the plan.csv written by u1_prime_experiment.py.
Median (min-max) and n per phase and treatment. Toolchanges that contain a sample gap longer than 1.5 s are left out.
"""
import csv, sys, time, statistics as st, collections
raw, planp = sys.argv[1], sys.argv[2]
R = []
allt = []
with open(raw, encoding='utf-8') as f:
    for r in csv.DictReader(f):
        try:
            t = float(r['t']); allt.append((t, r.get('state'), r.get('layer')))
            if not r['y'] or not r['layer'] or int(r['layer']) < 1: continue
            if r.get('state') not in (None, '', 'printing'): continue
            if int(r['tool']) < 0: continue
            R.append((t, int(r['tool']), float(r['x']), float(r['y']), float(r['z']), [float(r['T%d' % k]) for k in range(4)], [float(r['T%d_target' % k]) for k in range(4)]))
        except (ValueError, KeyError, TypeError): continue
hm = lambda t: time.strftime('%H:%M:%S', time.localtime(t))
gaps = [(hm(R[i][0]), round(R[i + 1][0] - R[i][0], 1)) for i in range(len(R) - 1) if R[i + 1][0] - R[i][0] > 1.5]
print('samples: %d | log: %s-%s | sample gaps longer than 1.5 s: %s' % (len(R), hm(R[0][0]), hm(R[-1][0]), gaps if gaps else 'none'))
plan = {int(r['idx']): r for r in csv.DictReader(open(planp, encoding='utf-8'))}
# runs: consecutive samples with the same active tool
runs = []; s = 0
for i in range(1, len(R) + 1):
    if i == len(R) or R[i][1] != R[s][1]: runs.append((s, i - 1)); s = i
LOW = 0.9   # below this Z the tool is printing (strips run at 0.25 mm, the lifted height is about 1.75)
U = []
for k, (a, b) in enumerate(runs):
    low = [i for i in range(a, b + 1) if R[i][4] < LOW and R[i][3] < 272]
    U.append(dict(idx=k + 1, tool=R[a][1], a=a, b=b, lo=(low[0] if low else None), hi=(low[-1] if low else None)))
print('runs (tool uses): %d | plan: %d strips' % (len(U), len(plan)))
bad = [u['idx'] for u in U if u['idx'] in plan and int(plan[u['idx']]['tool']) - 1 != u['tool']]
print('tools match the plan:', 'OK' if not bad else 'MISMATCH: %s' % bad[:12])
last_end = {}; G = collections.defaultdict(list); nolow = []
for k, u in enumerate(U):
    p = plan.get(u['idx'])
    if u['lo'] is None: nolow.append(u['idx'])
    d = dict(idx=u['idx'], swap=None, idle=None, disc=None, brush=None, t_low=None, lead=None, pr=None)
    if u['lo'] is not None:
        tool = u['tool']; t_lo = R[u['lo']][0]
        d['pr'] = R[u['hi']][0] - t_lo; d['t_low'] = R[u['lo']][5][tool]
        if k > 0 and U[k - 1]['hi'] is not None:
            pa = U[k - 1]['hi']; seg = range(pa, u['lo'])
            if max(R[i + 1][0] - R[i][0] for i in seg) <= 1.5:
                d['swap'] = t_lo - R[pa + 1][0] if pa + 1 <= u['lo'] else 0.0
                d['disc'] = sum(R[i + 1][0] - R[i][0] for i in seg if 295 <= R[i][3] <= 306)
                d['brush'] = sum(R[i + 1][0] - R[i][0] for i in seg if 306 < R[i][3] <= 327)
            j = pa
            while j > 0 and R[j][6][tool] >= 200: j -= 1
            d['lead'] = R[pa][0] - R[j][0]
        if tool in last_end and last_end[tool] is not None: d['idle'] = t_lo - last_end[tool]
    last_end[u['tool']] = R[u['hi']][0] if u['hi'] is not None else None
    u.update(d)
    if p and k > 0: G[(p['phase'], p['treatment'])].append(d)
print('strips without samples (skipped):', nolow if nolow else 'none')
def m(v, f='%.1f'):
    v = [x for x in v if x is not None]
    return '-' if not v else (f + ' (' + f + '-' + f + ') n=%d') % (st.median(v), min(v), max(v), len(v))
print('%-8s %-7s | %-24s | %-22s | %-22s | %-22s | %-18s | %s' % ('phase', 'treat.', 'toolchange s', 'at waste bin s', 'real idle s', 'preheat lead s', 'temp at start C', 'strip s'))
for key in sorted(G, key=lambda k: (k[0], k[1])):
    g = G[key]
    print('%-8s %-7s | %-24s | %-22s | %-22s | %-22s | %-18s | %s' % (key[0], key[1], m([d['swap'] for d in g]), m([d['disc'] for d in g]), m([d['idle'] for d in g], '%.0f'), m([d['lead'] for d in g], '%.0f'), m([d['t_low'] for d in g], '%.0f'), m([d['pr'] for d in g])))
cold = [(d['idx'], round(d['t_low'])) for g in G.values() for d in g if d['t_low'] is not None and d['t_low'] < 212]
print('starts below 212 C (strip, C):', sorted(cold) if cold else 'none')
if '--list' in sys.argv:
    for u in U:
        p = plan.get(u['idx'], {})
        if p.get('measured') == '1': print(u['idx'], 'T%d' % u['tool'], p.get('phase'), p.get('treatment'), '| toolchange', None if u['swap'] is None else round(u['swap'], 1), '| idle', None if u['idle'] is None else round(u['idle']), '| lead', None if u['lead'] is None else round(u['lead']), '| temp', u['t_low'])
