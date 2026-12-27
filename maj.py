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
                           "bd": int(r["FTHG"]), "be": int(r["FTAG"])})
    return sorted(matchs, key=lambda m: m["date"])


def forces(passe, jour):
    poids = [0.5 ** ((jour - m["date"]).days / 300) for m in passe]
    total = sum(poids)
    moy_d = sum(p * m["bd"] for p, m in zip(poids, passe)) / total
    moy_e = sum(p * m["be"] for p, m in zip(poids, passe)) / total
    eq = {}
    for p, m in zip(poids, passe):
        d = eq.setdefault(m["dom"], [0, 0, 0])
        e = eq.setdefault(m["ext"], [0, 0, 0])
        d[0] += p * m["bd"] / moy_d
        d[1] += p * m["be"] / moy_e
        d[2] += p
        e[0] += p * m["be"] / moy_e
        e[1] += p * m["bd"] / moy_d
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
    modeles = {}
    for ligue, passe in passes.items():
        modeles[ligue] = forces(passe, maintenant.replace(tzinfo=None))
    tout = [m for passe in passes.values() for m in passe]
    tout.sort(key=lambda m: m["date"])

    for m in api(jour - timedelta(days=9), jour):
        h = histo.get(str(m["id"]))
        but = m["score"]["fullTime"]
        if h and m["status"] == "FINISHED" and but["home"] is not None:
            reel = 0 if but["home"] > but["away"] else 1 if but["home"] == but["away"] else 2
            h["score"] = f"{but['home']} - {but['away']}"
            h["ok"] = h["p"].index(max(h["p"])) == reel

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
            histo.setdefault(str(m["id"]), {
                "date": m["utcDate"], "ligue": ligue, "dom": nom_court(dom),
                "ext": nom_court(ext), "p": p})
        matchs.append({"id": m["id"], "date": m["utcDate"], "ligue": ligue,
                       "dom": nom_court(dom), "ext": nom_court(ext),
                       "ld": logo(dom), "le": logo(ext), "p": p,
                       "fd": forme(cd, tout) if cd else [],
                       "fe": forme(ce, tout) if ce else []})

    resultats = sorted((h for h in histo.values() if "score" in h),
                       key=lambda h: h["date"], reverse=True)[:80]
    matchs.sort(key=lambda m: m["date"])
    fichier.write_text(json.dumps(histo, ensure_ascii=False, indent=1))
    Path("donnees.json").write_text(json.dumps(
        {"maj": maintenant.strftime("%Y-%m-%dT%H:%M:%SZ"), "matchs": matchs,
         "resultats": resultats}, ensure_ascii=False))
    print(f"{len(matchs)} matchs, {len(resultats)} résultats")


main()
