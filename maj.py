"""Exécuté par GitHub : matchs, probabilités et résultats -> donnees.json"""
import csv
import io
import json
import os
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from math import exp, factorial
from pathlib import Path
from urllib.request import Request, urlopen

CODES = {"PL": "E0", "PD": "SP1", "BL1": "D1", "SA": "I1", "FL1": "F1"}
NOMS = """manchester united=Man United;manchester city=Man City
nottingham=Nott'm Forest;tottenham=Tottenham;brighton=Brighton;leeds=Leeds
everton=Everton;coventry=Coventry;chelsea=Chelsea;arsenal=Arsenal;hull=Hull
brentford=Brentford;newcastle=Newcastle;crystal=Crystal Palace
bournemouth=Bournemouth;sunderland=Sunderland;fulham=Fulham;ipswich=Ipswich
aston villa=Aston Villa;liverpool=Liverpool;atletico=Ath Madrid
athletic=Ath Bilbao;rayo=Vallecano;valencia=Valencia;levante=Levante
sociedad=Sociedad;osasuna=Osasuna;espanyol=Espanol;barcelona=Barcelona
villarreal=Villarreal;sevilla=Sevilla;real madrid=Real Madrid;getafe=Getafe
santander=Santander;malaga=Malaga;elche=Elche;celta=Celta;coruna=La Coruna
betis=Betis;alaves=Alaves;internazionale=Inter;milan=Milan;cagliari=Cagliari
genoa=Genoa;fiorentina=Fiorentina;lazio=Lazio;torino=Torino;venezia=Venezia
roma=Roma;frosinone=Frosinone;monza=Monza;sassuolo=Sassuolo;como=Como
lecce=Lecce;udinese=Udinese;atalanta=Atalanta;parma=Parma;napoli=Napoli
bologna=Bologna;juventus=Juventus;brest=Brest;marseille=Marseille
monaco=Monaco;nice=Nice;lorient=Lorient;auxerre=Auxerre;troyes=Troyes
rennais=Rennes;toulouse=Toulouse;angers=Angers;le mans=Le Mans;lyonnais=Lyon
paris fc=Paris FC;paris saint=Paris SG;havre=Le Havre;lille=Lille
strasbourg=Strasbourg;lens=Lens;bayern=Bayern Munich;dortmund=Dortmund
leverkusen=Leverkusen;leipzig=RB Leipzig;frankfurt=Ein Frankfurt
stuttgart=Stuttgart;freiburg=Freiburg;hoffenheim=Hoffenheim
werder=Werder Bremen;augsburg=Augsburg;wolfsburg=Wolfsburg
monchengladbach=M'gladbach;mainz=Mainz;union berlin=Union Berlin
heidenheim=Heidenheim;pauli=St Pauli;hamburg=Hamburg;koln=FC Koln
schalke=Schalke 04;elversberg=Elversberg;paderborn=Paderborn;bochum=Bochum
kiel=Holstein Kiel"""
PAIRES = [x.split("=") for x in NOMS.replace("\n", ";").split(";")]


def trouver(nom):
    s = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore")
    s = s.decode().lower()
    return next((c for mot, c in PAIRES if mot in s), None)


def lire(url, entetes):
    for essai in range(5):
        try:
            with urlopen(Request(url, headers=entetes), timeout=40) as r:
                return r.read()
        except OSError as e:
            print("Nouvel essai :", e)
            time.sleep(10)
    raise SystemExit(f"Impossible de lire {url}")


def saisons(jour):
    debut = jour.year if jour.month >= 7 else jour.year - 1
    return [f"{a % 100:02d}{(a + 1) % 100:02d}" for a in range(debut - 4, debut + 1)]


def entier(texte):
    try:
        return int(texte)
    except (TypeError, ValueError):
        return None


def paire(r, a, b):
    x, y = entier(r.get(a)), entier(r.get(b))
    return None if x is None or y is None else (x, y)


def cartons(r):
    jaunes = paire(r, "HY", "AY")
    if jaunes is None:
        return None
    return (jaunes[0] + (entier(r.get("HR")) or 0), jaunes[1] + (entier(r.get("AR")) or 0))


def charger(code, jour):
    matchs = []
    for saison in saisons(jour):
        brut = lire(f"https://www.football-data.co.uk/mmz4281/{saison}/{code}.csv",
                    {"User-Agent": "Mozilla/5.0"})
        texte = brut.decode("utf-8-sig", errors="replace")
        for r in csv.DictReader(io.StringIO(texte)):
            if not r.get("FTHG") or not r.get("HomeTeam"):
                continue
            fmt = "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y"
            matchs.append({"date": datetime.strptime(r["Date"], fmt),
                           "dom": r["HomeTeam"], "ext": r["AwayTeam"],
                           "bd": int(r["FTHG"]), "be": int(r["FTAG"]),
                           "td": entier(r.get("HST")), "te": entier(r.get("AST")),
                           "mt": paire(r, "HTHG", "HTAG"), "co": paire(r, "HC", "AC"),
                           "ca": cartons(r), "sd": entier(r.get("HS")), "se": entier(r.get("AS"))})
    return sorted(matchs, key=lambda m: m["date"])


