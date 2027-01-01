# Rilievo del fondale (solo per la pesca)
Immagini di ombre e profondità per lo strato Pesca di SailBro. **Non per la navigazione**: carta, scandagli e allarme fondale usano altri dati.

Fonti, vince la più dettagliata:
- EMODnet Bathymetry Consortium (2024), EMODnet Digital Bathymetry (DTM 2024), con il suo indice di qualità: dove il dato è povero le ombre si spengono.
- EMODnet Bathymetry, DTM ad alta risoluzione: solo le griglie che nella propria scheda dichiarano CC BY 4.0.
- MaGIC, Dipartimento della Protezione Civile e CNR-IGAG (fogli Liguria anche Géoazur), CC BY 4.0: solo le griglie a 50 e 100 m. La digitalizzazione 0–50 m dell'Istituto Idrografico (CC BY-NC-ND) non è usata.

Uso: `fonti.py manifest.json dati`, `hr.py dati/hrz dati/hr`, `rilievo.py dati manifest.json uscita`.
