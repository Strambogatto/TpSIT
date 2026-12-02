import { useCallback, useEffect, useState } from 'react';
import './PythonSimulator.css';

const initialState = {
  letture: 0,
  scritture: 0,
  incoerenti: 0,
  violazioni: 0,
  titolo: 0,
  autore: 0,
  dentro_l: [],
  dentro_s: [],
  media_l: 0,
  media_s: 0,
  max_s: 0,
  attivo: false,
  in_pausa: false,
  tempo: 0,
  traccia: [],
  eventi: [],
  riepilogo: null,
};

const strategies = [
  { value: 'N', label: 'Nessuna sincronizzazione' },
  { value: 'R', label: 'Priorità ai lettori' },
  { value: 'W', label: 'Priorità agli scrittori' },
  { value: 'F', label: 'Equa · tornello FIFO' },
];

const scenarios = [
  { value: 'casuale', label: 'Casuale · 30 utenti' },
  { value: 'starvation', label: 'Starvation · 27 lettori' },
  { value: 'manuale', label: 'Manuale · aggiungi utenti' },
];

function seconds(value) {
  return Number(value || 0).toFixed(1).replace('.', ',');
}

function Timeline({ state }) {
  const maxTime = Math.max(state.tempo, 1);
  const rows = state.traccia.slice(-8);

  if (!rows.length) {
    return <p className="simulator-empty">Avvia una simulazione per osservare gli accessi.</p>;
  }

  return (
    <div className="simulator-timeline">
      {rows.map(([type, id, arrival, entry, exit]) => {
        const endOfWait = entry ?? state.tempo;
        const endOfWork = exit ?? state.tempo;
        const waitStart = Math.min(100, (arrival / maxTime) * 100);
        const waitWidth = Math.max(0, ((endOfWait - arrival) / maxTime) * 100);
        const workStart = Math.min(100, (endOfWait / maxTime) * 100);
        const workWidth = Math.max(0.7, ((endOfWork - endOfWait) / maxTime) * 100);

        return (
          <div className="simulator-timeline-row" key={`${type}-${id}`}>
            <span className={type === 'L' ? 'timeline-reader' : 'timeline-writer'}>{type}{id}</span>
            <div className="timeline-track" aria-label={`${type === 'L' ? 'Lettore' : 'Scrittore'} ${id}`}>
              {waitWidth > 0 && <span className={`timeline-wait ${type === 'S' && entry === null ? 'waiting-writer' : ''}`} style={{ left: `${waitStart}%`, width: `${waitWidth}%` }} />}
              {entry !== null && <span className={`timeline-access ${type === 'L' ? 'access-reader' : 'access-writer'}`} style={{ left: `${workStart}%`, width: `${Math.min(workWidth, 100 - workStart)}%` }} />}
            </div>
          </div>
        );
      })}
      <div className="timeline-axis"><span>0 s</span><span>{seconds(state.tempo)} s</span></div>
    </div>
  );
}