def forces(passe, jour):
    """Chaque match compte pour moitié avec ses buts, pour moitié avec ses tirs cadrés."""
    poids = [0.5 ** ((jour - m["date"]).days / 300) for m in passe]
    total = sum(poids)
    buts = sum(w * (m["bd"] + m["be"]) for w, m in zip(poids, passe))
    tirs = sum(w * (m["td"] + m["te"]) for w, m in zip(poids, passe)
               if m["td"] is not None and m["te"] is not None)
    conversion = buts / tirs if tirs else 0
    valeurs = []
    for m in passe:
        d, e = m["bd"], m["be"]
        if conversion and m["td"] is not None and m["te"] is not None:
            d = 0.5 * d + 0.5 * m["td"] * conversion
            e = 0.5 * e + 0.5 * m["te"] * conversion
        valeurs.append((d, e))
    moy_d = sum(w * v[0] for w, v in zip(poids, valeurs)) / total
    moy_e = sum(w * v[1] for w, v in zip(poids, valeurs)) / total
    eq = {}
    for p, m, (bd, be) in zip(poids, passe, valeurs):
        d = eq.setdefault(m["dom"], [0, 0, 0])
        e = eq.setdefault(m["ext"], [0, 0, 0])
        d[0] += p * bd / moy_d
        d[1] += p * be / moy_e
        d[2] += p
        e[0] += p * be / moy_e
        e[1] += p * bd / moy_d
        e[2] += p
    notes = {n: ((a + 5) / (t + 5), (b + 5) / (t + 5))
             for n, (a, b, t) in eq.items()}
    return moy_d, moy_e, notes


FAVORI = {}
GEL = "2027-01-01T00:00:00Z"   # avant cette date, les pronostics déjà publiés ne changent pas


def moyenne(liste):
    return sum(liste) / len(liste) if liste else None


class Contexte:
    """Niveau des adversaires, tous les tirs, confrontations directes (critères testés)."""
    def __init__(self, tout, poids):
        self.poids, self.elo, self.tirs, self.duels = poids, {}, {}, {}
        for m in tout:
            d, e, diff = m["dom"], m["ext"], m["bd"] - m["be"]
            r1, r2 = self.elo.get(d, 1500), self.elo.get(e, 1500)
            attendu = 1 / (1 + 10 ** ((r2 - r1 - 60) / 400))
            gain = 20 * ((1 if diff > 0 else 0.5 if diff == 0 else 0) - attendu)
            self.elo[d], self.elo[e] = r1 + gain, r2 - gain
            if m["sd"] is not None and m["se"] is not None and m["sd"] + m["se"]:
                part = m["sd"] / (m["sd"] + m["se"])
                self.tirs.setdefault(d, []).append(part)
                self.tirs.setdefault(e, []).append(1 - part)
            self.duels.setdefault(frozenset((d, e)), []).append((d, diff))

    def facteur(self, dom, ext):
        a, b = moyenne(self.tirs.get(dom, [])[-10:]), moyenne(self.tirs.get(ext, [])[-10:])
        duels = self.duels.get(frozenset((dom, ext)), [])[-6:]
        sens = [x if qui == dom else -x for qui, x in duels]
        valeurs = {"niveau": (self.elo.get(dom, 1500) - self.elo.get(ext, 1500)) / 400,
                   "directs": sum(sens) / len(sens) if len(sens) >= 3 else 0,
                   "tirs": 0 if a is None or b is None else (a - b) * 2}
        total = sum(self.poids.get(k, 0) * v for k, v in valeurs.items())
        return exp(max(-0.5, min(0.5, total)) / 2)


