# Tuya RTSP Bridge (PTZ locale)

Dopo l'avvio apri `http://IP-HOME-ASSISTANT:8787`, scegli la regione del tuo account
Smart Life, premi **Create QR**, conferma nell'app e poi **Refresh cameras**.

Stream RTSP: `rtsp://IP-HOME-ASSISTANT:8554/Nome_Camera/hd` (oppure `/sd`).

Pan/tilt: `POST http://IP-HOME-ASSISTANT:8787/api/ptz/move` con
`{"deviceId": "...", "direction": "left|right|up|down|upleft|upright|downleft|downright|stop"}`.
I comandi passano in LAN; la camera viene ritrovata da sola se cambia IP.

Non attivare l'integrazione Tuya ufficiale per lo stesso video: ruba la sessione.
L'interfaccia e lo stream non hanno password: non esporli su internet.
