#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Biblioteca Digitale - interfaccia grafica in Python/tkinter
============================================================

Traduzione con GUI del programma Biblioteca.c (problema dei lettori-scrittori).

Corrispondenze C -> Python
    pthread per ogni utente          -> threading.Thread
    fsem_t (semaforo FIFO "forte")   -> FSemaforo (Condition + biglietti di coda)
    printf con timestamp             -> coda di eventi mostrata nel registro
    strategie N / R / W / F          -> stesse quattro strategie
    scenari casuale / starvation     -> stessi scenari e stessi tempi
    riepilogo finale                 -> pannello metriche + riga di riepilogo

La GUI non tocca mai lo stato condiviso dai thread: il motore pubblica gli
eventi in una coda e la finestra li consuma periodicamente (thread-safe).

Interfaccia (tema scuro, card arrotondate)
    Scheda del catalogo   la risorsa condivisa: titolo e autore devono avere
                          la stessa revisione.
    Cronologia            una corsia per utente: linea tratteggiata = attesa,
                          barra piena = dentro la biblioteca, fascia scura
                          ambra = uno scrittore sta modificando la scheda.
    Registro              gli stessi eventi, in forma testuale.

Esecuzione
    python3 src/AppGUIMutex.py            finestra Tkinter standalone
    npm start                             presentazione web con motore Python

La modalità web esegue il motore della simulazione e mostra la GUI nel browser,
senza richiedere un display grafico nel Codespace. Per avviare solo il motore:

    python3 src/AppGUIMutex.py --serve

Se il Python corrente non ha tkinter, la finestra standalone richiede un
interprete disponibile con Tk >= 8.6. Su macOS con Homebrew:

    brew install python-tk@3.14
    python3.14 biblioteca_gui.py

