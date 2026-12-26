"""Le réseau d'Île-de-France pour l'appli : lignes, stations, parcours et départs de chaque jour, tracés, à partir des horaires officiels
(GTFS d'Île-de-France Mobilités, licence ODbL). Tout est réduit à de petits fichiers JSON lus par src/france/reseau.ts.

  reseau.json      lignes, stations, quais et parcours du métro, RER, trains, trams, funiculaire et câble
  bus.json         la même chose pour les bus
  jours/J.json     départs du jour J : pour chaque parcours, les heures de départ (en dizaines de secondes, écarts successifs)
  traces/L.json    tracé de la ligne L pour chaque parcours (degrés × 100 000, écarts successifs)
Usage : python3 reseau-idf.py <IDFM-gtfs.zip> <sortie>"""
import sys, zipfile, json, pathlib, collections, datetime, os
import polars as pl, numpy as np
Z, OUT = sys.argv[1], pathlib.Path(sys.argv[2]); (OUT / 'jours').mkdir(parents=True, exist_ok=True); (OUT / 'traces').mkdir(exist_ok=True); T = pathlib.Path('gtfs'); zipfile.ZipFile(Z).extractall(T)
lit = lambda n, **k: pl.read_csv(T / n, infer_schema_length=0, encoding='utf8', **k); ecrit = lambda f, d: ((OUT / f).write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':'))), print(f, round((OUT / f).stat().st_size / 1e6, 2), 'Mo', flush=True))
ag = dict(lit('agency.txt').select('agency_id', 'agency_name').iter_rows()); rt = {r['route_id']: r for r in lit('routes.txt').to_dicts()}; st = {s['stop_id']: s for s in lit('stops.txt').to_dicts()}
def mode(r):
    t, a, c = r['route_type'], ag.get(r['agency_id'], ''), r['route_short_name']
    return {'1': 'metro', '0': 'tram', '7': 'funiculaire', '6': 'cable'}.get(t) or ('rer' if t == '2' and c in 'ABCDE' and len(c) == 1 else 'train' if t == '2' else 'nuit' if c.startswith('N') and c[1:].isdigit() else 'bus')
trips = lit('trips.txt').select('route_id', 'service_id', 'trip_id', pl.col('trip_headsign').fill_null(''), pl.col('direction_id').fill_null('0'), pl.col('shape_id').fill_null('')).with_row_index('i'); print(trips.height, 'courses', flush=True)
sec = lambda c: (pl.col(c).str.splitn(':', 3).struct.field('field_0').cast(pl.Int32) * 3600 + pl.col(c).str.splitn(':', 3).struct.field('field_1').cast(pl.Int32) * 60 + pl.col(c).str.splitn(':', 3).struct.field('field_2').cast(pl.Int32))
H = (pl.scan_csv(T / 'stop_times.txt', infer_schema_length=0).select('trip_id', 'arrival_time', 'departure_time', 'stop_id', pl.col('stop_sequence').cast(pl.Int32), pl.col('pickup_type').fill_null('0').cast(pl.UInt8), pl.col('drop_off_type').fill_null('0').cast(pl.UInt8))
     .with_columns(sec('arrival_time').alias('a'), sec('departure_time').alias('d')).join(trips.lazy().select('trip_id', 'i'), on='trip_id').select('i', 'stop_sequence', 'stop_id', 'a', 'd', 'pickup_type', 'drop_off_type').collect().sort('i', 'stop_sequence'))
H = H.with_columns(pl.coalesce('a', 'd').alias('a'), pl.coalesce('d', 'a').alias('d')); vides = H['a'].null_count(); H = H.with_columns(pl.col('a').interpolate().over('i').round().cast(pl.Int32), pl.col('d').interpolate().over('i').round().cast(pl.Int32)); H = H.filter(pl.col('a').is_not_null().all().over('i') & (pl.len().over('i') > 1)); print(H.height, 'passages,', vides, 'sans heure', flush=True)
sid = {s: k for k, s in enumerate(st)}; ii, ss, aa, dd, pu, do = H['i'].to_numpy(), H['stop_id'].replace_strict(sid, return_dtype=pl.Int32).to_numpy(), H['a'].to_numpy(), H['d'].to_numpy(), H['pickup_type'].to_numpy(), H['drop_off_type'].to_numpy(); noms = list(st); del H
deb = np.flatnonzero(np.r_[True, ii[1:] != ii[:-1]]); fin = np.r_[deb[1:], len(ii)]; route = trips['route_id'].to_list(); serv = trips['service_id'].to_list(); tete = trips['trip_headsign'].to_list(); sens = trips['direction_id'].to_list(); shp = trips['shape_id'].to_list()
r10 = lambda v: np.round(np.asarray(v) / 10).astype(np.int64)
M = {}; C = collections.defaultdict(list)                                   # parcours → numéro ; (parcours, service) → départs
for a, b in zip(deb, fin):
    t = ii[a]; h0 = dd[a]; q = (route[t], sens[t], tete[t], ss[a:b].tobytes(), r10(aa[a:b] - h0).tobytes(), r10(dd[a:b] - h0).tobytes(), (pu[a:b] * 2 + do[a:b] % 2).tobytes()); k = M.get(q)
    if k is None: k = M[q] = len(M); C[k, 'forme'] = shp[t]
    C[k, serv[t]].append(int(round(h0 / 10)))
