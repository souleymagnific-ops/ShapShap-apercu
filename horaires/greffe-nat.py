"""Greffe des horaires neufs sur les trains de toute la France : TGV, Intercités, TER, Eurostar, Trenitalia, Renfe.

Même principe que greffe.py : gares, lignes, suites d'arrêts et chemins de gare en gare (`sauts`) gardent leur numéro, car les voies à quai (gares2/) s'appuient dessus. Un saut inconnu se compose de
sauts connus mis bout à bout ; à défaut, le train file tout droit.
  h/<version>/nat.json.gz          le réseau et ses parcours (même forme que nat3.json)
  h/<version>/jours/J.json.gz      les départs du jour J, avec les numéros des trains
Usage : python3 greffe-nat.py <nat de l'appli> <gtfs décompressés> <sortie> <horaires.json de l'appli, ou -> [premier jour] [jours]"""
import sys, json, gzip, math, pathlib, collections, datetime, heapq
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import nat_gtfs
A, G, S = map(pathlib.Path, sys.argv[1:4]); HOR = json.loads(pathlib.Path(sys.argv[4]).read_text()) if sys.argv[4] != '-' and pathlib.Path(sys.argv[4]).exists() else {}
J0 = datetime.date.fromisoformat(sys.argv[5]) if len(sys.argv) > 5 else datetime.date.today(); NJ = int(sys.argv[6]) if len(sys.argv) > 6 else 32; dit = lambda *a: print(*a, flush=True)
v = HOR.get('nat'); f = A / 'h' / v / 'nat.json.gz' if v else A / 'nat3.json'; a = json.loads(gzip.decompress(f.read_bytes()) if v else f.read_text()); avant = {k: len(a[k]) for k in ('lignes', 'gares', 'suites', 'sauts')}
def ecrit(n, d): f = S / f'{n}.gz'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(gzip.compress(json.dumps(d, ensure_ascii=False, separators=(',', ':')).encode(), 9, mtime=0))
GARES, COURSES, JOURS = nat_gtfs.courses(G, J0, NJ, dit)
GV = {'tgv', 'ouigo', 'lyria', 'ice', 'eurostar', 'frecciarossa', 'ave'}
STYLE = {'tgv': ('TGV', '9B2743'), 'ouigo': ('OUIGO', 'E5007E'), 'lyria': ('Lyria', 'C8102E'), 'ice': ('ICE', 'D50F20'), 'eurostar': ('Eurostar', '0B2F6B'), 'frecciarossa': ('Trenitalia', 'B3122B'), 'ave': ('AVE', '7A1D6B'), 'ic': ('Intercités', '0F7F8C'), 'nuit': ('Nuit', '27304F'), 'ter': ('TER', '1F5FD6'), 'tramtrain': ('Tram-train', '3E8E41')}
propre = lambda n: ' '.join(n.replace('Hall 1 - 2', '').replace('Hall 1 & 2', '').replace('Hall 1 2 3', '').split()); r10 = lambda t: int(round(t / 10)); pas = lambda x, y: (x - y) * 73000
vol = lambda i, j: math.hypot((a['gares'][i][1] - a['gares'][j][1]) * 111320 * math.cos(math.radians((a['gares'][i][2] + a['gares'][j][2]) / 2)), (a['gares'][i][2] - a['gares'][j][2]) * 110574)
def code(v):
    o = []
    for x in v:
        x = max(0, int(x))
        if x <= 90: c = x + 35; o.append(chr(c + (c >= 92)))
        else: x = min(x, 8099); o.append('!' + ''.join(chr(c + (c >= 92)) for c in (x // 90 + 35, x % 90 + 35)))
    return ''.join(o)
NUM = {g[3]: i for i, g in enumerate(a['gares'])}; LIG = {(l[1], l[3].split(' · ', 1)[-1] if l[1] in ('ter', 'tramtrain') else ''): i for i, l in enumerate(a['lignes'])}
SU = {(s[0], tuple(s[2]), tuple(s[3]) if len(s) > 3 else (0,) * len(s[2])): i for i, s in enumerate(a['suites'])}
def gare(k):
    if k not in NUM: n, lo, la = GARES[k]; NUM[k] = len(a['gares']); a['gares'].append([propre(n), round(lo, 5), round(la, 5), k]); a['quais'].append([NUM[k], round(lo, 5), round(la, 5), k])
    return NUM[k]
# ---------- les sauts connus, par genre de train ----------
SA, VOIS = {}, collections.defaultdict(dict)
for (l, _, st, *_), P in zip(a['suites'], a['parc']):
    gv = a['lignes'][l][1] in GV
    for x, y, h in zip(st, st[1:], P): SA.setdefault((x, y, gv), h)
for (x, y, gv), h in SA.items():
    if a['sauts'][h][0] and len(a['sauts'][h]) == 3 and a['sauts'][h][1] > 0: VOIS[x, gv].setdefault(y, h)
bilan = collections.Counter(); sans = collections.Counter()
def chaine(x, y, gv):
    borne = 1.7 * vol(x, y) + 4000; T, B = [(vol(x, y), 0.0, x, ())], set()
    while T:
        _, d, g, m = heapq.heappop(T)
        if g == y and m: return m, d
        if g in B or len(m) > 40: continue
        B.add(g)
        for z, h in VOIS[g, gv].items():
            e = d + a['sauts'][h][1]
            if z not in B and e + vol(z, y) < borne: heapq.heappush(T, (e + vol(z, y), e, z, m + (h,)))
    return None, 0
def saut(x, y, gv):
    if (x, y, gv) in SA: return SA[x, y, gv]
    if (x, y, not gv) in SA and a['sauts'][SA[x, y, not gv]][0]: SA[x, y, gv] = SA[x, y, not gv]; bilan['repris'] += 1; return SA[x, y, gv]
    m, d = chaine(x, y, gv)
    if not m: m, d = chaine(x, y, not gv)
    if m: r = min(.35, 1700 / max(d, 1)); s = [[v for h in m for v in a['sauts'][h][0]], round(d), [0, 0, round(r * 1000), 100, round((1 - r) * 1000), 100, 1000, 0]]; bilan['composés'] += 1
    else: s = [[], round(vol(x, y)), [0, 0, 80, 100, 920, 100, 1000, 0]]; bilan['tout droit'] += 1; sans[a['gares'][x][0], a['gares'][y][0]] += 1
    SA[x, y, gv] = len(a['sauts']); a['sauts'].append(s); return SA[x, y, gv]
# ---------- les parcours et les jours ----------
ordre = {g: i for i, g in enumerate(STYLE)}; MO, MN, par = [], {}, collections.defaultdict(list)
for g, d, court, long, coul, num, k, J, L in sorted(COURSES, key=lambda c: (ordre[c[0]], c[2], c[3])):
    lk = (g, long if g in ('ter', 'tramtrain') else '')
    if lk not in LIG: LIG[lk] = len(a['lignes']); a['lignes'].append([f"N{len(a['lignes'])}", g, STYLE[g][0], (f'{court} · ' if court and court != 'INCONNU' else '') + long if g in ('ter', 'tramtrain') else STYLE[g][0], STYLE[g][1], 'FFFFFF', {'eurostar': 'Eurostar', 'frecciarossa': 'Trenitalia', 'ave': 'Renfe'}.get(g, 'SNCF')])
    st = tuple(gare(x[0]) for x in L); fl = tuple((0 if x[3] else 2) + (0 if x[4] else 1) for x in L); fl = tuple(0 if (i == 0 and f == 1) or (i == len(L) - 1 and f == 2) else f for i, f in enumerate(fl)); sk = (LIG[lk], st, fl)
    if sk not in SU: SU[sk] = len(a['suites']); a['suites'].append([LIG[lk], 0, list(st)] + ([list(fl)] if any(fl) else [])); a['parc'].append([saut(x, y, g in GV) for x, y in zip(st, st[1:])])
    t0 = L[0][2]; mk = (SU[sk], code([0] + [r10(y[1] - t0) - r10(x[2] - t0) for x, y in zip(L, L[1:])]), code([0] + [r10(x[2] - t0) - r10(x[1] - t0) for x in L[1:]])); m = MN.get(mk)
    if m is None: m = MN[mk] = len(MO); MO.append([mk[0], 0, mk[1], mk[2]])
    for j in J: par[j].append((m, r10(t0), num))
iso = lambda j: f'{j[:4]}-{j[4:6]}-{j[6:]}'; pleins = [j for j in JOURS[1:] if len(par[j]) > 2000]; a.update(du=iso(JOURS[1]), au=iso(pleins[-1]), motifs=MO)
dit('ajoutés :', {k: len(a[k]) - avant[k] for k in avant}, '| sauts neufs :', dict(bilan), dict(sans.most_common(5)), '| parcours', len(MO), '|', a['du'], '→', a['au'])
ecrit('nat.json', a)
for j in [j for j in JOURS if j <= pleins[-1]]:
    B = collections.defaultdict(list); [B[m].append((t, n)) for m, t, n in par.get(j, [])]; O = []
    for m, x in sorted(B.items()): x.sort(); t = [p for p, _ in x]; O.append([m, [t[0]] + [q - p for p, q in zip(t, t[1:])], [n for _, n in x]])
    ecrit(f'jours/{iso(j)}.json', O)
dit('trains par jour :', {iso(j)[5:]: len(par[j]) for j in JOURS[1:]}); dit(round(sum(f.stat().st_size for f in S.rglob('*') if f.is_file()) / 1e6, 1), 'Mo en tout')