export default function PythonSimulator() {
  const [state, setState] = useState(initialState);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  const [strategy, setStrategy] = useState('R');
  const [scenario, setScenario] = useState('starvation');
  const [speed, setSpeed] = useState(1);
  const [pending, setPending] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const response = await fetch('/api/simulator/state');
      if (!response.ok) throw new Error('Il motore Python non risponde.');
      const nextState = await response.json();
      setState(nextState);
      setReady(true);
      setError('');
    } catch (requestError) {
      setReady(false);
      setError(requestError.message || 'Impossibile raggiungere il motore Python.');
    }
  }, []);

  useEffect(() => {
    refresh();
    const interval = window.setInterval(refresh, 450);
    return () => window.clearInterval(interval);
  }, [refresh]);

  const send = async (action, data = {}) => {
    setPending(true);
    try {
      const response = await fetch(`/api/simulator/${action}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.errore || 'Il comando non è riuscito.');
      setState(result);
      setSpeed(result.velocita ?? speed);
      setError('');
    } catch (requestError) {
      setError(requestError.message || 'Il comando non è riuscito.');
    } finally {
      setPending(false);
    }
  };

  const running = Boolean(state.attivo);
  const stateLabel = !ready
    ? 'COLLEGAMENTO…'
    : running
      ? state.in_pausa ? 'IN PAUSA' : 'IN ESECUZIONE'
      : state.riepilogo ? 'SIMULAZIONE CONCLUSA' : 'PRONTA';

  return (
    <section className="python-simulator" aria-label="Applicazione Python per simulare il problema dei Lettori-Scrittori">
      <div className="simulator-window-bar">
        <div className="simulator-window-brand">
          <span className="simulator-app-icon">B</span>
          <span>Biblioteca Digitale <small>· SIMULATORE PYTHON</small></span>
        </div>
        <span className={`simulator-status ${running ? 'status-running' : ready ? 'status-ready' : ''}`}>
          <i />{stateLabel}
        </span>
      </div>

      <div className="simulator-controls">
        <label className="simulator-select">
          <span>STRATEGIA</span>
          <select aria-label="Strategia di sincronizzazione" disabled={running} value={strategy} onChange={(event) => setStrategy(event.target.value)}>
            {strategies.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </label>
        <label className="simulator-select">
          <span>SCENARIO</span>
          <select aria-label="Scenario della simulazione" disabled={running} value={scenario} onChange={(event) => setScenario(event.target.value)}>
            {scenarios.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </label>
        <label className="simulator-speed">
          <span>VELOCITÀ <b>×{seconds(speed)}</b></span>
          <input
            type="range"
            min="0.5"
            max="4"
            step="0.5"
            value={speed}
            aria-label="Velocità della simulazione"
            onChange={(event) => setSpeed(Number(event.target.value))}
            onPointerUp={() => { if (running) send('speed', { velocita: speed }); }}
            onKeyUp={() => { if (running) send('speed', { velocita: speed }); }}
          />
        </label>
        <div className="simulator-action-buttons">
          {!running ? (
            <button type="button" className="sim-button sim-start" disabled={!ready || pending} onClick={() => send('start', { strategia: strategy, scenario, velocita: speed })}>
              <span>▶</span> Avvia
            </button>
          ) : (
            <>
              <button type="button" className="sim-button sim-pause" disabled={pending} onClick={() => send(state.in_pausa ? 'resume' : 'pause')}>
                <span>{state.in_pausa ? '▶' : 'Ⅱ'}</span> {state.in_pausa ? 'Riprendi' : 'Pausa'}
              </button>
              <button type="button" className="sim-button sim-stop" disabled={pending} onClick={() => send('stop')}>
                <span>■</span> Ferma
              </button>
            </>
          )}
        </div>
        <div className="simulator-manual-buttons">
          <span>AGGIUNGI</span>
          <button type="button" disabled={!running || state.in_pausa || pending} onClick={() => send('user', { tipo: 'L' })}>＋ Lettore</button>
          <button type="button" disabled={!running || state.in_pausa || pending} onClick={() => send('user', { tipo: 'S' })}>＋ Scrittore</button>
        </div>
      </div>

      {error && <div className="simulator-error" role="alert">{error}</div>}

      <div className="simulator-metrics">
        <article className="simulator-metric"><span>LETTURE</span><b className="metric-reader">{state.letture}</b><small>in corso <i>{state.dentro_l.length}</i></small></article>
        <article className="simulator-metric"><span>SCRITTURE</span><b className="metric-writer">{state.scritture}</b><small>in corso <i>{state.dentro_s.length}</i></small></article>
        <article className={`simulator-metric ${state.incoerenti ? 'metric-warning' : ''}`}><span>SCHEDE INCOERENTI</span><b>{state.incoerenti}</b><small>titolo <i>{state.titolo}</i> · autore <i>{state.autore}</i></small></article>
        <article className={`simulator-metric ${state.violazioni ? 'metric-warning' : ''}`}><span>CONFLITTI</span><b>{state.violazioni}</b><small>attesa max <i>{seconds(state.max_s)} s</i></small></article>
      </div>

      <div className="simulator-workspace">
        <section className="simulator-panel catalog-panel">
          <div className="simulator-panel-heading"><span>RISORSA CONDIVISA</span><b className={state.titolo === state.autore ? 'catalog-coherent' : 'catalog-incoherent'}><i />{state.titolo === state.autore ? 'COERENTE' : 'INCOERENTE'}</b></div>
          <div className="simulator-catalog-book">
            <span className="catalog-book-mark">B</span>
            <div><small>SCHEDA BIBLIOGRAFICA · REVISIONE {state.titolo}</small><strong>Il catalogo digitale</strong><span>Autore · Biblioteca condivisa</span></div>
          </div>
          <div className="catalog-fields"><span>TITOLO <b>{state.titolo}</b></span><i>↔</i><span>AUTORE <b>{state.autore}</b></span></div>
          <div className="catalog-note"><i /> Un lettore confronta due campi della stessa scheda.</div>
        </section>

        <section className="simulator-panel timeline-panel">
          <div className="simulator-panel-heading"><span>CRONOLOGIA DEGLI ACCESSI</span><b>{seconds(state.tempo)} s</b></div>
          <div className="timeline-legend"><span><i className="legend-dashed" />In attesa</span><span><i className="legend-reader" />Lettura</span><span><i className="legend-writer" />Scrittura</span></div>
          <Timeline state={state} />
        </section>

        <section className="simulator-panel log-panel">
          <div className="simulator-panel-heading"><span>REGISTRO EVENTI</span><b>{state.eventi.length} EVENTI</b></div>
          {state.eventi.length ? (
            <div className="simulator-event-list" aria-live="polite">
              {state.eventi.slice(-5).reverse().map((event, index) => (
                <div className="simulator-event" key={`${event.tempo}-${index}`}>
                  <time>{seconds(event.tempo)} s</time>
                  <span className={`event-tag event-${event.tag}`}>{event.messaggio}</span>
                </div>
              ))}
            </div>
          ) : <p className="simulator-empty">Gli eventi compariranno qui.</p>}
        </section>
      </div>

      <div className="simulator-bottom-bar">
        <span><i className={`simulator-runtime-dot ${ready ? 'runtime-online' : ''}`} /> Motore Python · threading.Thread + FSemaforo</span>
        <span>Tempo simulazione <b>{seconds(state.tempo)} s</b></span>
        <span>Attesa media · lettori <b>{seconds(state.media_l)} s</b> · scrittori <b>{seconds(state.media_s)} s</b></span>
      </div>
    </section>
  );
}