Nota: il vecchio Tk 8.5 del Python di sistema è deprecato e sulle versioni
recenti di macOS può bloccare l'apertura della finestra; per questo lo
script non lo usa più come ripiego.
"""

import math
import os
import queue
import random
import subprocess
import sys
import threading
import time
import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

# Su macOS il Tk 8.5 di sistema stampa un avviso di deprecazione a ogni avvio.
# Non è un errore: lo silenziamo per non sporcare il terminale.
os.environ.setdefault("TK_SILENCE_DEPRECATION", "1")

try:
    import tkinter as tk
    from tkinter import ttk
    import tkinter.font as tkfont
except ImportError:  # pragma: no cover - dipende dall'installazione

    def _python_con_tkinter():
        """Cerca un interprete Python, diverso da quello corrente, con tkinter."""
        candidati = [
            "/opt/homebrew/bin/python3.14",
            "/opt/homebrew/bin/python3.13",
            "/opt/homebrew/bin/python3.12",
            "/opt/homebrew/bin/python3.11",
            "/usr/bin/python3",
        ]
        for cand in candidati:
            if not os.path.exists(cand):
                continue
            if os.path.realpath(cand) == os.path.realpath(sys.executable):
                continue
            try:
                # Tk 8.5 (quello del Python di sistema) è deprecato e su
                # macOS recenti può bloccare l'apertura della finestra.
                esito = subprocess.run(
                    [cand, "-c",
                     "import tkinter, sys; "
                     "sys.exit(0 if tkinter.TkVersion >= 8.6 else 1)"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            except Exception:
                continue
            if esito.returncode == 0:
                return cand
        return None

    # Se questo Python non ha tkinter, ripartiamo con un altro interprete
    # disponibile (una variabile d'ambiente evita un ciclo infinito).
    alternativo = None
    if (sys.platform == "darwin"
            and os.environ.get("BIBLIOTECA_GUI_RILANCIO") != "1"):
        alternativo = _python_con_tkinter()
    if alternativo is not None:
        print("Avvio con %s (tkinter disponibile)…" % alternativo, flush=True)
        os.environ["BIBLIOTECA_GUI_RILANCIO"] = "1"
        try:
            os.execv(alternativo, [alternativo] + sys.argv)
        except OSError:
            pass

    raise SystemExit(
        "tkinter non è disponibile in questo Python.\n"
        "Su macOS:  brew install python-tk@3.14  (poi python3.14 biblioteca_gui.py)\n"
        "Su Linux:  sudo apt install python3-tk"
    )


# ============================================================================
# 1. SEMAFORO FIFO (equivalente di fsem_t in Biblioteca.c)
# ============================================================================
class FSemaforo:
    """Semaforo "forte": serve i thread nell'ordine di arrivo (biglietti).

    Un pthread_mutex_t non basta per un lettori-scrittori perche' il primo
    lettore fa wait() e l'ultimo (un altro thread) fa post().  threading.Semaphore
    non garantisce l'ordine FIFO, quindi qui usiamo Condition + numero di coda,
    esattamente come fsem_t nel codice C.
    """

    def __init__(self, n=1):
        self._cv = threading.Condition()
        self.n = n
        self._prossimo = 0      # prossimo biglietto da distribuire
        self._in_turno = 0      # biglietto che puo' passare

    def wait(self):
        with self._cv:
            mio = self._prossimo
            self._prossimo += 1
            while mio != self._in_turno or self.n == 0:
                self._cv.wait()
            self.n -= 1
            self._in_turno += 1
            self._cv.notify_all()

    def post(self):
        with self._cv:
            self.n += 1
            self._cv.notify_all()


class Ferma(Exception):
    """Interrompe solo il lancio degli utenti, non chi e' gia' dentro."""


STRATEGIE = {
    "N": "Nessuna sincronizzazione",
    "R": "Priorità ai lettori",
    "W": "Priorità agli scrittori",
    "F": "Equa (tornello)",
}

SCENARI = {
    "casuale": "Casuale",
    "starvation": "Starvation",
    "manuale": "Manuale",
}

DESCRIZIONI_STRATEGIA = {
    "N": "Nessun controllo: lettori e scrittori entrano insieme. Il catalogo "
         "può essere letto a metà di una scrittura (scheda incoerente).",
    "R": "I lettori entrano finché la lettura è in corso. Un flusso continuo "
         "di lettori può tenere lo scrittore in attesa a lungo (starvation).",
    "W": "Appena uno scrittore attende, i nuovi lettori si fermano davanti a "
         "lui: lo scrittore entra appena i lettori presenti hanno finito.",
    "F": "Tornello FIFO: lettori e scrittori passano nell'ordine di arrivo, "
         "senza favorire nessuno dei due gruppi.",
}

DESCRIZIONI_SCENARIO = {
    "casuale": "30 utenti a ritmo casuale (500–1400 ms): 75% lettori, "
               "25% scrittori. Mostra il comportamento tipico.",
    "starvation": "27 lettori ogni 450 ms e un solo scrittore dopo ~1,3 s. "
                  "Con R lo scrittore resta fuori per molti secondi.",
    "manuale": "Nessun utente automatico: aggiungi tu lettori e scrittori con "
               "i pulsanti «+» finché non premi Ferma.",
}


# ============================================================================
# 2. MOTORE DELLA SIMULAZIONE (equivalente di stato + protocolli + main)
# ============================================================================
class Simulazione:
    def __init__(self, pol, scenario, velocita, on_evento, on_fine):
        assert pol in STRATEGIE and scenario in SCENARI
        self.pol = pol
        self.scenario = scenario
        self.velocita = max(0.1, float(velocita))
        self._on_evento = on_evento
        self._on_fine = on_fine

        self._stop_lancio = threading.Event()
        self._lock = threading.Lock()          # protegge stato e metriche
        self._log_lock = threading.Lock()      # ordine dei timestamp
        self._thread_lock = threading.Lock()
        self._chiuso = False                   # True: nessun nuovo utente

        # pausa: _via_libera sbloccato = in esecuzione; in pausa i thread si
        # fermano ai punti di attesa e il tempo della simulazione non scorre
        self._via_libera = threading.Event()
        self._via_libera.set()
        self._lock_pausa = threading.Lock()    # protegge _t_pausa e _pausato_tot
        self._t_pausa = None
        self._pausato_tot = 0.0

        self._t0 = time.monotonic()
        self._t_fine = None                    # istante di fine simulazione
        self._attivo = True

        # primitive di sincronizzazione (come in Biblioteca.c)
        self._rw_lock = FSemaforo(1)
        self._mutex_lettori = FSemaforo(1)
        self._tornello = FSemaforo(1)
        self._try_lettura = FSemaforo(1)
        self._mutex_scrittori = FSemaforo(1)

        # protocollo
        self._lettori = 0
        self._scrittori = 0

        # risorsa condivisa: (titolo, autore) devono avere la stessa revisione
        self.titolo = 0
        self.autore = 0
        self._versione = 0

        # strumentazione / vista
        self._dentro_l = set()
        self._dentro_s = set()
        self._letture = 0
        self._scritture = 0
        self._incoerenti = 0
        self._violazioni = 0
        self._somma_attesa = [0.0, 0.0]        # [0] lettori, [1] scrittori
        self._n_attese = [0, 0]
        self._max_attesa_scr = 0.0             # millisecondi

        # cronologia per la vista: (tipo, uid) -> [arrivo, ingresso, uscita]
        # (secondi dall'avvio; None finché l'evento non è avvenuto)
        self._traccia = {}

        self._cont_l = 0
        self._cont_s = 0
        self._threads = []

        self._launcher = threading.Thread(target=self._esegui, daemon=True)

    # ------------------------------ avvio / stop ---------------------------
    def avvia(self):
        self._t0 = time.monotonic()
        self._launcher.start()

    def ferma(self):
        self.riprendi()                        # uno Stop sblocca anche la pausa
        if not self._stop_lancio.is_set():
            self._stop_lancio.set()
            self._evento("Stop: nessun nuovo utente.", "sistema")

    @property
    def attivo(self):
        return self._attivo

    @property
    def in_pausa(self):
        return self._t_pausa is not None

    def metti_in_pausa(self):
        """Congela la simulazione (tempo compreso). False se non possibile."""
        with self._lock_pausa:
            if (self._t_pausa is None and self._attivo
                    and not self._stop_lancio.is_set()):
                self._t_pausa = time.monotonic()
                self._via_libera.clear()
                return True
        return False

    def riprendi(self):
        with self._lock_pausa:
            if self._t_pausa is not None:
                self._pausato_tot += time.monotonic() - self._t_pausa
                self._t_pausa = None
            self._via_libera.set()

    # ------------------------------ utilita' -------------------------------
    def imposta_velocita(self, v):
        """Cambia la velocità anche a simulazione in corso."""
        self.velocita = max(0.1, float(v))

    # Le attese sono contate in "millisecondi di simulazione" e consumate a
    # piccoli passi alla velocità di quel momento: così un cambio di velocità
    # vale subito anche per le attese già iniziate.
    def _pausa(self, ms):
        """Attesa simulata: il tempo in pausa non conta."""
        resta = max(0.0, float(ms))
        while resta > 0:
            self._via_libera.wait()
            vel = self.velocita
            passo = min(0.02, resta / 1000.0 / vel)
            time.sleep(passo)
            resta -= passo * 1000.0 * vel
        self._via_libera.wait()        # non si prosegue mentre si è in pausa

    def _pausa_lancio(self, ms):
        resta = max(0.0, float(ms))
        while resta > 0:
            self._via_libera.wait()
            vel = self.velocita
            passo = min(0.02, resta / 1000.0 / vel)
            if self._stop_lancio.wait(passo):
                raise Ferma
            resta -= passo * 1000.0 * vel

    def _ora(self):
        """Secondi di simulazione dall'avvio, esclusi i periodi di pausa."""
        with self._lock_pausa:
            rif = self._t_pausa if self._t_pausa is not None else time.monotonic()
            return rif - self._t0 - self._pausato_tot

    def _adesso(self):
        return self._ora()

    def _tempo(self):
        """Tempo trascorso; si ferma quando la simulazione è finita."""
        return self._t_fine if self._t_fine is not None else self._ora()

    def _evento(self, msg, tag="sistema"):
        self._via_libera.wait()
        with self._log_lock:
            self._on_evento(self._ora(), msg, tag)

    # --------------------------- protocolli --------------------------------
    def _ingresso_lettore(self):
        if self.pol == "W":
            self._try_lettura.wait()
        if self.pol == "F":
            self._tornello.wait()
            self._tornello.post()

        if self.pol != "N":
            self._mutex_lettori.wait()
            with self._lock:
                self._lettori += 1
                primo = self._lettori == 1
            if primo:
                self._rw_lock.wait()
            self._mutex_lettori.post()

        if self.pol == "W":
            self._try_lettura.post()

    def _uscita_lettore(self):
        if self.pol == "N":
            return
        self._mutex_lettori.wait()
        with self._lock:
            self._lettori -= 1
            ultimo = self._lettori == 0
        if ultimo:
            self._rw_lock.post()
        self._mutex_lettori.post()

    def _ingresso_scrittore(self):
        if self.pol == "W":
            self._mutex_scrittori.wait()
            with self._lock:
                self._scrittori += 1
                primo = self._scrittori == 1
            if primo:
                self._try_lettura.wait()
            self._mutex_scrittori.post()

        if self.pol == "F":
            self._tornello.wait()

        if self.pol != "N":
            self._rw_lock.wait()

        if self.pol == "F":
            self._tornello.post()

    def _uscita_scrittore(self):
        if self.pol != "N":
            self._rw_lock.post()

        if self.pol == "W":
            self._mutex_scrittori.wait()
            with self._lock:
                self._scrittori -= 1
                ultimo = self._scrittori == 0
            if ultimo:
                self._try_lettura.post()
            self._mutex_scrittori.post()

    # ---------------------- sezioni critiche: leggi/scrivi ----------------
    def _leggi(self, uid, attesa):
        with self._lock:
            self._dentro_l.add(uid)
            quanti = len(self._dentro_l)
            scrittori_dentro = len(self._dentro_s)

        if scrittori_dentro > 0:
            with self._lock:
                self._violazioni += 1
            self._evento(
                "[!] L%d legge durante una scrittura" % uid,
                "errore",
            )

        self._evento(
            "L%d entra e legge (attesa %s s, dentro: %d)"
            % (uid, fmt(attesa / 1000.0), quanti),
            "lettore",
        )

        with self._lock:
            x = self.titolo
        self._pausa(350)
        with self._lock:
            y = self.autore
        self._pausa(1050)

        if x != y:
            with self._lock:
                self._incoerenti += 1
            self._evento(
                "[!] L%d: scheda incoerente (titolo %d, autore %d)" % (uid, x, y),
                "errore",
            )

        with self._lock:
            self._letture += 1
            self._dentro_l.discard(uid)

    def _scrivi(self, uid, attesa):
        with self._lock:
            self._dentro_s.add(uid)
            quanti = len(self._dentro_s)
            lettori_dentro = len(self._dentro_l)

        if quanti > 1 or lettori_dentro > 0:
            with self._lock:
                self._violazioni += 1
            self._evento(
                "[!] S%d scrive insieme ad altri" % uid,
                "errore",
            )

        self._evento(
            "S%d entra e scrive (attesa %s s)" % (uid, fmt(attesa / 1000.0)),
            "scrittore",
        )

        with self._lock:
            self._versione += 1
            v = self._versione
            self.titolo = v        # 1o passo: aggiorna il titolo...
        self._pausa(400 + random.randint(0, 599))
        with self._lock:
            self.autore = v        # 2o passo: ...aggiorna l'autore
        self._pausa(300)

        with self._lock:
            self._scritture += 1
            self._dentro_s.discard(uid)

    # ------------------------------ utente ---------------------------------
    def _utente(self, tipo, uid):
        lettore = tipo == "L"
        idx = 0 if lettore else 1

        with self._lock:
            self._traccia[(tipo, uid)] = [self._adesso(), None, None]
        self._evento("%s%d arriva" % (tipo, uid),
                     "lettore" if lettore else "scrittore")

        t0 = self._ora()
        if lettore:
            self._ingresso_lettore()
        else:
            self._ingresso_scrittore()
        attesa = (self._ora() - t0) * 1000.0

        with self._lock:
            self._traccia[(tipo, uid)][1] = self._adesso()
            self._somma_attesa[idx] += attesa
            self._n_attese[idx] += 1
            if not lettore and attesa > self._max_attesa_scr:
                self._max_attesa_scr = attesa

        if lettore:
            self._leggi(uid, attesa)
        else:
            self._scrivi(uid, attesa)

        with self._lock:
            self._traccia[(tipo, uid)][2] = self._adesso()

        if lettore:
            self._uscita_lettore()
        else:
            self._uscita_scrittore()

        self._evento("%s%d esce" % (tipo, uid),
                     "lettore" if lettore else "scrittore")

    def _lancia(self, tipo):
        with self._lock:
            if tipo == "L":
                self._cont_l += 1
                uid = self._cont_l
            else:
                self._cont_s += 1
                uid = self._cont_s
        th = threading.Thread(target=self._utente, args=(tipo, uid), daemon=True)
        with self._thread_lock:
            if self._chiuso:
                return False
            self._threads.append(th)
            th.start()
        return True

    def aggiungi(self, tipo):
        """Aggiunge a mano un lettore ("L") o uno scrittore ("S").

        Restituisce False se la simulazione non accetta più nuovi utenti.
        """
        if self._stop_lancio.is_set():
            return False
        return self._lancia(tipo)

    # ------------------------------ scenari --------------------------------
    def _scenario_manuale(self):
        # Nessun lancio automatico: si resta in attesa dello Stop.
        self._stop_lancio.wait()
        raise Ferma

    def _scenario_casuale(self, n):
        for _ in range(n):
            self._lancia("L" if random.random() < 0.75 else "S")
            self._pausa_lancio(500 + random.random() * 900)

    def _scenario_starvation(self):
        for i in range(27):
            if i == 3:
                self._lancia("S")
            self._lancia("L")
            self._pausa_lancio(450)

    def _esegui(self):
        try:
            if self._stop_lancio.is_set():
                raise Ferma
            if self.scenario == "starvation":
                self._scenario_starvation()
            elif self.scenario == "manuale":
                self._scenario_manuale()
            else:
                self._scenario_casuale(30)
        except Ferma:
            pass
        finally:
            # Si chiude solo quando nessun utente è più dentro: finché c'è
            # qualcuno, si possono ancora aggiungere utenti a mano.
            while True:
                with self._thread_lock:
                    vivi = [t for t in self._threads if t.is_alive()]
                    if not vivi:
                        self._chiuso = True
                        break
                vivi[0].join()
            with self._lock:
                self._attivo = False
                self._t_fine = self._ora()
            self._on_fine(self.riepilogo())

    # ------------------------------ letture --------------------------------
    def stato(self):
        with self._lock:
            n0, n1 = self._n_attese
            media_l = (self._somma_attesa[0] / n0 / 1000.0) if n0 else 0.0
            media_s = (self._somma_attesa[1] / n1 / 1000.0) if n1 else 0.0
            traccia = [(k[0], k[1], v[0], v[1], v[2])
                       for k, v in self._traccia.items()]
            return {
                "letture": self._letture,
                "scritture": self._scritture,
                "incoerenti": self._incoerenti,
                "violazioni": self._violazioni,
                "titolo": self.titolo,
                "autore": self.autore,
                "dentro_l": sorted(self._dentro_l),
                "dentro_s": sorted(self._dentro_s),
                "media_l": media_l,
                "media_s": media_s,
                "max_s": self._max_attesa_scr / 1000.0,
                "soglia": 6.0 / max(self.velocita, 0.05),
                "attivo": self._attivo,
                "in_pausa": self.in_pausa,
                "tempo": self._tempo(),
                "traccia": traccia,
            }

    def riepilogo(self):
        with self._lock:
            n0, n1 = self._n_attese
            media_l = (self._somma_attesa[0] / n0 / 1000.0) if n0 else 0.0
            media_s = (self._somma_attesa[1] / n1 / 1000.0) if n1 else 0.0
            return {
                "strategia": STRATEGIE[self.pol],
                "scenario": SCENARI[self.scenario],
                "letture": self._letture,
                "scritture": self._scritture,
                "incoerenti": self._incoerenti,
                "violazioni": self._violazioni,
                "titolo": self.titolo,
                "autore": self.autore,
                "coerente": self.titolo == self.autore,
                "media_l": media_l,
                "media_s": media_s,
                "max_s": self._max_attesa_scr / 1000.0,
                "soglia": 6.0 / max(self.velocita, 0.05),
                "tempo": self._tempo(),
            }