def approfondie(cd, ce, nom_dom, nom_ext, passe, jour, ld, le, p, fige):
    """La page d'analyse détaillée d'un match."""
    def matchs_de(equipe, lieu=None, n=10):
        liste = []
        for m in reversed(passe):
            if equipe in (m["dom"], m["ext"]) and (lieu is None or m[lieu] == equipe):
                chez = m["dom"] == equipe
                liste.append((m, chez))
                if len(liste) == n:
                    break
        return liste

    def stats(equipe):
        l = matchs_de(equipe)
        def val(f):
            v = [x for x in (f(m, chez) for m, chez in l) if x is not None]
            return round(moyenne(v), 2) if v else None
        pour = lambda m, c: m["bd"] if c else m["be"]
        contre = lambda m, c: m["be"] if c else m["bd"]
        return [val(lambda m, c: 3 if pour(m, c) > contre(m, c) else 1 if pour(m, c) == contre(m, c) else 0),
                val(pour), val(contre),
                val(lambda m, c: m["td"] if c else m["te"]),
                val(lambda m, c: m["sd"] if c else m["se"]),
                val(lambda m, c: None if m["co"] is None else m["co"][0 if c else 1]),
                val(lambda m, c: None if m["ca"] is None else m["ca"][0 if c else 1])]

    sd, se = stats(cd), stats(ce)
    titres = ["Points par match", "Buts marqués", "Buts encaissés", "Tirs cadrés",
              "Tous les tirs", "Corners", "Cartons"]
    comp = [[t, a, b] for t, a, b in zip(titres, sd, se) if a is not None and b is not None]

    def bilan_lieu(equipe, nom, lieu, mot):
        l = matchs_de(equipe, lieu)
        res = [(m["bd"] - m["be"]) * (1 if chez else -1) for m, chez in l]
        return (f"{nom} {mot} ({len(res)} matchs) : {sum(x > 0 for x in res)} V, "
                f"{sum(x == 0 for x in res)} N, {sum(x < 0 for x in res)} D")

    saison = lambda d: d.year if d.month >= 7 else d.year - 1
    table = {}
    for m in passe:
        if saison(m["date"]) != saison(jour):
            continue
        diff = m["bd"] - m["be"]
        for nom, dd in ((m["dom"], diff), (m["ext"], -diff)):
            t = table.setdefault(nom, [0, 0, 0])
            t[0] += 3 if dd > 0 else 1 if dd == 0 else 0
            t[1] += dd
            t[2] += 1
    ordre = sorted(table, key=lambda n: (-table[n][0], -table[n][1]))
    rang = [f"{nom} : {ordre.index(c) + 1}e, {table[c][0]} points en {table[c][2]} matchs"
            for c, nom in ((cd, nom_dom), (ce, nom_ext)) if c in table]

    noms = {cd: nom_dom, ce: nom_ext}
    face = [f"{m['date']:%d/%m/%Y}   {noms[m['dom']]} {m['bd']} - {m['be']} {noms[m['ext']]}"
            for m in reversed(passe) if {m["dom"], m["ext"]} == {cd, ce}][:5]

    g = grille(ld, le)
    scores = sorted(g, key=g.get, reverse=True)[:3]
    scenario = []
    if not fige:
        scenario.append(f"Buts attendus : {virgule(ld)} - {virgule(le)}")
        scenario.append("Scores les plus probables : " + " · ".join(
            f"{a}-{b} ({round(100 * g[a, b])} %)" for a, b in scores))
    for c, nom in ((cd, nom_dom), (ce, nom_ext)):
        l = [m for m, _ in matchs_de(c)]
        if l:
            scenario.append(f"{nom} : plus de 2,5 buts dans {sum(m['bd'] + m['be'] >= 3 for m in l)}"
                            f"/{len(l)} matchs, les deux marquent dans "
                            f"{sum(m['bd'] > 0 and m['be'] > 0 for m in l)}/{len(l)}")

    vigil = []
    for c, nom in ((cd, nom_dom), (ce, nom_ext)):
        dernier = matchs_de(c, n=1)
        if dernier:
            repos = (jour - dernier[0][0]["date"]).days
            if 0 < repos <= 3:
                vigil.append(f"{nom} : dernier match de championnat il y a {repos} jour(s)")
        if table.get(c, [0, 0, 0])[2] < 5:
            vigil.append(f"{nom} : peu de matchs cette saison dans nos données")
    if max(p) < 0.45:
        vigil.append("Match très indécis : prudence")
    vigil.append("Blessés, suspendus et compositions : non pris en compte par le calcul")

    phrases = []
    if comp:
        if abs(sd[0] - se[0]) >= 0.5:
            phrases.append(f"{nom_dom if sd[0] > se[0] else nom_ext} est en meilleure forme "
                           "sur les 10 derniers matchs.")
        else:
            phrases.append("Les deux équipes ont une forme proche.")
        if sd[3] is not None and se[3] is not None and abs(sd[3] - se[3]) >= 0.8:
            phrases.append(f"{nom_dom if sd[3] > se[3] else nom_ext} cadre plus de tirs.")
        if sd[2] >= 1.6:
            phrases.append(f"{nom_dom} encaisse souvent.")
        if se[2] >= 1.6:
            phrases.append(f"{nom_ext} encaisse souvent.")
    i = p.index(max(p))
    phrases.append("Aucune équipe ne se détache : match indécis." if max(p) < 0.45 else
                   "Notre calcul donne l'avantage à " + (nom_dom if i == 0 else nom_ext)
                   + "." if i != 1 else "Notre calcul voit surtout un match nul.")
    conf = "Élevée" if max(p) >= 0.6 else "Moyenne" if max(p) >= 0.45 else "Faible"

    return {"texte": " ".join(phrases), "conf": conf, "comp": comp,
            "lieu": [bilan_lieu(cd, nom_dom, "dom", "à domicile"),
                     bilan_lieu(ce, nom_ext, "ext", "à l'extérieur")],
            "rang": rang, "face": face, "scenario": scenario, "vigil": vigil}


def predire(dom, ext, moy_d, moy_e, notes, x=1):
    def poisson(k, m):
        return exp(-m) * m ** k / factorial(k)
    ld = moy_d * notes[dom][0] * notes[ext][1]
    le = moy_e * notes[ext][0] * notes[dom][1]
    ld, le = ld * x, le / x
    p = [0, 0, 0]
    for i in range(11):
        for j in range(11):
            p[0 if i > j else 1 if i == j else 2] += poisson(i, ld) * poisson(j, le)
    return [round(x / sum(p), 4) for x in p]


def forces_stat(passe, jour, stat):
    passe = [m for m in passe if m[stat] is not None]
    poids = [0.5 ** ((jour - m["date"]).days / 300) for m in passe]
    total = sum(poids)
    moy_d = sum(w * m[stat][0] for w, m in zip(poids, passe)) / total
    moy_e = sum(w * m[stat][1] for w, m in zip(poids, passe)) / total
    eq = {}
    for w, m in zip(poids, passe):
        d = eq.setdefault(m["dom"], [0, 0, 0])
        e = eq.setdefault(m["ext"], [0, 0, 0])
        d[0] += w * m[stat][0] / moy_d
        d[1] += w * m[stat][1] / moy_e
        d[2] += w
        e[0] += w * m[stat][1] / moy_e
        e[1] += w * m[stat][0] / moy_d
        e[2] += w
    return moy_d, moy_e, {n: ((a + 5) / (t + 5), (b + 5) / (t + 5))
                          for n, (a, b, t) in eq.items()}


