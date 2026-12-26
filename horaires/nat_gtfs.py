"""Les courses de tous les trains de France, lues dans les horaires de chaque transporteur (SNCF, Eurostar, Trenitalia, Renfe). Sert à fabriquer le réseau (nat-trains.py) et à y greffer des horaires neufs (greffe-nat.py)."""
import csv, math, collections, datetime
GENRES = {'TGV INOUI': 'tgv', 'OUIGO': 'ouigo', 'Lyria': 'lyria', 'ICE': 'ice', 'INTERCITES': 'ic', 'INTERCITES de nuit': 'nuit', 'Train TER': 'ter', 'TramTrain': 'tramtrain', 'Navette': 'ter', 'Train': 'ter'}
DRESSE = {'renfe': {'avignon': 'Avignon TGV', 'aix': 'Aix-en-Provence TGV', 'nimes': 'Nîmes Centre', 'valence': 'Valence TGV'}, 'trenitalia': {'avignon': 'Avignon TGV', 'aix': 'Aix-en-Provence TGV', 'valence': 'Valence TGV'}}      # gares que le transporteur place au centre-ville, alors que ses trains s'arrêtent à la gare TGV
sansac = lambda t: ''.join(c for c in __import__('unicodedata').normalize('NFD', t) if not __import__('unicodedata').combining(c)).lower()
mots = lambda n: ' '.join(sansac(n).replace('-', ' ').replace('.', ' ').replace('saint ', 'st ').split())
sec = lambda h: (lambda a: int(a[0]) * 3600 + int(a[1]) * 60 + int(a[2]))(h.split(':'))


def courses(G, J0, NJ, dit=print):
    """G : dossier des GTFS décompressés ; J0, NJ : premier jour et nombre de jours. Rend les gares, les courses et les jours (AAAAMMJJ, la veille comprise)."""
    def lis(d, n):                                                                   # certains transporteurs complètent leurs colonnes avec des blancs
        f = G / d / n
        if not f.exists(): return
        with open(f, encoding='utf-8-sig') as h:
            r = csv.reader(h); t = [x.strip() for x in next(r)]
            for l in r:
                if l: yield dict(zip(t, l if d == 'sncf' else [x.strip() for x in l]))
    JOURS = [(J0 + datetime.timedelta(k - 1)).strftime('%Y%m%d') for k in range(NJ + 1)]; JS = set(JOURS)
    memes = {('renfe', '87318'): None}
    def pres(lo, la):                                                                # la même gare chez la SNCF, à moins de 700 m
        b = min(((math.hypot((g[1] - lo) * 73000, (g[2] - la) * 111000), k) for k, g in GARES.items() if k.isdigit()), default=(1e9, None)); return b[1] if b[0] < 700 else None
    def dresse(d, nom, lo=0., la=0.):
        r = next((k for m, v in DRESSE.get(d, {}).items() if m in sansac(nom) for k, g in GARES.items() if k.isdigit() and g[0].lower().startswith(v.lower())), None)
        return r or min(((math.hypot((g[1] - lo) * 73000, (g[2] - la) * 111000), k) for k, g in GARES.items() if k.isdigit() and mots(g[0]) == mots(nom) and math.hypot((g[1] - lo) * 73000, (g[2] - la) * 111000) < 9000), default=(0, None))[1]   # le même nom, à quelques kilomètres : la même gare, mal placée par l'un des deux (Albertville)
    GARES, COURSES = {}, []                                                          # gare → (nom, lon, lat) ; course : genre, ligne, numéro, jours, arrêts [(gare, arr, dep, monter ?, descendre ?)]
    def lit_gtfs(d, genre=None, dec=0):                                              # dec : l'heure du transporteur, ramenée à celle de Paris
        R = {r['route_id']: r for r in lis(d, 'routes.txt')}; st = {}; mere = {}
        for s in lis(d, 'stops.txt'): st[s['stop_id']] = s; mere[s['stop_id']] = s.get('parent_station') or s['stop_id']
        serv = collections.defaultdict(set)
        for c in lis(d, 'calendar.txt'):
            j = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
            for x in JOURS:
                if c['start_date'] <= x <= c['end_date'] and c[j[datetime.date(int(x[:4]), int(x[4:6]), int(x[6:])).weekday()]] == '1': serv[c['service_id']].add(x)
        for c in lis(d, 'calendar_dates.txt'):
            if c['date'] in JS: (serv[c['service_id']].add if c['exception_type'] == '1' else serv[c['service_id']].discard)(c['date'])
        tr = {t['trip_id']: t for t in lis(d, 'trips.txt') if serv.get(t['service_id'])}; H = collections.defaultdict(list)
        for h in lis(d, 'stop_times.txt'):
            if h['trip_id'] in tr: H[h['trip_id']].append(h)
        n = 0
        for k, L in H.items():
            L.sort(key=lambda h: int(h['stop_sequence'])); t = tr[k]; r = R[t['route_id']]
            if len(L) < 2: continue
            g = genre
            if d == 'sncf':
                z = L[0]['stop_id'].split(':OCE')[1].rsplit('-', 1)[0] if ':OCE' in L[0]['stop_id'] else ''; g = GENRES.get(z)
                if not g: continue
            A = []
            for h in L:
                s = st[h['stop_id']]; m = st.get(mere[h['stop_id']], s); a = h['arrival_time'] or h['departure_time']; b = h['departure_time'] or h['arrival_time']
                if not a: continue
                uic = ''.join(c for c in m['stop_id'].split('OCE')[-1] if c.isdigit()) if d == 'sncf' else m.get('stop_code') or m['stop_id']; lo, la = float(m['stop_lon']), float(m['stop_lat']); key = uic if d == 'sncf' else memes[d, uic] if (d, uic) in memes else memes.setdefault((d, uic), dresse(d, m['stop_name'], lo, la) or pres(lo, la) or d + ':' + uic); GARES.setdefault(key, (m['stop_name'].strip(), lo, la)); A.append((key, sec(a) + dec, sec(b) + dec, h.get('pickup_type') not in ('1',), h.get('drop_off_type') not in ('1',)))
            if len(A) > 1: num = t['route_id'] if d == 'trenitalia' else t.get('trip_short_name') or t.get('trip_headsign') or ''; COURSES.append((g, d, r['route_short_name'] or '', r['route_long_name'] or '', r.get('route_color') or '', num if d != 'sncf' else t['trip_headsign'], k, frozenset(serv[t['service_id']]), A)); n += 1
        dit(d, n, 'courses')
    lit_gtfs('sncf'); lit_gtfs('eurostar', 'eurostar'); lit_gtfs('trenitalia', 'frecciarossa', 3600); lit_gtfs('renfe', 'ave')      # Trenitalia écrit ses heures en temps universel
    dit(len(GARES), 'gares', collections.Counter(c[0] for c in COURSES)); print('   autres transporteurs :', {k: GARES[v][0] if v else None for k, v in memes.items()})
    return GARES, COURSES, JOURS
