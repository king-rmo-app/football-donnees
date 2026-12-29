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
                           "ca": cartons(r)})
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


def predire(dom, ext, moy_d, moy_e, notes):
    def poisson(k, m):
        return exp(-m) * m ** k / factorial(k)
    ld = moy_d * notes[dom][0] * notes[ext][1]
    le = moy_e * notes[ext][0] * notes[dom][1]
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


def previsions(cd, ce, dom, ext, p, modele, stats):
    """Les neuf prévisions d'un match, chacune avec sa probabilité."""
    g = grille(*attendus(cd, ce, modele))
    total = lambda test: sum(v for (i, j), v in g.items() if test(i, j))
    noms = [f"Victoire {dom} (1)", "Match nul (N)", f"Victoire {ext} (2)"]
    i = p.index(max(p))
    doubles = [(p[0] + p[1], f"{dom} ou nul (1X)", "1X"), (p[1] + p[2], f"{ext} ou nul (X2)", "X2"),
               (p[0] + p[2], "Pas de match nul (12)", "12")]
    dc = max(doubles)
    deux = total(lambda a, b: a > 0 and b > 0)
    score = max(g, key=g.get)
    liste = [ligne("Résultat 1X2", noms[i], p[i], ["1", "N", "2"][i]),
             ligne("Double chance", dc[1], dc[0], dc[2]),
             ligne("Plus de buts", "Plus de 2,5 buts", total(lambda a, b: a + b >= 3), "O25"),
             ligne("Moins de buts", "Moins de 3,5 buts", total(lambda a, b: a + b <= 3), "U35"),
             ligne("Les deux équipes marquent", "Oui" if deux >= 0.5 else "Non",
                   max(deux, 1 - deux), "BY" if deux >= 0.5 else "BN"),
             ligne("Score exact", f"{score[0]} - {score[1]}", g[score])]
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
                    cle = {("Over", 2.5): "O25", ("Under", 3.5): "U35"}.get((nom, point))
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


def finir(matchs, histo):
    """Pose les cotes sur les prévisions et choisit le favori."""
    for m in matchs:
        m.pop("_dom", None)
        m.pop("_ext", None)
        liste = m.get("choix")
        if not liste:
            continue
        c = m.get("cotes", {})
        for x in liste:
            k = x["k"]
            x["c"] = c.get(k, 0)
            if not x["c"] and len(k) == 2 and k in ("1X", "X2", "12"):
                u = c.get("2" if k == "X2" else "1")
                v = c.get("2" if k == "12" else "N")
                if u and v:  # double chance estimée à partir de 1, N, 2
                    x["c"], x["e"] = round(1 / (1 / u + 1 / v), 2), True
        possibles = [x for x in liste if x["k"] and x["c"] >= 1.30]
        if possibles:
            fav = max(possibles, key=lambda x: x["pc"])
        else:  # pas encore de cote : victoire à 60 % ou plus, sinon double chance
            fav = liste[0] if liste[0]["pc"] >= 0.6 and liste[0]["k"] in ("1", "2") else liste[1]
        m["fav"] = fav
        if str(m["id"]) in histo:
            histo[str(m["id"])]["fav"] = {"k": fav["k"], "n": fav["n"]}


def reussi(code, dom, ext):
    return {"1": dom > ext, "N": dom == ext, "2": dom < ext, "1X": dom >= ext, "X2": dom <= ext,
            "12": dom != ext, "O25": dom + ext >= 3, "U35": dom + ext <= 3,
            "BY": dom > 0 and ext > 0, "BN": dom == 0 or ext == 0}[code]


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

    for m in api(jour - timedelta(days=9), jour):
        h = histo.get(str(m["id"]))
        but = m["score"]["fullTime"]
        if h and m["status"] == "FINISHED" and but["home"] is not None:
            reel = 0 if but["home"] > but["away"] else 1 if but["home"] == but["away"] else 2
            h["score"] = f"{but['home']} - {but['away']}"
            h["ok"] = h["p"].index(max(h["p"])) == reel
            if h.get("fav"):
                h["fav_ok"] = reussi(h["fav"]["k"], but["home"], but["away"])

    matchs = []
    for m in api(jour, jour + timedelta(days=9)):
        if m["status"] not in ("SCHEDULED", "TIMED") or date_iso(m["utcDate"]) <= maintenant:
            continue
        ligue = m["competition"]["code"]
        dom, ext = m["homeTeam"], m["awayTeam"]
        cd, ce = trouver(dom.get("name")), trouver(ext.get("name"))
        p = None
        if ligue in modeles and cd in modeles[ligue][2] and ce in modeles[ligue][2]:
            p = predire(cd, ce, *modeles[ligue])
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
            matchs[-1]["choix"] = previsions(cd, ce, nom_court(dom), nom_court(ext), p,
                                             modeles[ligue], stats[ligue])

    resultats = sorted((h for h in histo.values() if "score" in h),
                       key=lambda h: h["date"], reverse=True)[:80]
    matchs.sort(key=lambda m: m["date"])
    sortie = Path("donnees.json")
    ancien = json.loads(sortie.read_text()) if sortie.exists() else {}
    cotes_maj, cotes_info = ajouter_cotes(matchs, ancien, maintenant)
    finir(matchs, histo)
    fichier.write_text(json.dumps(histo, ensure_ascii=False, indent=1))
    Path("donnees.json").write_text(json.dumps(
        {"maj": maintenant.strftime("%Y-%m-%dT%H:%M:%SZ"), "matchs": matchs,
         "resultats": resultats, "cotes_lues": cotes_maj, "cotes_info": cotes_info},
        ensure_ascii=False))
    print(f"{len(matchs)} matchs, {len(resultats)} résultats")


main()
