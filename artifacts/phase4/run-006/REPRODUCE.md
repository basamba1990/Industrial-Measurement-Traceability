# Reproduction du rejeu MetroPT-3 run-006

L’exécution de référence a vérifié les hashes avant l’extraction et avant de construire le reçu. La commande ci-dessous réécrit l’audit et le reçu dans `/home/ubuntu/imt-metropt3-review/results/run-006/`. Pour conserver la sortie JSON imprimée par le programme, rediriger explicitement stdout vers `replay_stdout.json`.

```bash
cd /home/ubuntu/Industrial-Measurement-Traceability
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 scripts/metropt3_demo.py \
  --archive /home/ubuntu/imt-metropt3-review/data/raw/metropt-3-uci.zip \
  --workdir /home/ubuntu/imt-metropt3-review/data/work/run-006 \
  --output /home/ubuntu/imt-metropt3-review/results/run-006
```

Les hashes de référence vérifiés sont dans [`SOURCE_SHA256.txt`](SOURCE_SHA256.txt). L’archive attendue est `aab991a970e58210de853bb8078ce0e63abb4d9412fdc5c79792dae3d8e1721a`. Le CSV attendu est `db30ccb4ea402e3c8bf2c99db06e288d4f2a772f6928f9dbe26a920d69793e24`.

## Commandes des tests finaux

Depuis la racine du dépôt :

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_core.py' -v
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_historical_replay.py' -v
METROPT3_CSV='/home/ubuntu/imt-metropt3-review/data/work/run-006/MetroPT3(AirCompressor).csv' \
METROPT3_ARCHIVE='/home/ubuntu/imt-metropt3-review/data/raw/metropt-3-uci.zip' \
METROPT3_RECEIPT_JSON='/home/ubuntu/imt-metropt3-review/results/run-006/metropt3_trace_receipt.json' \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. \
python3 -m unittest discover -s tests -p 'test_metropt3_adapter.py' -v
```

Les sorties intégrales des trois commandes sont archivées dans ce répertoire sous `core_tests.txt`, `historical_tests.txt` et `adapter_tests.txt`.