def attendus(dom, ext, modele):
    moy_d, moy_e, notes = modele
    if dom not in notes or ext not in notes:
        return None
    return (moy_d * notes[dom][0] * notes[ext][1], moy_e * notes[ext][0] * notes[dom][1])


def grille(ld, le):
    def poisson(k, m):
        return exp(-m) * m ** k / factorial(k)
    g = {(i, j): poisson(i, ld) * poisson(j, le) for i in range(11) for j in range(11)}
    total = sum(g.values())
    return {score: v / total for score, v in g.items()}


def plus_de(seuil, moyenne):
    return 1 - sum(exp(-moyenne) * moyenne ** k / factorial(k) for k in range(int(seuil) + 1))


def ligne(marche, choix, proba, code=""):
    return {"m": marche, "n": choix, "pc": round(proba, 4), "c": 0, "e": False, "k": code}


def previsions(cd, ce, dom, ext, p, modele, stats, x=1):
    """Les neuf prévisions d'un match, chacune avec sa probabilité."""
    ld, le = attendus(cd, ce, modele)
    g = grille(ld * x, le / x)
    total = lambda test: sum(v for (i, j), v in g.items() if test(i, j))
    noms = [f"Victoire {dom} (1)", "Match nul (N)", f"Victoire {ext} (2)"]
    i = p.index(max(p))
    doubles = [(p[0] + p[1], f"{dom} ou nul (1X)", "1X"), (p[1] + p[2], f"{ext} ou nul (X2)", "X2"),
               (p[0] + p[2], "Pas de match nul (12)", "12")]
    dc = max(doubles)
    deux = total(lambda a, b: a > 0 and b > 0)
    scores = sorted(g, key=g.get, reverse=True)[:3]
    liste = [ligne("Résultat 1X2", noms[i], p[i], ["1", "N", "2"][i]),
             ligne("Double chance", dc[1], dc[0], dc[2]),
             ligne("Plus de buts", "Plus de 2,5 buts", total(lambda a, b: a + b >= 3), "O25"),
             ligne("Moins de buts", "Moins de 3,5 buts", total(lambda a, b: a + b <= 3), "U35"),
             ligne("Les deux équipes marquent", "Oui" if deux >= 0.5 else "Non",
                   max(deux, 1 - deux), "BY" if deux >= 0.5 else "BN"),
             ligne("3 scores probables", "  ·  ".join(f"{a}-{b}" for a, b in scores),
                   sum(g[x] for x in scores))]
    mt = attendus(cd, ce, stats["mt"])
    if mt:
        h = grille(*mt)
        q = [sum(v for (a, b), v in h.items() if a > b), sum(v for (a, b), v in h.items() if a == b),
             sum(v for (a, b), v in h.items() if a < b)]
        k = q.index(max(q))
        liste.append(ligne("Mi-temps", [f"{dom} mène", "Égalité", f"{ext} mène"][k], q[k]))
    for stat, seuil, marche, mot in (("co", 9.5, "Corners", "corners"),
                                     ("ca", 3.5, "Cartons", "cartons")):
        x = attendus(cd, ce, stats[stat])
        if x:
            q = plus_de(seuil, x[0] + x[1])
            liste.append(ligne(marche, ("Plus de " if q >= 0.5 else "Moins de ")
                               + f"{virgule(seuil)} {mot}", max(q, 1 - q)))
    return liste


def forme(equipe, passe):
    liste = []
    for m in reversed(passe):
        if equipe not in (m["dom"], m["ext"]):
            continue
        chez = m["dom"] == equipe
        pour, contre = (m["bd"], m["be"]) if chez else (m["be"], m["bd"])
        liste.append({"r": "V" if pour > contre else "N" if pour == contre else "D",
                      "s": f"{pour}-{contre}", "adv": m["ext" if chez else "dom"]})
        if len(liste) == 5:
            break
    return liste


def virgule(x):
    return f"{x:.1f}".replace(".", ",")


def derniers(equipe, passe, nombre, lieu=None):
    """(buts pour, buts contre, tirs pour, tirs contre), du plus récent au plus ancien."""
    liste = []
    for m in reversed(passe):
        if m["dom"] == equipe and lieu in (None, "dom"):
            liste.append((m["bd"], m["be"], m["td"], m["te"]))
        elif m["ext"] == equipe and lieu in (None, "ext"):
            liste.append((m["be"], m["bd"], m["te"], m["td"]))
        if len(liste) == nombre:
            break
    return liste


def bilan(liste):
    v = sum(x[0] > x[1] for x in liste)
    n = sum(x[0] == x[1] for x in liste)
    return f"{v} V, {n} N, {len(liste) - v - n} D"


