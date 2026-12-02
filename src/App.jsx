import { useCallback, useEffect, useRef, useState } from 'react';
import './App.css';
import PythonSimulator from './PythonSimulator';
import slidePreview from '../Fonti/dancing-cat-dance.webp';

const slides = [
  {
    section: 'PROGETTO 04 · SISTEMI CONCORRENTI',
    title: 'Biblioteca\ndigitale',
    subtitle: 'Una risorsa condivisa. Molti lettori. Uno scrittore alla volta.',
    body: 'Il problema dei Lettori-Scrittori, raccontato come una storia di accessi, attese e scelte di equità.',
    signature: 'Dalla ciurma KIRK',
    visual: { type: 'cover', label: 'UNA STORIA DI CONCORRENZA', caption: 'La biblioteca è aperta. Il catalogo è uno.' },
  },
  {
    section: '01 · IL CONTESTO',
    title: 'Una biblioteca,\nmolti accessi.',
    subtitle: 'Libri e informazioni a disposizione di tutti.',
    body: 'Il progetto immagina una biblioteca digitale in cui più utenti consultano insieme il catalogo, mentre i bibliotecari lo aggiornano.',
    points: [
      'Lettori: consultano libri e informazioni senza modificarli.',
      'Scrittori: aggiungono, eliminano o modificano le schede.',
      'Obiettivo: accessi concorrenti sicuri e dati coerenti.',
    ],
    visual: { type: 'roles', label: 'DUE RUOLI · UNA RISORSA', caption: 'La stessa biblioteca, due modi di accedervi.' },
  },
  {
    section: '02 · IL PROBLEMA',
    title: 'Lettori e scrittori\nnon entrano allo stesso modo.',
    subtitle: 'Una risorsa condivisa, due regole di accesso.',
    body: 'Più lettori possono usare la stessa risorsa contemporaneamente. Chi scrive, invece, deve averla in esclusiva.',
    points: [
      'Più lettori: accesso simultaneo.',
      'Uno scrittore: accesso esclusivo.',
      'Durante una scrittura, nessun altro può accedere.',
    ],
    visual: { type: 'access', label: 'REGOLE DI ACCESSO', caption: 'La scrittura mette in pausa tutti gli altri.' },
  },
  {
    section: '03 · LETTORI CONCORRENTI',
    title: 'Leggere insieme\nè possibile.',
    subtitle: 'Cinque persone possono consultare la stessa scheda.',
    body: 'La lettura non modifica i dati del catalogo: più thread lettori possono lavorare nello stesso momento senza interferire.',
    points: [
      'Nessun conflitto tra operazioni di sola lettura.',
      'I dati restano invariati.',
      'Più disponibilità e velocità per il servizio.',
    ],
    visual: { type: 'readers', label: 'ACCESSO IN LETTURA', caption: 'Cinque lettori. Una scheda. Nessuna interferenza.' },
  },
  {
    section: '04 · SCRITTORI ESCLUSIVI',
    title: 'Scrivere richiede\nun accesso esclusivo.',
    subtitle: 'Una modifica alla volta, per proteggere il catalogo.',
    body: 'Se due scrittori modificano insieme gli stessi dati, o un lettore entra durante una modifica, il risultato può diventare incoerente.',
    points: [
      'Inserire un nuovo libro.',
      'Eliminare un libro.',
      'Modificare o aggiornare una scheda bibliografica.',
    ],
    visual: { type: 'operations', label: 'IL BIBLIOTECARIO AGGIORNA', caption: 'Durante la modifica, la risorsa resta riservata.' },
  },
  {
    section: '05 · THREAD E RISORSE',
    title: 'Chi lavora,\ne su cosa?',
    subtitle: 'Prima di sincronizzare, individuiamo gli elementi in gioco.',
    body: 'I thread lettori consultano i libri; i thread scrittori modificano il catalogo. Entrambi incontrano risorse condivise.',
    points: [
      'Catalogo digitale e schede dei libri.',
      'Contatore dei lettori attivi.',
      'Mutex e semafori di sincronizzazione.',
    ],
    visual: { type: 'resources', label: 'MAPPA DEL SISTEMA', caption: 'Anche il contatore dei lettori è una risorsa condivisa.' },
  },
  {
    section: '06 · SEZIONI CRITICHE',
    title: 'Proteggere il contatore.\nBloccare la risorsa.',
    subtitle: 'Due strumenti, due responsabilità diverse.',
    body: 'Le sezioni critiche sono le parti del programma che accedono alle risorse condivise o le modificano.',
    points: [
      'mutex_lettori protegge il contatore dagli aggiornamenti simultanei.',
      'lock garantisce accesso esclusivo alla risorsa.',
      'La sincronizzazione mantiene coerente il catalogo.',
    ],
    visual: { type: 'locks', label: 'STRUMENTI DI SINCRONIZZAZIONE', caption: 'Ogni lock protegge una sezione critica.' },
  },
  {
    section: '07 · IMPLEMENTAZIONE',
    title: 'Un protocollo\nper ogni accesso.',
    subtitle: 'Il primo lettore apre la strada. L’ultimo la libera.',
    body: 'Il contatore distingue il primo e l’ultimo lettore; gli scrittori acquisiscono il lock prima di modificare il catalogo.',
    points: [
      'Lettore: acquisisce mutex_lettori e incrementa il contatore.',
      'Primo lettore: acquisisce rw_lock; ultimo lettore: lo rilascia.',
      'Scrittore: acquisisce lock, modifica il catalogo, lo rilascia.',
    ],
    visual: { type: 'protocol', label: 'LETTORI INSIEME · SCRITTORI UNO ALLA VOLTA', caption: 'Il lock separa la lettura condivisa dalla scrittura esclusiva.' },
  },
  {
    section: '08 · IL RISCHIO',
    title: 'Quando l’attesa\nnon finisce mai.',
    subtitle: 'Starvation: un thread può restare in attesa indefinitamente.',
    body: 'Il problema non è soltanto chi accede alla risorsa, ma chi continua a essere rimandato quando gli accessi si susseguono.',
    points: [
      'La priorità assegnata a una categoria influisce sull’altra.',
      'Arrivi continui possono prolungare l’attesa.',
      'Esistono tre strategie: priorità ai lettori, agli scrittori o fairness.',
    ],
    visual: { type: 'starvation', label: 'UNA CODA, UN’ATTESA', caption: 'La correttezza deve includere anche il tempo di attesa.' },
  },
  {
    section: '09 · STRATEGIA 01',
    title: 'Priorità ai lettori.',
    subtitle: 'Accesso rapido per chi consulta.',
    body: 'I lettori possono entrare rapidamente e condividere la risorsa mentre nessuno sta scrivendo.',
    points: [
      'La lettura resta fluida anche con più utenti.',
      'Nuovi lettori possono continuare ad arrivare.',
      'Uno scrittore potrebbe aspettare indefinitamente.',
    ],
    visual: { type: 'readerPriority', label: 'READER-FIRST', caption: 'Scorrevole per i lettori, rischiosa per chi scrive.' },
  },
  {
    section: '10 · STRATEGIA 02',
    title: 'Priorità agli scrittori.',
    subtitle: 'Se uno scrittore aspetta, i nuovi lettori attendono.',
    body: 'Quando c’è uno scrittore in coda, i nuovi lettori vengono bloccati finché la scrittura non è terminata.',
    points: [
      'L’attesa dello scrittore viene protetta.',
      'Le nuove letture non possono superarlo.',
      'Il servizio può rallentare per i lettori.',
    ],
    visual: { type: 'writerPriority', label: 'WRITER-FIRST', caption: 'L’attesa dello scrittore blocca i nuovi ingressi.' },
  },
  {
    section: '11 · STRATEGIA 03',
    title: 'Una politica equa.',
    subtitle: 'L’ordine di arrivo può diventare una regola comune.',
    body: 'Una coda FIFO serve gli accessi nell’ordine in cui arrivano, così nessuna categoria viene continuamente penalizzata.',
    points: [
      'First in, first out.',
      'Lettori e scrittori rispettano la stessa coda.',
      'L’obiettivo è evitare attese indefinite.',
    ],
    visual: { type: 'fifo', label: 'FAIRNESS · FIFO', caption: 'Chi arriva prima, avanza per primo.' },
  },
  {
    section: '12 · LA SCELTA',
    title: 'Equilibrio, non\ncorsie preferenziali.',
    subtitle: 'La fairness bilancia lettori e scrittori.',
    body: 'Una politica equa è la scelta consigliata: riduce il rischio di starvation senza privilegiare in modo permanente una categoria.',
    points: [
      'Bilancia le due modalità di accesso.',
      'Rende l’attesa più prevedibile.',
      'Riduce il rischio che qualcuno resti indietro.',
    ],
    visual: { type: 'balance', label: 'LA SCELTA CONSIGLIATA', caption: 'La regola è esplicita, il servizio resta condiviso.' },
  },
  {
    section: '13 · OLTRE LA TECNICA',
    title: 'Una biblioteca\nnon è solo un algoritmo.',
    subtitle: 'Decidere chi accede e in che ordine è anche una scelta etica.',
    body: 'Nel Progetto 4 convivono lettori, scrittori, priorità, starvation e fairness. L’uso dell’AI per catalogare o consigliare contenuti rende queste scelte ancora più centrali.',
    points: [
      'Chi viene servito per primo?',
      'Quali attese consideriamo accettabili?',
      'Come rendiamo visibile la regola scelta?',
    ],
    visual: { type: 'ethics', label: 'TECNOLOGIA · SCELTE · PERSONE', caption: 'Le regole del sistema hanno conseguenze reali.' },
  },
  {
    section: '14 · STARVATION E GIUSTIZIA',
    title: 'Chi resta\nindietro?',
    subtitle: 'Una coda può distribuire accesso, oppure escludere.',
    body: 'La starvation è anche una domanda di giustizia: se una categoria viene sempre rimandata, il sistema non offre a tutti la stessa possibilità di partecipare.',
    points: [
      'Riconoscere chi attende più a lungo.',
      'Evitare che una priorità diventi un’esclusione permanente.',
      'Progettare criteri che non penalizzino sempre gli stessi.',
    ],
    visual: { type: 'justice', label: 'ACCESSO · ATTESA · EQUITÀ', caption: 'Una regola giusta considera anche chi è in coda.' },
  },
  {
    section: '15 · ACCESSO APERTO',
    title: 'Equità significa\nsuperare il digital divide.',
    subtitle: 'L’accesso alle informazioni deve restare aperto e condiviso.',
    body: 'La fairness non riguarda solo l’ordine dei thread: invita a chiedersi chi riesce davvero a raggiungere le risorse digitali e chi rischia di restarne fuori.',
    points: [
      'Accesso alle informazioni come risorsa condivisa.',
      'Attenzione alle barriere che limitano la partecipazione.',
      'Regole trasparenti, non un privilegio nascosto.',
    ],
    visual: { type: 'openAccess', label: 'UNA BIBLIOTECA PER TUTTI', caption: 'Aprire l’accesso vuol dire non lasciare nessuno fuori.' },
  },
  {
    section: '16 · DATI E INTELLIGENZA ARTIFICIALE',
    title: 'Aggiornare il catalogo\ncon integrità.',
    subtitle: 'Anche l’AI lavora su dati che devono restare coerenti.',
    body: 'Le modifiche al catalogo richiedono esclusività; classificazione e raccomandazioni automatizzate rendono importante chiedersi come vengono trattate le informazioni.',
    points: [
      'Evitare aggiornamenti simultanei incoerenti.',
      'Proteggere l’integrità delle schede bibliografiche.',
      'Considerare l’effetto dell’AI su catalogazione e consigli.',
    ],
    visual: { type: 'catalogAI', label: 'CATALOGO · AI · RESPONSABILITÀ', caption: 'Dati ordinati e decisioni consapevoli.' },
  },
  {
    section: '17 · PROGETTARE CON ETICA',
    title: 'La fairness è\nuna scelta consapevole.',
    subtitle: 'Le regole di accesso raccontano le priorità del progetto.',
    body: 'Scegliere una coda equa significa motivare come si bilanciano letture e scritture, rendendo esplicito il rischio di starvation.',
    points: [
      'Dichiarare la politica di accesso.',
      'Motivare chi viene favorito e chi potrebbe attendere.',
      'Valutare insieme correttezza tecnica ed equità.',
    ],
    visual: { type: 'fairness', label: 'PROGETTARE CON INTENZIONE', caption: 'La fairness si definisce prima di scrivere il codice.' },
  },
  {
    section: '18 · PROMPT FINALE',
    title: 'Rendi esplicite\nle scelte di progetto.',
    subtitle: 'Una checklist utile per questo e per ogni altro progetto concorrente.',
    body: 'La relazione finale deve identificare con chiarezza gli elementi del sistema e motivare ogni scelta progettuale.',
    points: [
      'Thread.',
      'Risorse condivise.',
      'Sezioni critiche e strumenti di sincronizzazione.',
      'Motivazione di ogni scelta nella relazione finale.',
    ],
    visual: { type: 'checklist', label: 'OBIETTIVO TRASVERSALE', caption: 'Identifica. Proteggi. Motiva.' },
  },
  {
    section: '19 · FINE',
    title: 'Grazie.',
    subtitle: 'Una biblioteca condivisa funziona quando nessuno resta in attesa per sempre.',
    body: 'Lettori concorrenti, scrittori esclusivi, dati coerenti e una politica equa: questo è il cuore del progetto.',
    signature: 'Dalla ciurma KIRK',
    visual: { type: 'closing', label: 'BIBLIOTECA DIGITALE', caption: 'La prossima pagina è tutta vostra.' },
  },
  {
    section: '20 · LABORATORIO INTERATTIVO',
    title: 'La biblioteca in azione.',
    subtitle: 'Avvia la simulazione Python, cambia strategia e osserva lettori e scrittori contendersi il catalogo.',
    body: '',
    pythonApp: true,
  },
];