# ============================================================================
# 3. SERVIZIO WEB (il motore Python alimenta la GUI della presentazione)
# ============================================================================
class ServizioWeb:
    """Espone il motore della simulazione alla GUI React."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sim = None
        self._eventi = deque(maxlen=200)
        self._riepilogo = None
        self._generazione = 0

    def avvia(self, pol, scenario, velocita):
        if (
            not isinstance(pol, str)
            or not isinstance(scenario, str)
            or pol not in STRATEGIE
            or scenario not in SCENARI
        ):
            raise ValueError("Strategia o scenario non riconosciuto.")
        if (
            isinstance(velocita, bool)
            or not isinstance(velocita, (int, float))
            or not math.isfinite(velocita)
            or not 0.5 <= velocita <= 4.0
        ):
            raise ValueError("La velocità deve essere compresa tra 0,5 e 4.")

        with self._lock:
            if self._sim is not None and self._sim.attivo:
                raise RuntimeError("Una simulazione è già in corso.")
            self._generazione += 1
            generazione = self._generazione
            self._eventi.clear()
            self._riepilogo = None

            def pubblica_evento(t, messaggio, tag):
                with self._lock:
                    if generazione == self._generazione:
                        self._eventi.append({
                            "tempo": t,
                            "messaggio": messaggio,
                            "tag": tag,
                        })

            def pubblica_riepilogo(riepilogo):
                with self._lock:
                    if generazione == self._generazione:
                        self._riepilogo = riepilogo

            simulazione = Simulazione(
                pol, scenario, velocita, pubblica_evento, pubblica_riepilogo,
            )
            self._sim = simulazione

        simulazione.avvia()
        return self.stato()

    def comando(self, azione, dati):
        with self._lock:
            simulazione = self._sim

        if simulazione is None or not simulazione.attivo:
            raise RuntimeError("Avvia una simulazione prima di usare i controlli.")

        if azione == "stop":
            simulazione.ferma()
        elif azione == "pause":
            if not simulazione.metti_in_pausa():
                raise RuntimeError("La simulazione non può essere messa in pausa.")
        elif azione == "resume":
            simulazione.riprendi()
        elif azione == "user":
            tipo = dati.get("tipo")
            if tipo not in ("L", "S"):
                raise ValueError("Il tipo deve essere L (lettore) o S (scrittore).")
            if not simulazione.aggiungi(tipo):
                raise RuntimeError("La simulazione non accetta altri utenti.")
        elif azione == "speed":
            velocita = dati.get("velocita")
            if isinstance(velocita, bool) or not isinstance(velocita, (int, float)):
                raise ValueError("Specifica una velocità numerica.")
            if not 0.5 <= velocita <= 4.0:
                raise ValueError("La velocità deve essere compresa tra 0,5 e 4.")
            simulazione.imposta_velocita(velocita)
        else:
            raise ValueError("Comando non riconosciuto.")

        return self.stato()

    def stato(self):
        with self._lock:
            simulazione = self._sim
            eventi = list(self._eventi)
            riepilogo = self._riepilogo

        if simulazione is None:
            stato = {
                "letture": 0,
                "scritture": 0,
                "incoerenti": 0,
                "violazioni": 0,
                "titolo": 0,
                "autore": 0,
                "dentro_l": [],
                "dentro_s": [],
                "media_l": 0.0,
                "media_s": 0.0,
                "max_s": 0.0,
                "attivo": False,
                "in_pausa": False,
                "tempo": 0.0,
                "traccia": [],
            }
            strategia = None
            scenario = None
            velocita = 1.0
        else:
            stato = simulazione.stato()
            strategia = STRATEGIE[simulazione.pol]
            scenario = SCENARI[simulazione.scenario]
            velocita = simulazione.velocita

        return {
            **stato,
            "strategia": strategia,
            "scenario": scenario,
            "velocita": velocita,
            "eventi": eventi[-60:],
            "riepilogo": riepilogo,
        }


class ErroreRichiesta(Exception):
    """Errore di input HTTP con codice di stato controllato."""


def crea_handler(servizio):
    class Handler(BaseHTTPRequestHandler):
        def _rispondi(self, stato, contenuto):
            corpo = json.dumps(contenuto, ensure_ascii=False).encode("utf-8")
            self.send_response(stato)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            if self.path != "/api/simulator/state":
                self._rispondi(404, {"errore": "Endpoint non trovato."})
                return
            self._rispondi(200, servizio.stato())

        def do_POST(self):
            rotte = {
                "/api/simulator/start": "start",
                "/api/simulator/stop": "stop",
                "/api/simulator/pause": "pause",
                "/api/simulator/resume": "resume",
                "/api/simulator/user": "user",
                "/api/simulator/speed": "speed",
            }
            azione = rotte.get(self.path)
            if azione is None:
                self._rispondi(404, {"errore": "Endpoint non trovato."})
                return

            try:
                lunghezza = int(self.headers.get("Content-Length", "0"))
                if lunghezza > 16_384:
                    raise ErroreRichiesta(413, "Richiesta troppo grande.")
                dati = json.loads(self.rfile.read(lunghezza) or b"{}")
                if not isinstance(dati, dict):
                    raise ErroreRichiesta(400, "Il corpo deve essere un oggetto JSON.")

                if azione == "start":
                    pol = dati.get("strategia")
                    scenario = dati.get("scenario")
                    velocita = dati.get("velocita", 1.0)
                    if (
                        isinstance(velocita, bool)
                        or not isinstance(velocita, (int, float))
                        or not math.isfinite(velocita)
                    ):
                        raise ErroreRichiesta(400, "Specifica una velocità numerica.")
                    stato = servizio.avvia(pol, scenario, velocita)
                else:
                    stato = servizio.comando(azione, dati)
            except json.JSONDecodeError as errore:
                self._rispondi(400, {"errore": "Il corpo non contiene JSON valido."})
                return
            except ErroreRichiesta as errore:
                self._rispondi(errore.args[0], {"errore": errore.args[1]})
                return
            except ValueError as errore:
                self._rispondi(400, {"errore": str(errore)})
                return
            except RuntimeError as errore:
                self._rispondi(409, {"errore": str(errore)})
                return

            self._rispondi(200, stato)

        def log_message(self, _formato, *_argomenti):
            return

    return Handler


# ============================================================================
# 4. TEMA E COMPONENTI GRAFICI
# ============================================================================
# Palette scura con ruoli precisi: un colore = un significato.
#   azzurro = lettori, ambra = scrittori, rosso = errore, verde = tutto ok.
# Ogni coppia testo/sfondo supera 4.5:1 (verificato a parte).
BG = "#1C1C1E"          # sfondo finestra
CARD = "#2C2C2E"        # superficie delle card
PLOT = "#232325"        # area di cronologia e registro (incassata)
ELEV = "#3A3A3C"        # controlli
ELEV_H = "#48484A"      # controlli al passaggio del mouse
SEP = "#48484A"         # filetti
GRIGLIA = "#2F2F32"     # linee verticali del tempo
TESTO = "#F5F5F7"
TESTO2 = "#A1A1A6"
BLU = "#0A5CD8"         # azione principale
BLU_H = "#1469EA"
BLU_P = "#0848AE"
LETT = "#64B5FF"        # lettori
SCRI = "#FF9F0A"        # scrittori
ERR = "#FF6B63"         # errori e violazioni
OK = "#30D158"          # esito regolare
BANDA = "#3D3115"       # fascia ambra scura: scrittura in corso
FUOCO = "#64B5FF"       # anello di focus da tastiera

# La scheda di catalogo: l'unico elemento "materiale" dell'interfaccia.
CARTA = "#EDEAE0"
CARTA_T = "#1D1D1F"
CARTA_T2 = "#5A5A5F"
CARTA_RIGA = "#CFCABC"
CARTA_ROSSA = "#C8493F"
CARTA_ERR = "#B3261E"


def fmt(x):
    """Numero con una cifra decimale e virgola, come in italiano."""
    return ("%.1f" % x).replace(".", ",")


def rrect(c, x1, y1, x2, y2, r=10, **kw):
    """Rettangolo con angoli arrotondati su un Canvas."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def scegli_font():
    """Famiglie di sistema: proporzionale e a spaziatura fissa."""
    if sys.platform == "darwin":
        return ".AppleSystemUIFont", "Menlo"
    if sys.platform.startswith("win"):
        return "Segoe UI", "Consolas"
    famiglie = set(tkfont.families())
    prop = next((f for f in ("Inter", "Cantarell", "Noto Sans", "DejaVu Sans")
                 if f in famiglie), "Helvetica")
    mono = next((f for f in ("JetBrains Mono", "Noto Sans Mono", "DejaVu Sans Mono")
                 if f in famiglie), "Courier")
    return prop, mono