def analyse(dom, ext, nom_dom, nom_ext, passe):
    lignes = []
    for equipe, nom in ((dom, nom_dom), (ext, nom_ext)):
        l = derniers(equipe, passe, 5)
        if l:
            lignes.append(f"{nom}, {len(l)} derniers matchs : {bilan(l)}, "
                          f"buts {sum(x[0] for x in l)}-{sum(x[1] for x in l)}")
    for equipe, nom, lieu, mot in ((dom, nom_dom, "dom", "à domicile"),
                                   (ext, nom_ext, "ext", "à l'extérieur")):
        l = derniers(equipe, passe, 10, lieu)
        if l:
            lignes.append(f"{nom} {mot} ({len(l)} derniers) : {bilan(l)}, "
                          f"{virgule(sum(x[0] for x in l) / len(l))} but(s) marqué(s) et "
                          f"{virgule(sum(x[1] for x in l) / len(l))} encaissé(s) par match")
    for equipe, nom in ((dom, nom_dom), (ext, nom_ext)):
        l = [x for x in derniers(equipe, passe, 6) if x[2] is not None and x[3] is not None]
        if l:
            lignes.append(f"{nom}, tirs cadrés : {virgule(sum(x[2] for x in l) / len(l))} "
                          f"pour, {virgule(sum(x[3] for x in l) / len(l))} contre par match")
    face = [m for m in reversed(passe) if {m["dom"], m["ext"]} == {dom, ext}][:5]
    if face:
        a = sum((m["bd"] - m["be"]) * (1 if m["dom"] == dom else -1) > 0 for m in face)
        n = sum(m["bd"] == m["be"] for m in face)
        lignes.append(f"Face à face ({len(face)} derniers) : {nom_dom} {a} victoire(s), "
                      f"{n} nul(s), {nom_ext} {len(face) - a - n} victoire(s)")
    return lignes


SPORTS = {"PL": "soccer_epl", "PD": "soccer_spain_la_liga",
          "BL1": "soccer_germany_bundesliga", "SA": "soccer_italy_serie_a",
          "FL1": "soccer_france_ligue_one"}


def nom_cotes(nom):
    """Nom d'équipe tel que l'écrit The Odds API -> nom utilisé par le modèle."""
    s = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore").decode().lower()
    for mot, correct in (("inter milan", "Inter"), ("rennes", "Rennes"), ("lyon", "Lyon")):
        if mot in s:
            return correct
    return trouver(nom)


def extraire(evenement):
    """Cotes 1xBet d'un match, tous marchés reçus confondus."""
    c = {}
    dom, ext = evenement.get("home_team", ""), evenement.get("away_team", "")
    for livre in evenement.get("bookmakers", []):
        if livre.get("key") != "onexbet":
            continue
        for marche in livre.get("markets", []):
            for o in marche.get("outcomes", []):
                nom, point, genre = o.get("name", ""), o.get("point"), marche.get("key")
                cle = None
                if genre == "h2h":
                    cle = "1" if nom == dom else "2" if nom == ext else "N" if nom == "Draw" else None
                elif genre == "double_chance":
                    avec_nul = "draw" in nom.lower()
                    cle = ("1X" if avec_nul and dom in nom else "X2" if avec_nul and ext in nom
                           else "12" if dom in nom and ext in nom else None)
                elif genre == "btts":
                    cle = {"Yes": "BY", "No": "BN"}.get(nom)
                elif genre in ("totals", "alternate_totals"):
                    cle = {("Over", 2.5): "O25", ("Under", 3.5): "U35", ("Under", 2.5): "U25"}.get((nom, point))
                if cle:
                    c[cle] = o.get("price")
            c["maj"] = (marche.get("last_update") or c.get("maj")
                        or livre.get("last_update") or "")
    return c


def lire_cotes(chemin, cle, marches=None):
    """Renvoie (données, crédits restants). L'adresse contient la clé : ne jamais l'afficher."""
    url = f"https://api.the-odds-api.com/v4/sports/{chemin}/odds?apiKey={cle}&bookmakers=onexbet"
    url += f"&markets={marches}&oddsFormat=decimal"
    with urlopen(Request(url), timeout=40) as r:
        reste = r.headers.get("x-requests-remaining")
        return json.loads(r.read()), int(float(reste)) if reste else None


def ajouter_cotes(matchs, ancien, maintenant):
    """Formule gratuite : 1, N, 2 partout ; les autres cotes pour la Premier League et la Liga.
    Une panne ici ne bloque jamais le reste de la mise à jour."""
    cle = os.environ.get("ODDS_KEY", "").strip()
    anciennes = {m["id"]: m["cotes"] for m in ancien.get("matchs", []) if m.get("cotes")}
    lus = dict(ancien.get("cotes_lues", {}))
    info = dict(ancien.get("cotes_info", {}))
    reste = None

    def dans(m, heures):
        return date_iso(m["date"]) <= maintenant + timedelta(hours=heures)

    for m in matchs:
        if m["id"] in anciennes:
            m["cotes"] = dict(anciennes[m["id"]])
    for ligue, sport in SPORTS.items():
        liste = [m for m in matchs if m["ligue"] == ligue]
        recent = ligue in lus and maintenant - date_iso(lus[ligue]) < timedelta(hours=20)
        if cle and not recent and any(dans(m, 36) for m in liste):
            try:
                evenements, reste = lire_cotes(sport, cle, "h2h")
            except Exception as e:
                info[ligue] = f"erreur {getattr(e, 'code', type(e).__name__)}"
                print("Cotes indisponibles", ligue, info[ligue])
                continue
            lus[ligue] = maintenant.strftime("%Y-%m-%dT%H:%M:%SZ")
            trouves = 0
            for e in evenements:
                c = extraire(e)
                dom, ext = nom_cotes(e.get("home_team")), nom_cotes(e.get("away_team"))
                if "1" not in c or not dom or not ext:
                    continue
                c["id"] = e.get("id")
                for m in liste:
                    if (m["_dom"] == dom and m["_ext"] == ext and abs(date_iso(m["date"])
                            - date_iso(e["commence_time"])) < timedelta(days=2)):
                        m["cotes"] = {**m.get("cotes", {}), **c}
                        trouves += 1
            info[ligue] = f"{trouves} match(s) avec cotes sur {len(evenements)} reçus"
            print("Cotes", ligue, ":", info[ligue])
        if ligue not in ("PL", "PD") or not cle:
            continue
        for m in liste:
            c = m.get("cotes", {})
            if not dans(m, 30) or not c.get("id") or c.get("x") or (reste is not None and reste < 40):
                continue
            try:
                d, reste = lire_cotes(f"{sport}/events/{c['id']}", cle,
                                      "double_chance,btts,alternate_totals")
            except Exception as e:
                info[ligue + " détails"] = f"erreur {getattr(e, 'code', type(e).__name__)}"
                continue
            details = extraire(d)
            if len(details) > 1:
                m["cotes"] = {**c, **details, "x": True}
                info[ligue + " détails"] = "reçus"
    if reste is not None:
        info["credits"] = reste
        print("Crédits de cotes restants :", reste)
    return lus, info


