import requests
import time
import json
import os
from datetime import datetime

# --- CONFIG & HEADERS ---
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Origin": "https://fon.bet",
    "Referer": "https://fon.bet/"
}

# TELEGRAM KONFIGURACIJA
TELEGRAM_TOKEN = "8849415528:AAHF-EjGXCcUadyEW0IMYIN6-5st74BGqJI"
TELEGRAM_CHAT_ID = "-1004354871757"
FAJL_SIGNALA = "dnevni_signali.json"

def posalji_telegram_poruku(poruka):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": poruka,
        "parse_mode": "Markdown"
    }
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code != 200:
            print(f"❌ Telegram API greška: {response.text}")
    except Exception as err:
        print(f"❌ Greška pri slanju na Telegram: {err}")

# Učitavanje sačuvanih signala iz fajla
def ucitaj_signale():
    if os.path.exists(FAJL_SIGNALA):
        try:
            with open(FAJL_SIGNALA, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    return []

# Snimanje signala u fajl
def sacuvaj_signale(signali):
    try:
        with open(FAJL_SIGNALA, "w", encoding="utf-8") as f:
            json.dump(signali, f, ensure_ascii=False, indent=4)
    except Exception as err:
        print(f"❌ Greška pri čuvanju signala: {err}")

# Provera da li je turnir Liga Pro
def je_liga_pro(naziv_turnira):
    name = str(naziv_turnira).lower()
    return "liga pro" in name

# 1. PREUZIMANJE ISTORIJE DANAŠNJIH MEČEVA
def preuzmi_odigrane_meceve():
    danas = datetime.now().strftime("%Y-%m-%d")
    url = f"https://clientsapi-lb61-w.bk6bba-resources.com/results/v2/getByDate?lang=en&packetVersion=0&lineDate={danas}&scopeMarket=1600"

    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
        if res.status_code != 200:
            return []

        data = res.json()
        competitions = data.get("competitions", [])
        events = data.get("events", [])
        event_miscs = data.get("eventMiscs", [])

        rezultati_mapa = {}
        for em in event_miscs:
            m_id = em.get("id")
            s1 = em.get("score1")
            s2 = em.get("score2")
            if m_id is not None and s1 is not None and s2 is not None:
                rezultati_mapa[m_id] = (s1, s2)

        tt_liga_pro_ids = {
            str(c.get("id")) for c in competitions 
            if str(c.get("sportId")) == "3088" and je_liga_pro(c.get("name", ""))
        }

        odigrani_mecevi = []
        for e in events:
            c_id = str(e.get("competitionId"))
            m_id = e.get("id")

            if c_id in tt_liga_pro_ids and m_id in rezultati_mapa:
                team1 = e.get("team1")
                team2 = e.get("team2")
                s1, s2 = rezultati_mapa[m_id]

                if team1 and team2 and (s1 + s2) > 0:
                    odigrani_mecevi.append({
                        "igrac1": str(team1).strip(),
                        "igrac2": str(team2).strip(),
                        "s1": s1,
                        "s2": s2
                    })

        return odigrani_mecevi
    except Exception as err:
        print(f"❌ Greška pri preuzimanju istorije: {err}")
        return []

# 2. PREUZIMANJE PREMATCH MEČEVA (NAREDNA 3 SATA)
def preuzmi_predstojece_meceve():
    url = "https://line02.cy8cff-resources.com/events/list?lang=en&version=0&scopeMarket=1700"

    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
        if res.status_code != 200:
            return []

        data = res.json()
        sports = data.get("sports", [])
        events = data.get("events", [])
        custom_factors = data.get("customFactors", [])

        tt_ids = set()
        for s in sports:
            s_id = str(s.get("id"))
            p_id = str(s.get("parentId", ""))
            name = str(s.get("name", "")).lower()
            if (s_id == "3088" or p_id == "3088" or "table tennis" in name) and je_liga_pro(s.get("name", "")):
                tt_ids.add(s_id)

        for s in sports:
            if str(s.get("parentId", "")) in tt_ids and je_liga_pro(s.get("name", "")):
                tt_ids.add(str(s.get("id")))

        kvote_mapa = {}
        for cf in custom_factors:
            e_id = cf.get("e")
            factors = cf.get("factors", [])
            k1, k2 = None, None

            for f in factors:
                f_id = f.get("f")
                if f_id == 921:
                    k1 = f.get("v")
                elif f_id in (922, 923):
                    k2 = f.get("v")

            if e_id and k1 and k2:
                kvote_mapa[e_id] = (k1, k2)

        trenutno_vreme = time.time()
        granica_3_sata = trenutno_vreme + (3 * 3600)
        predstojece = []

        for e in events:
            sport_id = str(e.get("sportId"))
            start_time = e.get("startTime", 0)
            place = str(e.get("place", ""))

            if sport_id in tt_ids and trenutno_vreme < start_time <= granica_3_sata and place != "live":
                e_id = e.get("id")
                team1 = e.get("team1")
                team2 = e.get("team2")

                k1, k2 = kvote_mapa.get(e_id, (1.85, 1.85))

                for f in e.get("factors", []):
                    if f.get("f") == 921:
                        k1 = f.get("v")
                    elif f.get("f") in (922, 923):
                        k2 = f.get("v")

                if team1 and team2:
                    predstojece.append({
                        "id": e_id,
                        "igrac1": str(team1).strip(),
                        "igrac2": str(team2).strip(),
                        "kvota1": k1,
                        "kvota2": k2,
                        "startTime": start_time
                    })

        return predstojece
    except Exception as err:
        print(f"❌ Greška pri preuzimanju ponude: {err}")
        return []

# 3. PRORAČUN DNEVNE FORME
def izracunaj_dnevnu_formu(odigrani_mecevi, ime_igraca):
    pobede = 0
    porazi = 0
    osvojeni_setovi = 0
    izgubljeni_setovi = 0
    poslednji_ishod = None

    ime_cisto = ime_igraca.strip().lower()

    for m in odigrani_mecevi:
        i1 = m['igrac1'].lower()
        i2 = m['igrac2'].lower()

        if ime_cisto not in i1 and ime_cisto not in i2:
            continue

        s1, s2 = m['s1'], m['s2']

        if ime_cisto in i1:
            moji, protivnik = s1, s2
        else:
            moji, protivnik = s2, s1

        osvojeni_setovi += moji
        izgubljeni_setovi += protivnik

        if moji > protivnik:
            pobede += 1
            poslednji_ishod = 'W'
        elif moji < protivnik:
            porazi += 1
            poslednji_ishod = 'L'

    set_razlika = osvojeni_setovi - izgubljeni_setovi
    momentum = 0.5 if poslednji_ishod == 'W' else (-0.5 if poslednji_ishod == 'L' else 0)
    form_score = (pobede * 1.5) + (set_razlika * 0.4) - (porazi * 1.0) + momentum

    return {
        "pobede": pobede,
        "porazi": porazi,
        "set_razlika": set_razlika,
        "form_score": round(form_score, 2)
    }

# 4. ANALIZA VALUE BET-A
def analiziraj_mec(igrac1, igrac2, kvota1, kvota2, odigrani_mecevi):
    f1 = izracunaj_dnevnu_formu(odigrani_mecevi, igrac1)
    f2 = izracunaj_dnevnu_formu(odigrani_mecevi, igrac2)

    razlika = f1['form_score'] - f2['form_score']

    procena_p1 = 0.50 + (razlika * 0.05)
    procena_p1 = max(0.15, min(0.85, procena_p1))
    procena_p2 = 1.0 - procena_p1

    val1 = (procena_p1 * kvota1) - 1
    val2 = (procena_p2 * kvota2) - 1

    return {
        "igrac1": igrac1, "forma1": f1, "kvota1": kvota1, "val1": round(val1, 2),
        "igrac2": igrac2, "forma2": f2, "kvota2": kvota2, "val2": round(val2, 2)
    }

# --- AUTOMATSKA PETLJA ---
def pokreni_bot_petlju():
    PRAG_VALUE = 0.50
    dnevni_signali = ucitaj_signale()         

    izvestaj_poslat_danas = False
    poslednji_datum = datetime.now().strftime('%Y-%m-%d')

    print("🤖 Bot je pokrenut (izveštaj podešen za 22:30 h)!\n")

    while True:
        sada = datetime.now()
        trenutni_datum = sada.strftime('%Y-%m-%d')
        trenutni_sat = sada.hour
        trenutni_min = sada.minute

        if trenutni_datum != poslednji_datum:
            dnevni_signali.clear()
            sacuvaj_signale(dnevni_signali)
            poslednji_datum = trenutni_datum
            izvestaj_poslat_danas = False

        # STVARAN DNEVNI BILANS U 22:30 H
        if trenutni_sat == 22 and trenutni_min >= 30 and not izvestaj_poslat_danas:
            print("📊 Generišem STVARNI večernji izveštaj u 22:30 h i proveravam rezultate...")
            
            zavrseni_mecevi = preuzmi_odigrane_meceve()
            
            dobitnih = 0
            gubitnih = 0
            nepoznatih = 0
            ukupan_profit = 0.0
            ulog_po_tiketu = 100.0

            for sig in dnevni_signali:
                tipovani_igrac = sig['igrac'].strip().lower()
                kvota = sig['kvota']
                
                pronadjen_ishod = False
                for zm in zavrseni_mecevi:
                    i1 = zm['igrac1'].lower()
                    i2 = zm['igrac2'].lower()
                    
                    if tipovani_igrac in i1 or tipovani_igrac in i2:
                        s1, s2 = zm['s1'], zm['s2']
                        if tipovani_igrac in i1:
                            moji, protivnik = s1, s2
                        else:
                            moji, protivnik = s2, s1
                            
                        if moji > protivnik:
                            dobitnih += 1
                            ukupan_profit += (ulog_po_tiketu * kvota) - ulog_po_tiketu
                            pronadjen_ishod = True
                            break
                        elif moji < protivnik:
                            gubitnih += 1
                            ukupan_profit -= ulog_po_tiketu
                            pronadjen_ishod = True
                            break
                
                if not pronadjen_ishod:
                    nepoznatih += 1

            ukupno_poslano = len(dnevni_signali)
            ukupan_ulog = ukupno_poslano * ulog_po_tiketu
            roi = (ukupan_profit / ukupan_ulog * 100) if ukupan_ulog > 0 else 0

            izvestaj_poruka = (
                f"📈 *STVARNI DNEVNI BILANS ({trenutni_datum})*\n\n"
                f"🎯 Ukupno poslanih signala: *{ukupno_poslano}*\n"
                f"✅ Dobitnih tiketa: *{dobitnih}*\n"
                f"❌ Gubitnih tiketa: *{gubitnih}*\n"
                f"⏳ Neraspoređenih: *{nepoznatih}*\n\n"
                f"💵 Ukupan ulog (100€ po tiketu): *{int(ukupan_ulog)}€*\n"
                f"💰 Stvarna zarada / profit: *{round(ukupan_profit, 2)}€*\n"
                f"📊 ROI (Povrat investicije): *{round(roi, 2)}%*\n\n"
                f"Večernji bilans uspešno poslat! 🚀"
            )

            print(izvestaj_poruka.replace("*", ""))
            posalji_telegram_poruku(izvestaj_poruka)
            izvestaj_poslat_danas = True

        # REDOVNO SKENIRANJE PONUDE
        trenutno_vreme_str = sada.strftime('%Y-%m-%d %H:%M:%S')
        print(f"🔄 [{trenutno_vreme_str}] Osvežavam podatke i skeniram ponudu...")

        odigrani = preuzmi_odigrane_meceve()
        predstojeci = preuzmi_predstojece_meceve()
        
        pronadjeno_signala = 0

        if predstojeci:
            for m in predstojeci:
                ishod = analiziraj_mec(m['igrac1'], m['igrac2'], m['kvota1'], m['kvota2'], odigrani)

                f1_score = ishod['forma1']['form_score']
                f2_score = ishod['forma2']['form_score']

                # 🛑 FILTER: Ako bilo koji igrač ima formu 0.00, preskoči meč
                if f1_score == 0.0 or f2_score == 0.0:
                    continue

                f1_odigrano = ishod['forma1']['pobede'] + ishod['forma1']['porazi']
                f2_odigrano = ishod['forma2']['pobede'] + ishod['forma2']['porazi']

                if f1_odigrano > 0 or f2_odigrano > 0:
                    vreme_str = datetime.fromtimestamp(m['startTime']).strftime('%H:%M')

                    if ishod['val1'] >= PRAG_VALUE:
                        pronadjeno_signala += 1
                        
                        novi_signal = {
                            "igrac": ishod['igrac1'],
                            "kvota": ishod['kvota1']
                        }
                        dnevni_signali.append(novi_signal)
                        sacuvaj_signale(dnevni_signali)
                        
                        poruka = (
                            f"🚨 *PREMATCH SIGNAL [LIGA PRO]*\n"
                            f"⏰ Početak u: *{vreme_str} h* (+{int(ishod['val1']*100)}% Value)\n"
                            f"🏓 Meč: {ishod['igrac1']} ({ishod['kvota1']}) vs {ishod['igrac2']} ({ishod['kvota2']})\n"
                            f"📊 Forma: [{f1_score}] vs [{f2_score}]\n"
                            f"👉 *TIPUJ NA: {ishod['igrac1']} (Kvota: {ishod['kvota1']})*"
                        )
                        print(poruka.replace("*", ""))
                        posalji_telegram_poruku(poruka)

                    elif ishod['val2'] >= PRAG_VALUE:
                        pronadjeno_signala += 1
                        
                        novi_signal = {
                            "igrac": ishod['igrac2'],
                            "kvota": ishod['kvota2']
                        }
                        dnevni_signali.append(novi_signal)
                        sacuvaj_signale(dnevni_signali)
                        
                        poruka = (
                            f"🚨 *PREMATCH SIGNAL [LIGA PRO]*\n"
                            f"⏰ Početak u: *{vreme_str} h* (+{int(ishod['val2']*100)}% Value)\n"
                            f"🏓 Meč: {ishod['igrac1']} ({ishod['kvota1']}) vs {ishod['igrac2']} ({ishod['kvota2']})\n"
                            f"📊 Forma: [{f1_score}] vs [{f2_score}]\n"
                            f"👉 *TIPUJ NA: {ishod['igrac2']} (Kvota: {ishod['kvota2']})*"
                        )
                        print(poruka.replace("*", ""))
                        posalji_telegram_poruku(poruka)

        print(f"✅ Ciklus završen. Pronađeno {pronadjeno_signala} signala u ovom ciklusu.")
        print("⏳ Čekam 60 minuta do sledećeg skeniranja...\n")
        
        time.sleep(3600)

if __name__ == "__main__":
    pokreni_bot_petlju()