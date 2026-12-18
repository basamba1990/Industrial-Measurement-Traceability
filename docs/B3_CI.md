# CI B3 — Industrial Measurement Traceability

La CI est configurée pour Python 3.12. Elle installe le dépôt et son extra test (`python -m pip install -e '.[test]'`) puis lance toute la suite avec `python -m unittest discover -s tests -p 'test_*.py' -v`. Le service HTTP dépend de FastAPI et les tests `TestClient` de Starlette récente dépendent d’`httpx2`; ces dépendances sont déclarées dans `pyproject.toml`. Le manifeste rend `industrial-measurement-traceability` installable par QHP sans chemin local vers un autre checkout.

Les tests de `tests/test_contract_v1.py` valident la canonicalisation, les vecteurs v1 locaux et la validation de l’enveloppe IMT. L’interopérabilité croisée est vérifiée côté QHP : ses tests confrontent l’implémentation Python QHP avec la bibliothèque IMT installée depuis un commit Git immuable et exécutent les vecteurs du contrat commun.

Quatre tests d’intégration MetroPT-3 restent explicitement ignorés lorsque `METROPT3_CSV` et `METROPT3_ARCHIVE` ne sont pas fournis : ils exigent le véritable CSV et son archive associée. Ils ne sont pas masqués comme des succès de validation de données. Les tests unitaires utilisant des fixtures synthétiques, ainsi que les tests de persistance, d’idempotence, de reprise après interruption et de traçabilité, s’exécutent sans ces données. Aucun secret ou échantillon expérimental n’est requis par le workflow.