def corriger(m):
    """Conseils plus clairs : pas de « Plus » peu probable, pas de vainqueur quand tout est serré."""
    for x in m["choix"]:
        if x["k"] == "O25" and x["pc"] < 0.5:
            x.update(m="Buts (seuil 2,5)", n="Moins de 2,5 buts", k="U25",
                     pc=round(1 - x["pc"], 4))
        elif x["m"] == "Résultat 1X2" and max(m["p"]) < 0.45:
            x.update(n="Match indécis : pas de vainqueur conseillé", k="")


def favori(liste, reglage):
    """Un favori seulement s'il est probable ET au-dessus de l'habituel pour ce type de pari."""
    base = reglage["base"]
    permis = [x for x in liste if x["k"] in base and x["pc"] >= reglage["seuil"]
              and x["pc"] - base[x["k"]] >= reglage["ecart"] and not 0 < x["c"] < 1.30]
    if permis:
        return max(permis, key=lambda x: x["pc"])
    return {"m": "", "n": "Aucun pari sûr sur ce match", "pc": 0, "c": 0, "e": False, "k": ""}


def finir(matchs, histo):
    """Pose les cotes sur les prévisions et choisit le favori."""
    for m in matchs:
        m.pop("_dom", None)
        m.pop("_ext", None)
        liste = m.get("choix")
        if not liste:
            continue
        corriger(m)
        c = m.get("cotes", {})
        for x in liste:
            k = x["k"]
            x["c"] = c.get(k, 0)
            if not x["c"] and len(k) == 2 and k in ("1X", "X2", "12"):
                u = c.get("2" if k == "X2" else "1")
                v = c.get("2" if k == "12" else "N")
                if u and v:  # double chance estimée à partir de 1, N, 2
                    x["c"], x["e"] = round(1 / (1 / u + 1 / v), 2), True
        fav = favori(liste, FAVORI)
        m["fav"] = fav
        if str(m["id"]) in histo:
            histo[str(m["id"])]["fav"] = {"k": fav["k"], "n": fav["n"]}
            h = histo[str(m["id"])]
            h["choix"] = garder_choix(liste)
            h["fav"].update(pc=fav["pc"], c=fav.get("c", 0), e=fav.get("e", False))
            for cle in ("a", "ld", "le"):  # l'analyse complète, à revoir après le match
                if m.get(cle):
                    h[cle] = m[cle]


def reussi(code, dom, ext):
    return {"1": dom > ext, "N": dom == ext, "2": dom < ext, "1X": dom >= ext, "X2": dom <= ext,
            "12": dom != ext, "O25": dom + ext >= 3, "U35": dom + ext <= 3,
            "U25": dom + ext <= 2, "BY": dom > 0 and ext > 0, "BN": dom == 0 or ext == 0}[code]


def suivre_coupon(coupon, histo, maintenant):
    """Met à jour les matchs d'un coupon : G gagné, P perdu, A annulé, '' en attente."""
    for x in coupon["matchs"]:
        h = histo.get(str(x["id"]), {})
        if x["etat"] == "" and "score" in h:
            dom, ext = (int(v) for v in h["score"].split(" - "))
            x["etat"] = "G" if reussi(x["k"], dom, ext) else "P"
            x["score"] = h["score"]
        elif x["etat"] == "" and (maintenant - date_iso(x["date"])).total_seconds() > 36 * 3600:
            x["etat"] = "A"  # reporté ou sans résultat
    etats = [x["etat"] for x in coupon["matchs"]]
    coupon["etat"] = ("P" if "P" in etats else "" if "" in etats
                      else "G" if "G" in etats else "A")
    return "" not in etats