print(len(M), 'parcours', flush=True)
# ---------- jours ----------
cal = {c['service_id']: c for c in lit('calendar.txt').to_dicts()}; exc = collections.defaultdict(dict)
for c in lit('calendar_dates.txt').to_dicts(): exc[c['service_id']][c['date']] = c['exception_type']
JN = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']; d0 = min(c['start_date'] for c in cal.values()); d1 = max(c['end_date'] for c in cal.values()); D = lambda s: datetime.date(int(s[:4]), int(s[4:6]), int(s[6:])); jours = [D(d0) + datetime.timedelta(n) for n in range((D(d1) - D(d0)).days + 1)]
def actif(s, j): k = j.strftime('%Y%m%d'); e = exc.get(s, {}).get(k); c = cal.get(s); return e == '1' if e else bool(c and c['start_date'] <= k <= c['end_date'] and c[JN[j.weekday()]] == '1')
# ---------- lignes, stations, parcours : ferré d'un côté, bus de l'autre ----------
ORD = {'metro': 0, 'rer': 1, 'train': 2, 'tram': 3, 'cable': 4, 'funiculaire': 5, 'bus': 6, 'nuit': 7}; cle = lambda k: (ORD[mode(rt[k])], [int(x) if x.isdigit() else 0 for x in [''.join(ch for ch in rt[k]['route_short_name'] if ch.isdigit())]], rt[k]['route_short_name'])
par = collections.defaultdict(list)
for q, k in M.items(): par[q[0]].append((k, q))
lignes = sorted(par, key=cle); FERRE = [l for l in lignes if ORD[mode(rt[l])] < 6]; BUS = [l for l in lignes if ORD[mode(rt[l])] >= 6]; num = {}
def code(v):                                                               # une petite durée → un caractère ; les grandes en trois
    o = []
    for x in v:
        x = max(0, int(x))
        if x <= 90: c = x + 35; o.append(chr(c + (c >= 92)))
        else: x = min(x, 8099); o.append('!' + ''.join(chr(c + (c >= 92)) for c in (x // 90 + 35, x % 90 + 35)))
    return ''.join(o)
def paquet(L, f, u):
    """u : unité des durées en dizaines de secondes (1 pour le ferré, 6 pour les bus : la minute)."""
    G, Q, E, LG, SU, MO = {}, {}, {}, [], {}, []; tt = lambda s: E.setdefault(s, len(E))
    def quai(s):
        x = st[noms[s]]; p = x.get('parent_station') or x['stop_id']; g = st.get(p, x)
        if s not in Q: G.setdefault(p, (len(G), g)); Q[s] = (len(Q), G[p][0], x)
        return Q[s][0]
    for li, l in enumerate(L):
        r = rt[l]; LG.append([l.replace('IDFM:', ''), mode(r), r['route_short_name'], r['route_long_name'], r['route_color'] or '888888', r['route_text_color'] or 'FFFFFF', ag.get(r['agency_id'], '')])
        for k, q in par[l]:
            num[k] = len(MO); s, a, d = np.frombuffer(q[3], ss.dtype), np.frombuffer(q[4], np.int64), np.frombuffer(q[5], np.int64); p = np.frombuffer(q[6], np.uint8); su = SU.setdefault((li, int(q[1] or 0), tuple(quai(x) for x in s.tolist()), tuple(p.tolist()) if p.any() else ()), len(SU))
            a_, d_ = np.round(a / u).astype(int), np.round(d / u).astype(int); a_[0] = min(a_[0], 0); arr = np.diff(np.maximum(a_, 0), prepend=0) if u > 1 else np.r_[0, a_[1:] - d_[:-1]]; MO.append([su, tt(q[2]), code(arr)] + ([code(d_ - np.maximum(a_, 0))] if u == 1 else []))
    ecrit(f, {'du': jours[0].isoformat(), 'au': jours[-1].isoformat(), 'unite': u * 10, 'lignes': LG, 'gares': [[g['stop_name'], round(float(g['stop_lon']), 5), round(float(g['stop_lat']), 5), g['stop_id'].replace('IDFM:', '')] for _, g in G.values()], 'quais': [[gi, round(float(x['stop_lon']), 5), round(float(x['stop_lat']), 5), x['stop_id'].replace('IDFM:', '')] + ([x['platform_code']] if x.get('platform_code') else []) for _, gi, x in Q.values()], 'tetes': list(E), 'suites': [[a, b, list(c)] + ([list(p)] if p else []) for a, b, c, p in SU], 'motifs': MO}); print(f, len(LG), 'lignes', len(G), 'stations', len(Q), 'quais', len(SU), 'suites', len(MO), 'parcours'); return {s: v[0] for s, v in Q.items()}
QF = paquet(FERRE, 'reseau.json', 1); paquet(BUS, 'bus.json', 6); ferre = {k for l in FERRE for k, _ in par[l]}; print({k: (mode(rt[k]), rt[k]['route_short_name']) for k in FERRE})
pds = collections.defaultdict(list); [pds[k].append((s, v)) for (k, s), v in C.items() if s != 'forme']
for j in jours:
    A = {s for s in {s for (_, s) in C if s != 'forme'} if actif(s, j)}; o = {'f': [], 'b': []}
    for k, l in pds.items():
        t = sorted(x for s, v in l if s in A for x in v)
        if t: q = t if k in ferre else sorted({round(x / 6) for x in t}); o['f' if k in ferre else 'b'].append([num[k], np.diff(q, prepend=0).tolist()])
    for z, n in (('f', 'fer'), ('b', 'bus')): o[z].sort(); (OUT / 'jours' / f'{j.isoformat()}-{n}.json').write_text(json.dumps(o[z], separators=(',', ':')))
    if j == jours[len(jours) // 2]: print(j, {n: (sum(len(x[1]) for x in o[z]), round((OUT / 'jours' / f'{j.isoformat()}-{n}.json').stat().st_size / 1e6, 2)) for z, n in (('f', 'fer'), ('b', 'bus'))}, flush=True)
# ---------- correspondances ferrées : durée officielle entre quais ----------
tr = lit('transfers.txt'); X = [[QF[sid[a]], QF[sid[b]], int(t or 0) // 10] for a, b, t in tr.select('from_stop_id', 'to_stop_id', 'min_transfer_time').iter_rows() if a in sid and b in sid and sid[a] in QF and sid[b] in QF and a != b]; ecrit('corresp.json', X)
# ---------- tracés ----------
S = pl.scan_csv(T / 'shapes.txt', infer_schema_length=0).select('shape_id', pl.col('shape_pt_lat').cast(pl.Float64), pl.col('shape_pt_lon').cast(pl.Float64), pl.col('shape_pt_sequence').cast(pl.Int32)).collect().sort('shape_id', 'shape_pt_sequence'); F = {k[0]: g.select('shape_pt_lon', 'shape_pt_lat').to_numpy() for k, g in S.group_by('shape_id', maintain_order=True)}
def simple(p, e=2.0):                                                       # Douglas-Peucker, 2 m
    q = np.column_stack([p[:, 0] * 73240, p[:, 1] * 111200]); g = np.zeros(len(q), bool); g[[0, -1]] = True; pile = [(0, len(q) - 1)]
    while pile:
        a, b = pile.pop()
        if b - a < 2: continue
        u = q[b] - q[a]; n = np.hypot(*u); d = np.abs(u[0] * (q[a + 1:b, 1] - q[a, 1]) - u[1] * (q[a + 1:b, 0] - q[a, 0])) / n if n > 1e-6 else np.hypot(*(q[a + 1:b] - q[a]).T); i = int(d.argmax())
        if d[i] > e: i += a + 1; g[i] = True; pile += [(a, i), (i, b)]
    return p[g]
manque = 0; tot = 0
for l in lignes:
    I, P, N = {}, [], {}
    for k, _ in par[l]:
        f = C[k, 'forme']
        if f not in F: manque += 1; continue
        if f not in I: p = np.round(simple(F[f]) * 1e5).astype(int); c = p.tobytes(); I[f] = next((n for n, x in enumerate(P) if x[0] == c), len(P)); I[f] == len(P) and P.append((c, np.diff(p, axis=0, prepend=np.zeros((1, 2), int)).ravel().tolist()))
        N[num[k]] = I[f]
    s = json.dumps({'t': [x[1] for x in P], 'm': N}, separators=(',', ':')); tot += len(s); (OUT / 'traces' / (l.replace('IDFM:', '') + '.json')).write_text(s)
print('tracés', round(tot / 1e6, 1), 'Mo,', manque, 'parcours sans tracé')