function Visual({ visual }) {
  let artwork;

  switch (visual.type) {
    case 'cover':
      artwork = (
        <div className="cover-art">
          <div className="cover-orbit orbit-one" />
          <div className="cover-orbit orbit-two" />
          <div className="cover-shelf">
            <span className="shelf-book book-a" />
            <span className="shelf-book book-b" />
            <span className="shelf-book book-c" />
            <span className="shelf-book book-d" />
            <span className="shelf-book book-e" />
          </div>
          <div className="cover-book"><span>CATALOGO</span><b>04</b></div>
          <span className="float-label label-reader">lettura condivisa</span>
          <span className="float-label label-writer">scrittura esclusiva</span>
          <span className="cover-spark spark-one">✳</span>
          <span className="cover-spark spark-two">✳</span>
        </div>
      );
      break;
    case 'roles':
      artwork = (
        <div className="roles-art">
          <div className="role-card reader-role">
            <span className="role-icon">R</span><span className="role-name">LETTORE</span>
            <strong>Consulta</strong><small>senza modificare</small>
            <span className="role-connector" />
          </div>
          <div className="shared-resource"><span>RISORSA</span><strong>Catalogo<br />digitale</strong></div>
          <div className="role-card writer-role">
            <span className="role-icon">W</span><span className="role-name">SCRITTORE</span>
            <strong>Aggiorna</strong><small>in esclusiva</small>
            <span className="role-connector" />
          </div>
        </div>
      );
      break;
    case 'access':
      artwork = (
        <div className="access-art">
          <div className="access-row"><span className="access-symbol">R</span><div><strong>LETTORI</strong><small>più accessi insieme</small></div><span className="access-status open-status">APERTA</span></div>
          <div className="access-divider"><span>oppure</span></div>
          <div className="access-row"><span className="access-symbol writer-symbol">W</span><div><strong>SCRITTORE</strong><small>un accesso esclusivo</small></div><span className="access-status closed-status">RISERVATA</span></div>
          <div className="access-warning"><span>!</span> Durante la scrittura, tutti gli altri attendono.</div>
        </div>
      );
      break;
    case 'readers':
      artwork = (
        <div className="readers-art">
          <div className="readers-photo">
            <img src={slidePreview} alt="Estratto dalla slide di sintesi del progetto Biblioteca Digitale" />
            <div className="photo-caption"><strong>5</strong><span>lettori<br />contemporanei</span></div>
          </div>
          <div className="reader-chips"><span>R₁</span><span>R₂</span><span>R₃</span><span>R₄</span><span>R₅</span><b>stessa scheda ↗</b></div>
        </div>
      );
      break;
    case 'operations':
      artwork = (
        <div className="operations-art">
          <div className="operations-lock"><span className="lock-shackle" /><span className="lock-body">⌑</span><b>LOCK</b></div>
          <div className="operation-list">
            {['Inserire un libro', 'Eliminare una scheda', 'Modificare i dati', 'Aggiornare la bibliografia'].map((item, index) => (
              <div className="operation-item" key={item}><span>0{index + 1}</span><strong>{item}</strong><i>↗</i></div>
            ))}
          </div>
        </div>
      );
      break;
    case 'resources':
      artwork = (
        <div className="resources-art">
          <div className="resource-node main-resource"><span>RISORSA CENTRALE</span><strong>Catalogo<br />digitale</strong></div>
          <div className="resource-satellites">
            <div><i>01</i><span>Schede<br />dei libri</span></div>
            <div><i>02</i><span>Contatore<br />lettori</span></div>
            <div><i>03</i><span>Mutex e<br />semafori</span></div>
          </div>
          <div className="resource-thread thread-reader"><span>THREAD LETTORI</span></div>
          <div className="resource-thread thread-writer"><span>THREAD SCRITTORI</span></div>
        </div>
      );
      break;
    case 'locks':
      artwork = (
        <div className="locks-art">
          <div className="lock-row"><span className="lock-index">01</span><div className="lock-symbol">M</div><div className="lock-copy"><strong>mutex_lettori</strong><small>Protegge read_count</small></div><span className="lock-state">CONTATORE</span></div>
          <div className="lock-row"><span className="lock-index">02</span><div className="lock-symbol lock-symbol-warm">L</div><div className="lock-copy"><strong>lock / rw_lock</strong><small>Riserva la risorsa</small></div><span className="lock-state warm-state">CATALOGO</span></div>
          <div className="lock-bottom"><span className="pulse-dot" /> SEZIONE CRITICA PROTETTA</div>
        </div>
      );
      break;
    case 'protocol':
      artwork = (
        <div className="protocol-art">
          <div className="protocol-lane">
            <span className="lane-label">LETTORI</span>
            <div className="lane-steps"><span>mutex</span><i>→</i><span>read_count</span><i>→</i><span className="step-active">read</span><i>→</i><span>unlock</span></div>
          </div>
          <div className="protocol-lane writer-lane">
            <span className="lane-label">SCRITTORE</span>
            <div className="lane-steps"><span>wait</span><i>→</i><span className="step-writer">write</span><i>→</i><span>signal</span></div>
          </div>
          <div className="protocol-key"><span><i className="key-reader" />Accesso condiviso</span><span><i className="key-writer" />Accesso esclusivo</span></div>
        </div>
      );
      break;
    case 'starvation':
      artwork = (
        <div className="starvation-art">
          <div className="queue-title"><span>CODA DI ACCESSO</span><span className="queue-live"><i /> IN ATTESA</span></div>
          <div className="queue-line"><span className="queue-user reader-user">R</span><span className="queue-user reader-user">R</span><span className="queue-user writer-user waiting-user">W</span><span className="queue-user reader-user">R</span><span className="queue-user reader-user">R</span></div>
          <div className="queue-pointer"><span>arrivo continuo</span><i>↗</i></div>
          <div className="wait-card"><strong>W</strong><div><b>Scrittore in attesa</b><small>Da quanto tempo?</small></div><span className="wait-clock">∞</span></div>
          <p>Un thread può restare in coda<br />senza una garanzia di accesso.</p>
        </div>
      );
      break;
    case 'readerPriority':
      artwork = (
        <div className="priority-art">
          <div className="priority-heading"><span>PRIORITÀ</span><b className="reader-word">LETTORI</b></div>
          <div className="priority-lane"><span className="priority-lane-label">LETTURA</span><div className="priority-track"><i /><i /><i /><i /></div><b>ENTRANO</b></div>
          <div className="priority-lane paused-lane"><span className="priority-lane-label">SCRITTURA</span><div className="priority-track"><i className="writer-queue" /></div><b>ATTENDE</b></div>
          <div className="priority-note"><span>!</span> Nuovi lettori possono prolungare l’attesa.</div>
        </div>
      );
      break;
    case 'writerPriority':
      artwork = (
        <div className="priority-art writer-priority-art">
          <div className="priority-heading"><span>PRIORITÀ</span><b className="writer-word">SCRITTORI</b></div>
          <div className="priority-lane writer-active-lane"><span className="priority-lane-label">SCRITTURA</span><div className="priority-track"><i className="writer-active" /></div><b>IN CORSO</b></div>
          <div className="priority-lane paused-lane"><span className="priority-lane-label">LETTURA</span><div className="priority-track"><i className="reader-wait" /><i className="reader-wait" /></div><b>IN CODA</b></div>
          <div className="priority-note"><span>!</span> I nuovi lettori vengono bloccati.</div>
        </div>
      );
      break;
    case 'fifo':
      artwork = (
        <div className="fifo-art">
          <div className="fifo-heading"><span>ORDINE DI ARRIVO</span><span>FIFO ↗</span></div>
          <div className="fifo-track"><div className="fifo-person first-in"><span>R</span><small>01</small></div><i>→</i><div className="fifo-person"><span>W</span><small>02</small></div><i>→</i><div className="fifo-person"><span>R</span><small>03</small></div><i>→</i><div className="fifo-person"><span>W</span><small>04</small></div></div>
          <div className="fifo-rule"><span className="pulse-dot" /> FIRST IN, FIRST OUT</div>
          <p>Nessuna categoria supera<br />la coda per principio.</p>
        </div>
      );
      break;
    case 'balance':
      artwork = (
        <div className="balance-art">
          <div className="balance-beam"><span className="balance-pan pan-left"><b>R</b><small>LETTORI</small></span><i /><span className="balance-pan pan-right"><b>W</b><small>SCRITTORI</small></span></div>
          <div className="balance-pillar" />
          <div className="balance-base" />
          <div className="balance-result"><span>✓</span><strong>Equilibrio degli accessi</strong><small>Starvation ridotta</small></div>
        </div>
      );
      break;
    case 'ethics':
      artwork = (
        <div className="ethics-art">
          <div className="ethics-orbit ethics-orbit-one" /><div className="ethics-orbit ethics-orbit-two" />
          <div className="ethics-center">AI</div>
          <div className="ethics-node node-order"><span>01</span><b>CHI ACCEDE?</b></div>
          <div className="ethics-node node-wait"><span>02</span><b>CHI ATTENDE?</b></div>
          <div className="ethics-node node-rule"><span>03</span><b>QUAL È LA REGOLA?</b></div>
        </div>
      );
      break;
    case 'justice':
      artwork = (
        <div className="justice-art">
          <div className="justice-quote">“</div>
          <div className="justice-rows"><div><span className="justice-avatar">R</span><b>LETTORI</b><span className="justice-track"><i /></span><small>in coda</small></div><div className="left-behind"><span className="justice-avatar">W</span><b>SCRITTORI</b><span className="justice-track"><i /></span><small>ancora in attesa</small></div></div>
          <div className="justice-question">Chi viene rimandato<br /><strong>ogni volta?</strong></div>
        </div>
      );
      break;
    case 'openAccess':
      artwork = (
        <div className="open-art">
          <div className="open-door"><span className="door-label">BIBLIOTECA</span><b>APERTO<br />A TUTTI</b><i>↗</i></div>
          <div className="access-path"><span /><span /><span /><span /></div>
          <div className="open-people"><span>R</span><span>R</span><span>W</span><span>R</span></div>
          <p>Un accesso condiviso<br />non lascia indietro nessuno.</p>
        </div>
      );
      break;
    case 'catalogAI':
      artwork = (
        <div className="catalog-ai-art">
          <div className="data-card"><span>CATALOGO</span><div className="data-lines"><i /><i /><i /></div><b>DATI COERENTI</b></div>
          <div className="ai-connector"><i /><span>→</span><i /></div>
          <div className="ai-card"><span>AI</span><strong>Classifica<br />Consiglia</strong><small>decisioni da valutare</small></div>
          <div className="integrity-stamp"><span>✓</span> INTEGRITÀ</div>
        </div>
      );
      break;
    case 'fairness':
      artwork = (
        <div className="fairness-art">
          <div className="fairness-circle"><span>FAIR</span><b>NESS</b></div>
          <div className="fairness-lines"><span>REGOLE ESPLICITE</span><span>ACCESSI BILANCIATI</span><span>ATTESA MOTIVATA</span></div>
          <div className="fairness-check"><i>✓</i><span>Progettata<br /><b>consapevolmente</b></span></div>
        </div>
      );
      break;
    case 'checklist':
      artwork = (
        <div className="checklist-art">
          {['Thread', 'Risorse condivise', 'Sezioni critiche', 'Strumenti di sincronizzazione'].map((item, index) => (
            <div className="check-item" key={item}><span className="check-box">✓</span><b>{item}</b><small>0{index + 1}</small></div>
          ))}
          <div className="checklist-footer"><span>DA IDENTIFICARE</span><i>→</i><span>DA MOTIVARE</span></div>
        </div>
      );
      break;
    default:
      artwork = (
        <div className="closing-art">
          <div className="closing-ring ring-a" /><div className="closing-ring ring-b" />
          <span className="closing-star">✳</span><strong>Grazie</strong><small>e buona progettazione</small>
        </div>
      );
  }

  return (
    <figure className={`visual-card visual-${visual.type}`}>
      <div className="visual-topline"><span>{visual.label}</span><span className="visual-top-mark">K / 04</span></div>
      {artwork}
      <figcaption className="visual-caption"><span className="caption-pip" />{visual.caption}</figcaption>
    </figure>
  );
}

