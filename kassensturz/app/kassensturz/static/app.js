// Kassensturz – Oberfläche. Läuft hinter dem Home-Assistant-Ingress, daher nur relative Pfade.

import { route } from "./js/router.js";
import { initSchutz } from "./js/schutz.js";

/* ------------------------------------------------------------------ Start */
// Erst den Stand der PIN-Sperre holen, dann die Seite: So blitzen keine Daten vor dem Sperrbildschirm auf.
initSchutz().finally(route);
