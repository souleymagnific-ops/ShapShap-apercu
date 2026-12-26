# Les horaires officiels de ShapShap

Trois fois par mois, GitHub va chercher les horaires officiels, les range sur le réseau de l'appli, les relit et les met en ligne (`.github/workflows/horaires.yml`). Si la relecture trouve une faute, rien ne change.

| Fichier | Rôle |
| --- | --- |
| `maj.sh` | Tout, en une commande. |
| `reseau-idf.py` | Réduit les horaires d'Île-de-France. |
| `greffe.py`, `greffe-nat.py`, `nat_gtfs.py` | Rangent les heures neuves sur les numéros que l'appli connaît déjà. |
| `controle.py` | Relit la livraison avant la mise en ligne. |

Sources : Île-de-France Mobilités et SNCF Voyageurs (licence ODbL), Eurostar, Trenitalia France, Renfe. Les données produites ici sont diffusées sous la même licence ODbL.