class Card(tk.Frame):
    """Contenitore con angoli arrotondati; i widget vanno dentro `corpo`.

    Lo sfondo arrotondato è un Canvas posato sotto il contenuto; l'altezza
    della card segue quella del contenuto grazie al normale layout di Tk.
    """

    def __init__(self, master, pad=16, raggio=14, auto=False):
        super().__init__(master, bg=BG, bd=0, highlightthickness=0)
        self._raggio = raggio
        self._fondo = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self._fondo.place(x=0, y=0, relwidth=1, relheight=1)
        self._fondo.bind("<Configure>", self._ridisegna)
        self.corpo = tk.Frame(self, bg=CARD)
        self.corpo.pack(fill="both", expand=True, padx=pad, pady=pad)

    def _ridisegna(self, e):
        self._fondo.delete("all")
        rrect(self._fondo, 0, 0, e.width - 1, e.height - 1, self._raggio,
              fill=CARD, outline="")


class Pulsante(tk.Canvas):
    """Pulsante scuro con stati: normale, passaggio, premuto, focus, disattivo.

    I Button nativi di Tk su macOS ignorano i colori: questo resta leggibile
    ovunque, si usa anche da tastiera (Tab, Spazio, Invio).
    """

    def __init__(self, master, testo, comando, font, primario=False,
                 w=96, h=34, sfondo=BG):
        super().__init__(master, width=w, height=h, bg=sfondo,
                         highlightthickness=0, bd=0, takefocus=True)
        self._t, self._cmd, self._f, self._prim = testo, comando, font, primario
        self._larg, self._alt = w, h
        self._abil, self._hover, self._premuto, self._fuoco = True, False, False, False
        self.configure(cursor="pointinghand" if sys.platform == "darwin" else "hand2")
        self.bind("<Enter>", lambda e: self._set(_hover=True))
        self.bind("<Leave>", lambda e: self._set(_hover=False, _premuto=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(_premuto=self._abil))
        self.bind("<ButtonRelease-1>", self._rilascio)
        self.bind("<FocusIn>", lambda e: self._set(_fuoco=True))
        self.bind("<FocusOut>", lambda e: self._set(_fuoco=False))
        self.bind("<space>", lambda e: self.invoca())
        self.bind("<Return>", lambda e: self.invoca())
        self._disegna()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._disegna()

    def _rilascio(self, e):
        premuto = self._premuto
        self._set(_premuto=False)
        if premuto and self._abil and 0 <= e.x <= self._larg and 0 <= e.y <= self._alt:
            self._cmd()

    def invoca(self):
        if self._abil:
            self._cmd()

    def imposta_testo(self, testo):
        self._t = testo
        self._disegna()

    def abilita(self, si):
        self._abil = bool(si)
        self.configure(takefocus=bool(si))
        self._disegna()

    def _disegna(self):
        self.delete("all")
        if not self._abil:
            fill, col = "#2A2A2C", "#76767B"
        elif self._prim:
            fill = BLU_P if self._premuto else BLU_H if self._hover else BLU
            col = "#FFFFFF"
        else:
            fill = "#636366" if self._premuto else ELEV_H if self._hover else ELEV
            col = TESTO
        rrect(self, 1, 1, self._larg - 1, self._alt - 1, 9, fill=fill, outline="")
        if self._fuoco and self._abil:
            rrect(self, 1, 1, self._larg - 1, self._alt - 1, 9, fill="",
                  outline=FUOCO, width=2)
        self.create_text(self._larg / 2, self._alt / 2, text=self._t, fill=col,
                         font=self._f)


# ============================================================================
# 5. FINESTRA PRINCIPALE
# ============================================================================
LAB = 44        # larghezza della colonna con le etichette delle corsie
DX = 18         # margine destro della cronologia
RIGA = 16       # altezza di una corsia


class App:
    # Scorrimento automatico della cronologia: la vista "insegue" _target (px)
    # con un'animazione morbida finché _segui è vero; scorrendo a mano si
    # sospende, e riprende se si torna sulla posizione seguita.
    _segui = True
    _anim = None
    _target = 0.0

    def __init__(self, root):
        self.root = root
        root.title("Biblioteca Digitale — lettori e scrittori")
        root.configure(bg=BG)
        larghezza = min(1240, max(800, root.winfo_screenwidth() - 80))
        altezza = min(860, max(600, root.winfo_screenheight() - 100))
        root.geometry("%dx%d" % (larghezza, altezza))
        root.minsize(min(800, larghezza), min(600, altezza))

        self.q = queue.Queue()
        self.sim = None
        self.running = False
        self._ultimo = self._stato_vuoto()

        self._font()
        self._stili()
        self._costruisci()
        self._aggiorna_descrizione()
        self._ridisegna_tutto()

        mod = "Command" if sys.platform == "darwin" else "Control"
        root.bind_all("<%s-Return>" % mod, lambda e: self.b_avvia.invoca())
        root.bind_all("<%s-period>" % mod, lambda e: self.b_ferma.invoca())
        root.bind_all("<%s-p>" % mod, lambda e: self.b_pausa.invoca())
        root.protocol("WM_DELETE_WINDOW", self._chiudi)
        root.after(80, self._poll)

    # ------------------------------ preparazione ---------------------------
    @staticmethod
    def _stato_vuoto():
        return {"letture": 0, "scritture": 0, "incoerenti": 0, "violazioni": 0,
                "titolo": 0, "autore": 0, "dentro_l": [], "dentro_s": [],
                "media_l": 0.0, "media_s": 0.0, "max_s": 0.0, "soglia": 6.0,
                "attivo": False, "tempo": 0.0, "traccia": []}

    def _font(self):
        fam, mono = scegli_font()
        self.f = {
            "grande": (fam, 22, "bold"),
            "titolo": (fam, 14, "bold"),
            "corpo": (fam, 13),
            "corpo_b": (fam, 13, "bold"),
            "piccolo": (fam, 11),
            "piccolo_b": (fam, 11, "bold"),
            "corsia": (fam, 9),
            "corsia_b": (fam, 9, "bold"),
            "mono": (mono, 12),
            "log": (mono, 10),
            "mono_b": (mono, 15, "bold"),
        }
        self.fm = tkfont.Font(family=fam, size=11)
        self.fm_corsia = tkfont.Font(font=self.f["corsia_b"])

    def _stili(self):
        st = ttk.Style(self.root)
        st.theme_use("clam")
        st.configure("TCombobox", fieldbackground=ELEV, background=ELEV,
                     foreground=TESTO, arrowcolor=TESTO, bordercolor=SEP,
                     lightcolor=ELEV, darkcolor=ELEV, padding=5,
                     selectbackground=ELEV, selectforeground=TESTO)
        st.map("TCombobox",
               fieldbackground=[("readonly", ELEV), ("disabled", CARD)],
               foreground=[("disabled", "#76767B"), ("readonly", TESTO)],
               background=[("active", ELEV_H)],
               bordercolor=[("focus", FUOCO)],
               arrowcolor=[("disabled", "#76767B")])
        self.root.option_add("*TCombobox*Listbox.background", ELEV)
        self.root.option_add("*TCombobox*Listbox.foreground", TESTO)
        self.root.option_add("*TCombobox*Listbox.selectBackground", BLU)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        st.configure("Horizontal.TScale", background="#D1D1D6",
                     troughcolor=ELEV_H, bordercolor=BG, lightcolor="#D1D1D6",
                     darkcolor="#D1D1D6")
        st.map("Horizontal.TScale", background=[("active", "#FFFFFF")])
        st.configure("Vertical.TScrollbar", background=ELEV_H, troughcolor=PLOT,
                     bordercolor=PLOT, arrowcolor=TESTO2, lightcolor=ELEV_H,
                     darkcolor=ELEV_H, gripcount=0)
        st.map("Vertical.TScrollbar", background=[("active", "#636366")])

    # ------------------------------ costruzione ----------------------------
    def _costruisci(self):
        f = self.f
        r = self.root
        r.columnconfigure(0, weight=1)
        r.rowconfigure(1, weight=1)

        # --- barra superiore: titolo, pulsanti, controlli, descrizione ------
        bar = tk.Frame(r, bg=BG)
        bar.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 0))
        bar.columnconfigure(0, weight=1)

        tit = tk.Frame(bar, bg=BG)
        tit.grid(row=0, column=0, sticky="w")
        tk.Label(tit, text="Biblioteca Digitale", font=f["grande"],
                 fg=TESTO, bg=BG).pack(side="left")
        tk.Label(tit, text="Lettori e scrittori", font=f["corpo"],
                 fg=TESTO2, bg=BG).pack(side="left", padx=(12, 0), pady=(6, 0))

        pul = tk.Frame(bar, bg=BG)
        pul.grid(row=0, column=1, sticky="e")
        self.b_pausa = Pulsante(pul, "Pausa", self.pausa, f["corpo_b"])
        self.b_pausa.pack(side="left", padx=(0, 8))
        self.b_ferma = Pulsante(pul, "Ferma", self.ferma, f["corpo_b"])
        self.b_ferma.pack(side="left", padx=(0, 8))
        self.b_avvia = Pulsante(pul, "Avvia", self.avvia, f["corpo_b"],
                                primario=True)
        self.b_avvia.pack(side="left")
        self.b_ferma.abilita(False)
        self.b_pausa.abilita(False)

        ctrl = tk.Frame(bar, bg=BG)
        ctrl.grid(row=1, column=0, columnspan=2, sticky="w", pady=(14, 0))

        def gruppo(col, testo):
            g = tk.Frame(ctrl, bg=BG)
            g.grid(row=0, column=col, sticky="w", padx=(0, 24))
            tk.Label(g, text=testo, font=f["piccolo"], fg=TESTO2,
                     bg=BG).pack(anchor="w", pady=(0, 3))
            return g

        self._str_chiavi = list(STRATEGIE)
        self._scen_chiavi = list(SCENARI)
        g = gruppo(0, "Strategia")
        self.c_str = ttk.Combobox(g, state="readonly", width=26, font=f["corpo"],
                                  values=[STRATEGIE[k] for k in self._str_chiavi])
        self.c_str.current(self._str_chiavi.index("R"))
        self.c_str.pack()
        g = gruppo(1, "Scenario")
        self.c_scen = ttk.Combobox(g, state="readonly", width=12, font=f["corpo"],
                                   values=[SCENARI[k] for k in self._scen_chiavi])
        self.c_scen.current(self._scen_chiavi.index("starvation"))
        self.c_scen.pack()
        g = gruppo(2, "Velocità")
        riga = tk.Frame(g, bg=BG)
        riga.pack(anchor="w")
        self.v_vel = tk.DoubleVar(value=1.0)
        self.s_vel = ttk.Scale(riga, from_=0.5, to=4.0, orient="horizontal",
                               length=150, variable=self.v_vel,
                               command=self._cambia_velocita)
        self.s_vel.pack(side="left", pady=(4, 0))
        self.l_vel = tk.Label(riga, text="×1,0", font=f["mono"], fg=TESTO,
                              bg=BG, width=5, anchor="w")
        self.l_vel.pack(side="left", padx=(8, 0), pady=(3, 0))
        g = gruppo(3, "Aggiungi manualmente")
        riga = tk.Frame(g, bg=BG)
        riga.pack(anchor="w")
        self._manuali = {"L": 0, "S": 0}
        self.b_add_l = Pulsante(riga, "+ Lettore", lambda: self._aggiungi("L"),
                                f["corpo_b"], w=96, h=32)
        self.b_add_l.pack(side="left")
        self.n_l = tk.Label(riga, text="0", font=f["corpo_b"], fg=LETT, bg=BG,
                            width=3, anchor="w")
        self.n_l.pack(side="left", padx=(8, 12))
        self.b_add_s = Pulsante(riga, "+ Scrittore", lambda: self._aggiungi("S"),
                                f["corpo_b"], w=104, h=32)
        self.b_add_s.pack(side="left")
        self.n_s = tk.Label(riga, text="0", font=f["corpo_b"], fg=SCRI, bg=BG,
                            width=3, anchor="w")
        self.n_s.pack(side="left", padx=(8, 0))
        self.b_add_l.abilita(False)
        self.b_add_s.abilita(False)
        self.c_str.bind("<<ComboboxSelected>>", lambda e: self._aggiorna_descrizione())
        self.c_scen.bind("<<ComboboxSelected>>", lambda e: self._aggiorna_descrizione())

        self.l_desc = tk.Label(bar, text="", font=f["corpo"], fg=TESTO2, bg=BG,
                               justify="left", anchor="w")
        self.l_desc.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        bar.bind("<Configure>", lambda e: self.l_desc.configure(wraplength=e.width))

        # --- corpo: colonna sinistra (stato) e destra (tempo) ---------------
        main = tk.Frame(r, bg=BG)
        main.grid(row=1, column=0, sticky="nsew", padx=20, pady=16)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        # sinistra: registro a tutta altezza; destra: cronologia a tutta altezza
        sin = tk.Frame(main, bg=BG, width=480)
        sin.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        sin.grid_propagate(False)
        sin.columnconfigure(0, weight=1)
        sin.rowconfigure(0, weight=1)
        self._registro(sin)

        des = tk.Frame(main, bg=BG)
        des.grid(row=0, column=1, sticky="nsew")
        des.columnconfigure(0, weight=1)
        des.rowconfigure(0, weight=1)
        self._cronologia(des)

        # --- barra di stato -------------------------------------------------
        sb = tk.Frame(r, bg=BG)
        sb.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 12))
        sb.columnconfigure(0, weight=1)
        self.l_stato = tk.Label(sb, text="Pronto", font=f["piccolo"], fg=TESTO2,
                                bg=BG, anchor="w")
        self.l_stato.grid(row=0, column=0, sticky="w")
        mod = "⌘" if sys.platform == "darwin" else "Ctrl+"
        tk.Label(sb, text="%s↩ Avvia   %sP Pausa   %s. Ferma" % (mod, mod, mod),
                 font=f["piccolo"], fg=TESTO2, bg=BG).grid(row=0, column=1,
                                                           sticky="e")

    def _cronologia(self, des):
        f = self.f
        cc = Card(des)
        cc.grid(row=0, column=0, sticky="nsew")
        k = cc.corpo
        k.columnconfigure(0, weight=1)
        k.rowconfigure(2, weight=1)

        testa = tk.Frame(k, bg=CARD)
        testa.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        testa.columnconfigure(0, weight=1)
        tk.Label(testa, text="Cronologia", font=f["titolo"], fg=TESTO,
                 bg=CARD).grid(row=0, column=0, sticky="w")
        self.leg = tk.Canvas(testa, height=20, width=10, bg=CARD,
                             highlightthickness=0, bd=0)
        self.leg.grid(row=0, column=1, sticky="e")
        self._legenda()

        self.asse = tk.Canvas(k, width=10, height=22, bg=PLOT,
                              highlightthickness=0, bd=0)
        self.asse.grid(row=1, column=0, sticky="ew")
        self.tl = tk.Canvas(k, width=10, height=10, bg=PLOT,
                            highlightthickness=0, bd=0)
        self.tl.grid(row=2, column=0, sticky="nsew")
        sbv = ttk.Scrollbar(k, orient="vertical", command=self.tl.yview)
        sbv.grid(row=2, column=1, sticky="ns")
        self.tl.configure(yscrollcommand=sbv.set)
        self.tl.bind("<Configure>", lambda e: self._disegna_cronologia(self._ultimo))
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.tl.bind(ev, self._rotella)
        # Tk 9 (Python 3.14 con python-tk) manda lo scorrimento a due dita
        # del trackpad come <TouchpadScroll>, non come <MouseWheel>.
        for w in (self.tl, self.asse, k):
            try:
                w.bind("<TouchpadScroll>", self._touchpad)
            except tk.TclError:      # Tk 8.x: evento sconosciuto, basta la rotella
                break

    def _registro(self, des):
        f = self.f
        cr = Card(des)
        cr.grid(row=0, column=0, sticky="nsew")
        k = cr.corpo
        k.columnconfigure(0, weight=1)
        k.rowconfigure(1, weight=1)
        tk.Label(k, text="Registro", font=f["titolo"], fg=TESTO, bg=CARD,
                 anchor="w").grid(row=0, column=0, columnspan=2, sticky="w",
                                  pady=(0, 8))
        self.log = tk.Text(k, bg=PLOT, fg=TESTO, font=f["log"], wrap="word",
                           relief="flat", bd=0, highlightthickness=0,
                           padx=10, pady=6, spacing1=6, state="disabled",
                           insertbackground=TESTO, selectbackground=BLU,
                           width=10, height=4, cursor="arrow")
        self.log.grid(row=1, column=0, sticky="nsew")
        sbv = ttk.Scrollbar(k, orient="vertical", command=self.log.yview)
        sbv.grid(row=1, column=1, sticky="ns")
        self.log.configure(yscrollcommand=sbv.set)
        # Elenco puntato: il tempo fa da "puntino", il testo parte alla tacca
        # successiva e, se va a capo, le righe seguenti restano allineate al
        # testo (rientro sospeso) invece di tornare sotto il tempo.
        larg = tkfont.Font(font=f["log"]).measure("000,0 s") + 8
        self.log.tag_configure("voce", lmargin1=0, lmargin2=larg, tabs=(larg,))
        self.log.tag_configure("ora", foreground=TESTO2)
        self.log.tag_configure("lettore", foreground=LETT)
        self.log.tag_configure("scrittore", foreground=SCRI)
        self.log.tag_configure("errore", foreground=ERR,
                               font=(f["log"][0], f["log"][1], "bold"))
        self.log.tag_configure("sistema", foreground=TESTO2)
        self._log_vuoto()

    def _log_vuoto(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", "Gli eventi compariranno qui.\n", "sistema")
        self.log.configure(state="disabled")

    # ------------------------------ legenda --------------------------------
    def _legenda(self):
        c = self.leg
        c.delete("all")
        f = self.f["piccolo"]
        y = 10
        x = 0

        def testo(x, t):
            c.create_text(x, y, text=t, anchor="w", fill=TESTO2, font=f)
            return x + self.fm.measure(t) + 18

        c.create_line(x, y, x + 22, y, fill=TESTO2, width=2, dash=(4, 3))
        x = testo(x + 28, "In attesa")
        rrect(c, x, y - 6, x + 22, y + 6, 5, fill=LETT, outline="")
        x = testo(x + 28, "Dentro")
        c.create_rectangle(x, y - 8, x + 22, y + 8, fill=BANDA, outline=SCRI)
        x = testo(x + 28, "Scrittura in corso")
        rrect(c, x, y - 6, x + 22, y + 6, 5, fill=LETT, outline=ERR, width=2)
        x = testo(x + 28, "Conflitto")
        c.configure(width=int(x))

    # ------------------------------ comandi --------------------------------
    def _cambia_velocita(self, valore):
        v = round(float(valore) * 2) / 2
        if abs(v - float(valore)) > 1e-9:
            self.v_vel.set(v)
        self.l_vel.configure(text="×%s" % fmt(v))
        # A simulazione in corso la nuova velocità vale subito.
        if self.running and self.sim is not None and v != self.sim.velocita:
            self.sim.imposta_velocita(v)
            self._scrivi_log(self.sim._tempo(), "Velocità ×%s" % fmt(v), "sistema")

    def _aggiorna_descrizione(self):
        k = self._str_chiavi[self.c_str.current()]
        sc = self._scen_chiavi[self.c_scen.current()]
        self.l_desc.configure(
            text="%s\n%s" % (DESCRIZIONI_STRATEGIA[k], DESCRIZIONI_SCENARIO[sc]))

    def _aggiungi(self, tipo):
        """Lancia subito un lettore o uno scrittore e aggiorna il contatore."""
        if not (self.running and self.sim is not None):
            return
        if self.sim.aggiungi(tipo):
            self._manuali[tipo] += 1
            self.n_l.configure(text=str(self._manuali["L"]))
            self.n_s.configure(text=str(self._manuali["S"]))
        else:
            self._abilita_manuali(False)

    def _abilita_manuali(self, si):
        self.b_add_l.abilita(si)
        self.b_add_s.abilita(si)

    def _controlli(self, attivi):
        self.c_str.configure(state="readonly" if attivi else "disabled")
        self.c_scen.configure(state="readonly" if attivi else "disabled")
        # la velocità resta regolabile anche mentre la simulazione gira

    def avvia(self):
        if self.running:
            return
        pol = self._str_chiavi[self.c_str.current()]
        scen = self._scen_chiavi[self.c_scen.current()]
        vel = round(self.v_vel.get() * 2) / 2
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self._ultimo = self._stato_vuoto()
        self._segui = True
        self.sim = Simulazione(pol, scen, vel, self._cb_evento, self._cb_fine)
        self.running = True
        self.b_avvia.abilita(False)
        self.b_ferma.abilita(True)
        self.b_pausa.imposta_testo("Pausa")
        self.b_pausa.abilita(True)
        self._controlli(False)
        self._manuali = {"L": 0, "S": 0}
        self.n_l.configure(text="0")
        self.n_s.configure(text="0")
        self._abilita_manuali(True)
        self.sim.avvia()

    def ferma(self):
        if self.running and self.sim is not None:
            self.sim.ferma()
            self.b_ferma.abilita(False)
            self.b_pausa.imposta_testo("Pausa")
            self.b_pausa.abilita(False)
            self._abilita_manuali(False)

    def pausa(self):
        """Mette in pausa o riprende la simulazione (non la termina)."""
        if not (self.running and self.sim is not None):
            return
        if self.sim.in_pausa:
            self.sim.riprendi()
            self.b_pausa.imposta_testo("Pausa")
            self._abilita_manuali(True)
        elif self.sim.metti_in_pausa():
            self.b_pausa.imposta_testo("Riprendi")
            self._abilita_manuali(False)

    def _chiudi(self):
        if self.sim is not None:
            self.sim.ferma()
        self.root.destroy()

    # I callback girano nei thread del motore: pubblicano solo nella coda.
    def _cb_evento(self, t, msg, tag):
        self.q.put(("ev", t, msg, tag))

    def _cb_fine(self, riepilogo):
        self.q.put(("fine", riepilogo))

    # ------------------------------ ciclo di aggiornamento -----------------
    def _poll(self):
        fine = None
        try:
            for _ in range(300):
                voce = self.q.get_nowait()
                if voce[0] == "ev":
                    self._scrivi_log(voce[1], voce[2], voce[3])
                else:
                    fine = voce[1]
        except queue.Empty:
            pass
        if self.sim is not None and (self.running or fine is not None):
            s = self.sim.stato()
            self._ultimo = s
            self._aggiorna(s)
            if fine is not None:
                self._finisci(fine, s)
        self.root.after(50, self._poll)

    def _scrivi_log(self, t, msg, tag):
        al_fondo = self.log.yview()[1] >= 0.99
        self.log.configure(state="normal")
        self.log.insert("end", "%5s s" % fmt(t), ("voce", "ora"))
        self.log.insert("end", "\t", "voce")
        self.log.insert("end", msg, ("voce", tag))
        self.log.insert("end", "\n", "voce")
        righe = int(self.log.index("end-1c").split(".")[0])
        if righe > 1500:
            self.log.delete("1.0", "%d.0" % (righe - 1500))
        self.log.configure(state="disabled")
        if al_fondo:
            self.log.see("end")

    def _riassunto(self, s):
        return ("letture %d · scritture %d · incoerenti %d · violazioni %d"
                % (s["letture"], s["scritture"], s["incoerenti"], s["violazioni"]))

    def _aggiorna(self, s):
        if self.running:
            self.l_stato.configure(
                text="%s · %s s · %d utenti · dentro: %d lettori, %d scrittori · %s"
                % ("In pausa" if s["in_pausa"] else "In corso",
                   fmt(s["tempo"]), len(s["traccia"]), len(s["dentro_l"]),
                   len(s["dentro_s"]), self._riassunto(s)))
        self._disegna_cronologia(s)

    def _finisci(self, r, s):
        self.running = False
        self.b_avvia.abilita(True)
        self.b_ferma.abilita(False)
        self.b_pausa.imposta_testo("Pausa")
        self.b_pausa.abilita(False)
        self._abilita_manuali(False)
        self._controlli(True)
        # Il riepilogo è su più voci brevi, così nessun valore va a capo
        # a metà (per esempio «0,2» e «s» su righe diverse).
        t = r["tempo"]
        self._scrivi_log(t, "Fine · %s · %s" % (r["strategia"], r["scenario"]),
                         "sistema")
        self._scrivi_log(t, "%d letture · %d scritture"
                         % (r["letture"], r["scritture"]), "sistema")
        self._scrivi_log(t, "%d incoerenti · %d violazioni"
                         % (r["incoerenti"], r["violazioni"]), "sistema")
        self._scrivi_log(t, "Attesa max scrittore: %s s" % fmt(r["max_s"]),
                         "sistema")
        self.l_stato.configure(text="Concluso · %s s · %s · %s · %s" % (
            fmt(r["tempo"]), r["strategia"], r["scenario"], self._riassunto(s)))

    # ------------------------------ disegno --------------------------------
    def _ridisegna_tutto(self):
        self._disegna_cronologia(self._ultimo)

    def _rotella(self, e):
        su = e.num == 4 or getattr(e, "delta", 0) > 0
        self.tl.yview_scroll(-2 if su else 2, "units")
        self._scroll_manuale()

    def _altezza_regione(self):
        try:
            return float(str(self.tl.cget("scrollregion")).split()[3])
        except (IndexError, ValueError):
            return 0.0

    def _scroll_manuale(self):
        """Dopo uno scorrimento a mano: ferma l'animazione e decide se seguire."""
        if self._anim is not None:
            self.root.after_cancel(self._anim)
            self._anim = None
        alto = self._altezza_regione()
        if alto > 0:
            self._segui = abs(self.tl.yview()[0] * alto - self._target) < 4

    def _avvia_scroll(self):
        if self._anim is None:
            self._anim = self.root.after(0, self._passo_scroll)

    def _passo_scroll(self):
        """Un passo di animazione verso _target (ogni ~16 ms)."""
        self._anim = None
        alto = self._altezza_regione()
        if alto <= 0:
            return
        c = self.tl
        cima = c.yview()[0] * alto
        d = self._target - cima
        if abs(d) < 4:
            if d:
                c.yview_moveto(self._target / alto)
            return
        c.yview_moveto((cima + d * 0.3) / alto)
        self._anim = self.root.after(16, self._passo_scroll)

    def _touchpad(self, e):
        """Scorrimento a due dita: sposta la cronologia pixel per pixel."""
        try:
            dx, dy = (float(v) for v in self.root.tk.splitlist(
                self.root.tk.call("tk::PreciseScrollDeltas", e.delta)))
            regione = [float(v) for v in str(self.tl.cget("scrollregion")).split()]
        except (tk.TclError, ValueError):
            return
        alto = (regione[3] - regione[1]) if len(regione) == 4 else 0.0
        if alto > 0 and dy:
            self.tl.yview_moveto(self.tl.yview()[0] - dy / alto)
            self._scroll_manuale()
        return "break"

    def _disegna_cronologia(self, s):
        c, ax = self.tl, self.asse
        f = self.f
        w = max(c.winfo_width(), 300)
        vista = max(c.winfo_height(), 60)
        c.delete("all")
        ax.delete("all")

        traccia = sorted(s["traccia"], key=lambda r: r[2])
        now = s["tempo"]
        tmax = max(10.0, now * 1.04)
        larg = w - LAB - DX

        def X(t):
            return LAB + t / tmax * larg

        # asse del tempo
        passo = next((p for p in (1, 2, 5, 10, 15, 30, 60, 120)
                      if tmax / p <= 12), 120)
        H = max(vista, len(traccia) * RIGA + 8)
        t = 0
        while t <= tmax:
            ax.create_text(X(t), 11, text="%d s" % t, fill=TESTO2,
                           font=f["piccolo"])
            c.create_line(X(t), 0, X(t), H, fill=GRIGLIA)
            t += passo

        if not traccia:
            c.create_text(w / 2, vista / 2,
                          text="Premi Avvia per far partire la simulazione.",
                          fill=TESTO2, font=f["corpo"])
            c.configure(scrollregion=(0, 0, w, vista))
            return

        interv = [(k, uid, g, u if u is not None else now)
                  for k, uid, a, g, u in traccia if g is not None]

        def conflitto(k, uid, g, ue):
            for k2, uid2, g2, ue2 in interv:
                if (k2, uid2) == (k, uid) or (k == "L" and k2 == "L"):
                    continue
                if g < ue2 - 1e-3 and ue > g2 + 1e-3:
                    return True
            return False

        # fasce ambra: uno scrittore sta modificando la scheda
        for k, uid, g, ue in interv:
            if k == "S":
                c.create_rectangle(X(g), 0, X(ue), H, fill=BANDA, outline="")

        for i, (k, uid, a, g, u) in enumerate(traccia):
            y = i * RIGA + RIGA / 2 + 4
            col = LETT if k == "L" else SCRI
            c.create_text(LAB - 8, y, text="%s%d" % (k, uid), anchor="e",
                          fill=col, font=f["corsia_b"] if k == "S" else f["corsia"])
            fine_att = g if g is not None else now
            attesa = fine_att - a
            starv = k == "S" and attesa > s["soglia"]
            if attesa > 0.02:
                c.create_line(X(a), y, X(fine_att), y,
                              fill=ERR if starv else col, width=2, dash=(4, 3))
            if g is not None:
                ue = u if u is not None else now
                x1, x2 = X(g), max(X(ue), X(g) + 4)
                if conflitto(k, uid, g, ue):
                    rrect(c, x1, y - 3, x2, y + 3, 3, fill=col, outline=ERR, width=1.5)
                    c.create_text(x2 + 6, y, text="!", anchor="w", fill=ERR,
                                  font=f["corsia_b"])
                else:
                    rrect(c, x1, y - 3, x2, y + 3, 3, fill=col, outline="")
            if starv:
                x_testo = (X(u if u is not None else now) + 8
                           if g is not None else X(fine_att) + 8)
                testo = "attesa %s s" % fmt(attesa)
                tw = self.fm_corsia.measure(testo)
                if x_testo + tw <= w - 6:
                    c.create_text(x_testo, y, text=testo, anchor="w",
                                  fill=ERR, font=f["corsia_b"])
                else:
                    # Niente spazio a destra: l'etichetta va sulla linea
                    # d'attesa, a sinistra della barra, su fondo pieno.
                    x_fine = X(fine_att) - 8
                    c.create_rectangle(x_fine - tw - 6, y - 7, x_fine + 3, y + 7,
                                       fill=PLOT, outline="")
                    c.create_text(x_fine, y, text=testo, anchor="e",
                                  fill=ERR, font=f["corsia_b"])

        if s["attivo"]:
            c.create_line(X(now), 0, X(now), H, fill="#8E8E93")

        c.configure(scrollregion=(0, 0, w, H))
        # La vista scende insieme ai nuovi utenti, ma appena uno scrittore
        # è in attesa la sua riga non esce più dalla vista: la vista si
        # ferma con lo scrittore esattamente sulla prima riga in alto e
        # riprende a scendere quando lo scrittore entra.
        cima = max(0.0, H - vista)
        for i, (k, uid, a, g, u) in enumerate(traccia):
            if k == "S" and g is None:
                cima = min(cima, max(0.0, i * RIGA + 2))
                break
        self._target = cima
        if self._segui:
            self._avvia_scroll()


def main():
    parser = argparse.ArgumentParser(description="Biblioteca Digitale: simulazione lettori-scrittori.")
    parser.add_argument("--serve", action="store_true", help="Avvia l'API Python per la GUI web.")
    parser.add_argument("--host", default="127.0.0.1", help="Indirizzo di ascolto dell'API.")
    parser.add_argument("--port", type=int, default=4174, help="Porta dell'API (predefinita: 4174).")
    args = parser.parse_args()

    if args.serve:
        servizio = ServizioWeb()
        server = ThreadingHTTPServer((args.host, args.port), crea_handler(servizio))
        print(
            "Motore Python della Biblioteca Digitale in ascolto su "
            "http://%s:%d" % (args.host, args.port),
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return

    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