function App() {
  const [activeIndex, setActiveIndex] = useState(0);
  const [direction, setDirection] = useState(1);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [fullscreenMessage, setFullscreenMessage] = useState('');
  const touchStart = useRef(null);
  const slide = slides[activeIndex];
  const canFullscreen = typeof document !== 'undefined' && Boolean(document.documentElement.requestFullscreen);

  const goTo = useCallback((nextIndex) => {
    const boundedIndex = Math.max(0, Math.min(slides.length - 1, nextIndex));
    if (boundedIndex === activeIndex) return;
    setDirection(boundedIndex > activeIndex ? 1 : -1);
    setActiveIndex(boundedIndex);
  }, [activeIndex]);

  useEffect(() => {
    const handleKeyDown = (event) => {
      const target = event.target;
      if (target instanceof HTMLElement && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))) return;
      if (event.altKey || event.ctrlKey || event.metaKey) return;

      if (event.key === 'ArrowRight' || event.key === 'PageDown') {
        event.preventDefault();
        goTo(activeIndex + 1);
      } else if (event.key === 'ArrowLeft' || event.key === 'PageUp') {
        event.preventDefault();
        goTo(activeIndex - 1);
      } else if (event.key === 'Home') {
        event.preventDefault();
        goTo(0);
      } else if (event.key === 'End') {
        event.preventDefault();
        goTo(slides.length - 1);
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [activeIndex, goTo]);

  useEffect(() => {
    const syncFullscreen = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', syncFullscreen);
    return () => document.removeEventListener('fullscreenchange', syncFullscreen);
  }, []);

  const toggleFullscreen = async () => {
    setFullscreenMessage('');
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (document.documentElement.requestFullscreen) {
        await document.documentElement.requestFullscreen();
      }
    } catch {
      setFullscreenMessage('La modalità a schermo intero non è disponibile in questo browser.');
    }
  };

  const handleTouchStart = (event) => {
    touchStart.current = event.changedTouches[0].clientX;
  };

  const handleTouchEnd = (event) => {
    if (touchStart.current === null) return;
    const distance = event.changedTouches[0].clientX - touchStart.current;
    touchStart.current = null;
    if (Math.abs(distance) > 60) goTo(activeIndex + (distance < 0 ? 1 : -1));
  };

  return (
    <div className="presentation">
      <div className="ambient-light ambient-light-one" aria-hidden="true" />
      <div className="ambient-light ambient-light-two" aria-hidden="true" />

      <header className="deck-header">
        <a className="deck-brand" href="#inizio" onClick={(event) => { event.preventDefault(); goTo(0); }}>
          <span className="deck-brand-mark" aria-hidden="true">B</span>
          <span>BIBLIOTECA <b>DIGITALE</b></span>
        </a>
        <div className="header-center">PRESENTAZIONE INTERATTIVA <span>·</span> PROGETTO 04</div>
        <div className="header-actions">
          <span className="slide-counter"><b>{String(activeIndex + 1).padStart(2, '0')}</b><i>/</i>{String(slides.length).padStart(2, '0')}</span>
          <button className="fullscreen-button" type="button" onClick={toggleFullscreen} disabled={!canFullscreen} aria-label={isFullscreen ? 'Esci da schermo intero' : 'Attiva schermo intero'} title={isFullscreen ? 'Esci da schermo intero' : 'Schermo intero'}>
            <span aria-hidden="true">{isFullscreen ? '⤢' : '⛶'}</span>
          </button>
        </div>
      </header>

      <nav className="progress-nav" aria-label="Navigazione delle slide">
        {slides.map((item, index) => (
          <button
            className={`progress-step ${index === activeIndex ? 'is-active' : ''} ${index < activeIndex ? 'is-complete' : ''}`}
            key={item.section}
            type="button"
            onClick={() => goTo(index)}
            aria-label={`Vai alla slide ${index + 1}: ${item.title.replace('\n', ' ')}`}
            aria-current={index === activeIndex ? 'step' : undefined}
          >
            <span />
          </button>
        ))}
      </nav>

      <main
        className="slide-stage"
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
        aria-label="Presentazione Biblioteca Digitale"
      >
        <div className={`slide-content ${direction > 0 ? 'enter-forward' : 'enter-backward'} ${slide.pythonApp ? 'simulator-slide' : ''}`} key={activeIndex}>
          <section className={`slide-copy ${activeIndex === 0 ? 'cover-copy' : ''}`}>
            <p className="slide-section"><span className="section-pip" />{slide.section}</p>
            <h1>{slide.title.split('\n').map((line, index) => <span key={`${line}-${index}`}>{line}</span>)}</h1>
            <p className="slide-subtitle">{slide.subtitle}</p>
            {slide.body && <p className="slide-body">{slide.body}</p>}
            {slide.points && (
              <ul className="slide-points">
                {slide.points.map((point, index) => <li key={point} style={{ '--point-index': index }}>{point}</li>)}
              </ul>
            )}
            {slide.signature && <p className="slide-signature"><span />{slide.signature}</p>}
          </section>

          {slide.pythonApp ? (
            <div className="simulator-app-wrap"><PythonSimulator /></div>
          ) : (
            <div className="slide-art-wrap">
              <div className="art-backdrop" aria-hidden="true" />
              <Visual visual={slide.visual} />
              <span className="art-index" aria-hidden="true">{String(activeIndex + 1).padStart(2, '0')}</span>
            </div>
          )}
        </div>
      </main>

      <footer className="deck-footer">
        <div className="keyboard-hint"><span>←</span><span>→</span><small>PER NAVIGARE</small></div>
        <div className="footer-progress" role="progressbar" aria-label="Avanzamento presentazione" aria-valuemin="1" aria-valuemax={slides.length} aria-valuenow={activeIndex + 1}>
          <span style={{ width: `${((activeIndex + 1) / slides.length) * 100}%` }} />
        </div>
        <div className="deck-controls">
          <button className="nav-button previous-button" type="button" onClick={() => goTo(activeIndex - 1)} disabled={activeIndex === 0} aria-label="Slide precedente">
            <span aria-hidden="true">←</span><small>INDIETRO</small>
          </button>
          <button className="nav-button next-button" type="button" onClick={() => goTo(activeIndex + 1)} disabled={activeIndex === slides.length - 1} aria-label="Slide successiva">
            <small>{activeIndex === slides.length - 1 ? 'FINE' : 'AVANTI'}</small><span aria-hidden="true">→</span>
          </button>
        </div>
      </footer>
      <p className="fullscreen-message" role="status">{fullscreenMessage}</p>
    </div>
  );
}

export default App;
