# Tuya RTSP Bridge (PTZ locale): add-on per Home Assistant

Versione dell'add-on [Tuya RTSP Bridge](https://github.com/DanEng1982/tuya-rtsp-bridge)
(1.2.6, fissata al commit `226b082`) con una modifica al pan/tilt locale e alcune
correzioni al motore video.

Il bridge originale verifica ogni camera con una richiesta di stato via LAN prima di
inviarle i comandi. Alcune camere Tuya (per esempio le SwitchBot Pan/Tilt Cam di prima
generazione) accettano i comandi pan/tilt ma non rispondono a quella richiesta, quindi
il bridge le scarta e ricade sul cloud.

Questa versione:

- trova ogni camera dal suo annuncio UDP in rete (ID dispositivo, IP e versione del
  protocollo), senza richiesta di stato;
- se un comando non arriva (per esempio perché l'IP è cambiato), dimentica l'indirizzo,
  ritrova la camera e ripete il comando una volta;
- salva la chiave locale nella cartella dati privata dell'add-on, così dopo un riavvio
  i comandi partono subito;
- rinuncia dopo 25 secondi se una camera non risponde. Nell'originale l'attesa è senza
  limite: una camera spenta può bloccare, dopo qualche minuto, il video di tutte;
- considera avviato un flusso SD H.264 appena la connessione WebRTC è attiva.
  Nell'originale l'avvio risultava concluso solo per l'HD: per l'SD restava in sospeso
  per sempre, anche con il video che scorreva, e con il limite di 25 secondi lo stream
  veniva chiuso dopo 25 secondi di video;
- usa una sola connessione MQTT al cloud Tuya per tutte le camere. Nell'originale ogni
  stream chiede nuove credenziali e apre una connessione sua, ma Tuya ne tiene una sola
  per account: ogni nuova connessione fa cadere la precedente, e con più camere (o SD e HD
  insieme) le offerte e le risposte delle camere si perdono e il video non parte;
- se uno stream non parte o perde la connessione, chiude i client RTSP collegati, che si
  ricollegano subito invece di restare in attesa senza video fino al loro timeout;
- tiene spento di default il watchdog interno, che ogni 75 secondi apriva tutte le
  camere e, se nessuna rispondeva, riavviava il motore facendo cadere ogni stream. Si può
  riattivare dall'interfaccia web; per questo l'add-on installa `procps`;
- scrive nel registro dell'add-on i messaggi del motore video (senza quelli di traccia).

Video, porte (8554 RTSP, 8787 interfaccia web) e funzioni sono quelle dell'originale.
L'avvio dello streaming passa ancora dal cloud Tuya.

## Installazione

1. Nello store dei componenti aggiuntivi: **⋮ → Repository**, aggiungi
   `https://github.com/StefanoCasali/tuya_rtsp_bridge_lan`.
2. **⋮ → Controlla aggiornamenti**, installa **Tuya RTSP Bridge (PTZ locale)**.
   La compilazione richiede alcuni minuti.
3. Avvia l'add-on, apri `http://IP-HOME-ASSISTANT:8787`, crea il QR e confermalo
   nell'app Smart Life, poi **Refresh cameras**.

Non può girare insieme all'add-on originale: usano le stesse porte.

## Come funziona la modifica

Durante la compilazione `patch_ptz.py` viene applicato a `src/local_ptz.py`,
`patch_addon.py` a `src/services.py` e `src/rtsp_manager.py`, e `patch_engine.py` a
`pkg/rtsp/bridge.go`, `pkg/rtsp/server.go` e `pkg/tuya/mqtt.go` del motore. Se il codice
di partenza non corrisponde a quello atteso, la compilazione si ferma con un errore invece
di produrre un add-on rotto.

Per passare a una versione più recente del bridge, aggiorna il commit in `build.yaml` e
`Dockerfile` e alza `version` in `config.yaml`.

## Sicurezza

L'interfaccia web (8787) e lo stream RTSP (8554) non hanno password: non esporli fuori
dalla rete di casa.

## Licenza

MIT, come il progetto originale (vedi `LICENSE`). Il bridge è opera dei contributori di
[tuya-rtsp-bridge](https://github.com/DanEng1982/tuya-rtsp-bridge) e del motore
[tuya-ipc-terminal](https://github.com/seydx/tuya-ipc-terminal). Repository non affiliato
a Tuya, SwitchBot né ai progetti originali.