def nouveaux_coupons(matchs, jours_pris, maintenant):
    """Un coupon par jour : au moins 5 paris à 75 % ou plus, 8 au maximum."""
    jours = {}
    for m in matchs:
        fav = m.get("fav") or {}
        dans = (date_iso(m["date"]) - maintenant).total_seconds()
        if (fav.get("k") and fav.get("pc", 0) >= 0.75 and m["date"] >= "2027"
                and 1800 < dans <= 48 * 3600 and m["date"][:10] not in jours_pris):
            jours.setdefault(m["date"][:10], []).append(
                {"id": m["id"], "date": m["date"], "dom": m["dom"], "ext": m["ext"],
                 "ligue": m["ligue"], "k": fav["k"], "n": fav["n"], "pc": fav["pc"],
                 "c": fav.get("c", 0), "e": fav.get("e", False), "etat": ""})
    nouveaux = []
    for jour, bons in sorted(jours.items()):
        if len(bons) >= 5:
            bons = sorted(bons, key=lambda x: -x["pc"])[:8]
            nouveaux.append({"id": int(jour.replace("-", "")), "jour": jour, "etat": "",
                             "matchs": sorted(bons, key=lambda x: x["date"])})
    return nouveaux


def coupons(matchs, histo, ancien, maintenant):
    """Tous les coupons en cours, et les terminés pendant 7 jours."""
    liste = ancien.get("coupons")
    if liste is None:  # reprise des coupons de l'ancien format
        liste = [c for c in (ancien.get("coupon"), ancien.get("coupon_dernier")) if c]
    for c in liste:
        c.setdefault("jour", c["matchs"][0]["date"][:10])
        suivre_coupon(c, histo, maintenant)
    liste = [c for c in liste
             if any(x["etat"] == "" for x in c["matchs"])
             or (maintenant - date_iso(max(x["date"] for x in c["matchs"]))).days < 7]
    liste += nouveaux_coupons(matchs, {c["jour"] for c in liste}, maintenant)
    return sorted(liste, key=lambda c: c["jour"])


def juger_choix(x, h, stats_match):
    """True réussi, False raté, None quand le résultat n'est pas encore connu."""
    dom, ext = (int(v) for v in h["score"].split(" - "))
    n = x["n"]
    if x["m"] in ("Score exact", "3 scores probables"):
        return f"{dom}-{ext}" in [t.replace(" ", "") for t in n.split("·")]
    if x["k"]:
        return reussi(x["k"], dom, ext)
    if not stats_match:
        return None
    if x["m"] == "Mi-temps" and stats_match["mt"]:
        a, b = stats_match["mt"]
        if n == "Égalité":
            return a == b
        return a > b if n == f"{h['dom']} mène" else b > a
    stat = {"Corners": "co", "Cartons": "ca"}.get(x["m"])
    if stat and stats_match[stat]:
        total = sum(stats_match[stat])
        seuil = float(n.split(" de ")[1].split()[0].replace(",", "."))
        return total > seuil if n.startswith("Plus") else total < seuil
    return None


def chercher_match(h, passe):
    """Le même match dans les fichiers de statistiques (mi-temps, corners, cartons)."""
    cd, ce = h.get("cd") or trouver(h["dom"]), h.get("ce") or trouver(h["ext"])
    jour = date_iso(h["date"]).date()
    for m in passe:
        if m["dom"] == cd and m["ext"] == ce and abs((m["date"].date() - jour).days) <= 1:
            return m
    return None


def avec_pronostics(h, passes):
    if not h.get("choix"):
        return h
    stats_match = chercher_match(h, passes.get(h["ligue"], []))
    return dict(h, choix=[dict(x, r=juger_choix(x, h, stats_match)) for x in h["choix"]])


def garder_choix(liste):
    return [{"m": x["m"], "n": x["n"], "pc": x["pc"], "k": x["k"], "c": x.get("c", 0),
             "e": x.get("e", False)} for x in liste]


def date_iso(texte):
    return datetime.fromisoformat(texte.replace("Z", "+00:00"))


def nom_court(equipe):
    return equipe.get("shortName") or equipe.get("name") or "À déterminer"


def logo(equipe):
    url = equipe.get("crest") or ""
    return url[:-4] + ".png" if url.endswith(".svg") else url


def api(debut, fin):
    url = ("https://api.football-data.org/v4/matches?competitions="
           f"PL,PD,BL1,SA,FL1,CL&dateFrom={debut}&dateTo={fin}")
    return json.loads(lire(url, {"X-Auth-Token": os.environ["FOOTBALL_TOKEN"].strip()}))["matches"]


