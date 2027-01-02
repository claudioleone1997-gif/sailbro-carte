# Pacchi meteo

Previsioni per l'Italia preparate circa ogni 3 ore (ogni corsa prenota la successiva dopo 165 minuti con l'ambiente `attesa-meteo`; di riserva un tentativo ogni 20 minuti, che si ferma se i dati hanno meno di 2 ore e mezza) per l'app (ramo `meteo`): vento ICON-2I e AROME HD a 0,025° (3 giorni), aria e mare a 0,1°,
ECMWF IFS, ARPEGE Europa e GFS a 0,1° fino a 6 giorni.
Formato dei file in `pacco.py`; ore, corse e copertura in `index.json`; errore recente dei modelli per stazione in `voti.json`.

`volo/`: insieme per FlyBro da ICON-2I (79 ore): zero termico, vento a 850/700/500 hPa, T850, e le stime di FlyBro di dew point,
ceiling, ghiaccio e turbolenza (`volo.py`). Se manca, i pacchi delle barche restano uguali.
`q_icon/`, `q_arome/`, `q_arpege/`, `q_gfs/`, `q_ecmwf/`: insiemi «quota» per lo slider della quota di FlyBro (`quota.py`): vento,
temperatura, umidità e quota vera di ogni livello di pressione da 1000 a 500 hPa, più il suolo (circa 46 MB in tutto).
`terreno/`: terreno medio a 0,05° (da `terreno.npz`, fatto una volta con `terreno.py` dalle AWS Terrain Tiles). Se mancano, il resto non cambia.

`fronti.json`: fronti al suolo ricavati dalla carta di analisi del Deutscher Wetterdienst (ogni 6 ore, elaborati).

Fonti: Deutscher Wetterdienst (fronti) · Open-Meteo (dati aperti, CC BY 4.0) · ItaliaMeteo-ARPAE ICON-2I · Météo-France AROME, ARPEGE e MFWAM · ECMWF IFS (CC BY 4.0) · NOAA GFS · DWD EWAM · Mercator Ocean /
Copernicus Marine · Met Office UK per la visibilità (CC BY-SA 4.0: anche il campo `k` dei pacchi) · METAR NOAA/AWC.