def main():
    FAVORI.update(json.loads(Path("favori.json").read_text()))
    maintenant = datetime.now(timezone.utc)
    jour = maintenant.date()
    fichier = Path("historique.json")
    histo = json.loads(fichier.read_text()) if fichier.exists() else {}

    graine = Path("graine.csv")
    ligues = {v: k for k, v in CODES.items()}
    if graine.exists():
        for r in csv.reader(graine.open(encoding="utf-8")):
            if len(r) == 9 and date_iso(r[1]) < date_iso(r[2]):
                histo.setdefault(r[0], {"date": r[2], "ligue": ligues[r[3]],
                                        "dom": r[4], "ext": r[5],
                                        "p": [float(x) for x in r[6:9]]})

    passes = {ligue: charger(code, jour) for ligue, code in CODES.items()}
    modeles, stats = {}, {}
    for ligue, passe in passes.items():
        modeles[ligue] = forces(passe, maintenant.replace(tzinfo=None))
        stats[ligue] = {s: forces_stat(passe, maintenant.replace(tzinfo=None), s)
                        for s in ("mt", "co", "ca")}
    tout = [m for passe in passes.values() for m in passe]
    tout.sort(key=lambda m: m["date"])
    reglage = Path("criteres.json")
    contexte = Contexte(tout, json.loads(reglage.read_text()) if reglage.exists() else {})
    avant = Path("donnees.json")
    publies = {m["id"]: m for m in (json.loads(avant.read_text()) if avant.exists()
                                    else {}).get("matchs", [])}

    for m in api(jour - timedelta(days=9), jour):
        h = histo.get(str(m["id"]))
        but = m["score"]["fullTime"]
        if h and m["status"] == "FINISHED" and but["home"] is not None:
            reel = 0 if but["home"] > but["away"] else 1 if but["home"] == but["away"] else 2
            h["score"] = f"{but['home']} - {but['away']}"
            h["ok"] = h["p"].index(max(h["p"])) == reel
            if h.get("fav", {}).get("k"):
                h["fav_ok"] = reussi(h["fav"]["k"], but["home"], but["away"])

    matchs = []
    for m in api(jour, jour + timedelta(days=9)):
        if m["status"] not in ("SCHEDULED", "TIMED") or date_iso(m["utcDate"]) <= maintenant:
            continue
        ligue = m["competition"]["code"]
        dom, ext = m["homeTeam"], m["awayTeam"]
        cd, ce = trouver(dom.get("name")), trouver(ext.get("name"))
        p, x, fige = None, 1, None
        if ligue in modeles and cd in modeles[ligue][2] and ce in modeles[ligue][2]:
            x = contexte.facteur(cd, ce)
            p = predire(cd, ce, *modeles[ligue], x=x)
            vieux = publies.get(m["id"])
            if (vieux and vieux.get("v", 14) < 15 and vieux.get("choix") and vieux.get("p")
                    and m["utcDate"] < GEL):
                fige, p = vieux, vieux["p"]
            histo[str(m["id"])] = {
                "date": m["utcDate"], "ligue": ligue, "dom": nom_court(dom),
                "ext": nom_court(ext), "p": p}
        matchs.append({"_dom": cd, "_ext": ce, "id": m["id"], "date": m["utcDate"], "ligue": ligue,
                       "dom": nom_court(dom), "ext": nom_court(ext),
                       "ld": logo(dom), "le": logo(ext), "p": p,
                       "analyse": analyse(cd, ce, nom_court(dom), nom_court(ext),
                                          passes[ligue]) if p else [],
                       "fd": forme(cd, tout) if cd else [],
                       "fe": forme(ce, tout) if ce else []})
        if p:
            matchs[-1]["v"] = 14 if fige else 15
            neuf = previsions(cd, ce, nom_court(dom), nom_court(ext), p, modeles[ligue],
                              stats[ligue], x)
            if fige:   # pourcentages publiés gardés, seule la ligne des scores est remplacée
                neuf = [neuf[5] if c["m"] in ("Score exact", "3 scores probables") else c
                        for c in fige["choix"]]
            matchs[-1]["choix"] = neuf
            ld, le = attendus(cd, ce, modeles[ligue])
            matchs[-1]["a"] = approfondie(cd, ce, nom_court(dom), nom_court(ext), passes[ligue],
                                          maintenant.replace(tzinfo=None), ld * x, le / x, p,
                                          fige is not None)

    archive = Path("anciens.json")  # pronostics publiés avant qu'on les enregistre
    for numero, v in (json.loads(archive.read_text()) if archive.exists() else {}).items():
        h = histo.get(numero)
        if not h or "a" in h:
            continue
        if isinstance(v, list):
            h.setdefault("choix", v)
            continue
        for cle in ("choix", "a", "ld", "le"):
            if v.get(cle):
                h[cle] = v[cle]
        fav = v.get("fav") or {}
        if h.get("fav") and fav.get("k") == h["fav"].get("k"):
            h["fav"].update(pc=fav.get("pc", 0), c=fav.get("c", 0), e=fav.get("e", False))
    resultats = sorted((h for h in histo.values()
                        if "score" in h and h["date"] >= "2027-01-01"),  # anciens non affichés
                       key=lambda h: h["date"], reverse=True)[:80]
    resultats = [avec_pronostics(h, passes) for h in resultats]
    matchs.sort(key=lambda m: m["date"])
    sortie = Path("donnees.json")
    ancien = json.loads(sortie.read_text()) if sortie.exists() else {}
    cotes_maj, cotes_info = ajouter_cotes(matchs, ancien, maintenant)
    finir(matchs, histo)
    tous = coupons(matchs, histo, ancien, maintenant)
    # pour les anciennes versions de l'application
    coupon = next((c for c in tous if c["etat"] == ""), None)
    dernier = next((c for c in reversed(tous) if c["etat"] != ""), None)
    fichier.write_text(json.dumps(histo, ensure_ascii=False, indent=1))
    Path("donnees.json").write_text(json.dumps(
        {"maj": maintenant.strftime("%Y-%m-%dT%H:%M:%SZ"), "matchs": matchs,
         "resultats": resultats, "coupons": tous, "coupon": coupon, "coupon_dernier": dernier, "cotes_lues": cotes_maj, "cotes_info": cotes_info},
        ensure_ascii=False))
    print(f"{len(matchs)} matchs, {len(resultats)} résultats")


main()
