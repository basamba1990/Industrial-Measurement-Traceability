# Guide manuel de mise en service IMT sur Render et Vercel

**État au 24 décembre 2026 :** le commit `ec84fd6` a été poussé et vérifié sur `main`. Le journal Render fourni concerne l’ancien commit `ed2e227` et montre que l’extra `deploy` manquait, d’où `uvicorn: command not found`. Le code poussé déclare cet extra et le test local de démarrage réussit, mais le déploiement Render n’est pas confirmé : les sondes publiques `/health` et `/ready` expirent et l’API Render n’est pas accessible pour lire le nouveau statut.

Le seul projet Supabase autorisé pour IMT est `ugiklcufbucfrjwdvzof`. Le backend vise ce projet et refuse une autre URL Supabase au démarrage. Aucun secret n’est inclus dans le dépôt et aucune migration Supabase n’a été exécutée par cette tâche.

**Précondition Supabase non exécutée ici :** la migration `supabase/migrations/20261224140300_lockdown_profile_updates.sql` durcit la mise à jour des profils. L’historique distant ne correspond pas aux noms des migrations locales; ne lancez pas `db push` avant d’avoir réconcilié et vérifié cet historique. Cette tâche n’a appliqué aucune migration.

## 1. Choisir le service et le niveau de disponibilité

Le service Render existant identifié dans les informations fournies est `imt-api` (`srv-dcmhfr4s728c738ui22g`), lié au dépôt `basamba1990/Industrial-Measurement-Traceability`. Utilisez uniquement ce service; le statut du nouveau déploiement doit encore être vérifié dans le tableau de bord Render.

- Si le service existe et correspond bien à IMT, réutilisez-le. Vérifiez son dépôt, sa branche et ses variables avant de modifier ses paramètres. Ne synchronisez pas un Blueprint susceptible de modifier d’autres services.
- Si aucun service correspondant n’existe, arrêtez-vous : aucun nouveau service ni Blueprint ne doit être créé dans ce périmètre. Signalez le blocage et demandez une autorisation explicite avant toute création.
- La branche intégrée et poussée est désormais `main`. Le push peut déclencher l’auto-déploiement du service; n’en déduisez pas sa réussite sans vérifier le déploiement et les health checks.
- N’appliquez pas le Blueprint si cela peut créer un service ou modifier d’autres ressources. Pour un service existant, vérifiez chaque changement et configurez-le dans le service ciblé uniquement.

Le fichier racine `render.yaml` décrit Frankfurt, Python `3.12.12`, la route de santé `/ready`, des variables secrètes non synchronisées et l’auto-déploiement sur commit. Le journal de l’ancien commit montre toutefois Python `3.14.10`; le manifeste ne met pas automatiquement à jour les réglages d’un service créé manuellement. Vérifiez les paramètres réels du service existant. Le manifeste choisit le plan **Free** : ce plan convient uniquement à un essai synthétique ponctuel et n’est pas recommandé pour la production. Ne changez pas de plan et n’engagez pas de dépense sans autorisation explicite.

## 2. Créer le rôle PostgreSQL serveur

Le backend ne doit pas se connecter avec le mot de passe du rôle `postgres`. Le rôle dédié `imt_backend_runtime` était absent du projet IMT lors de l’audit; la connexion PostgreSQL de production reste donc bloquée tant qu’un rôle n’est pas créé et validé selon le modèle de sécurité ci-dessous. Le code utilise des requêtes SQL explicitement limitées à l’organisation authentifiée et aux tables IMT.

Ce rôle doit avoir l’attribut `BYPASSRLS` pour que le service FastAPI puisse lire les profils et écrire les imports sans utiliser la clé utilisateur de chaque requête comme session PostgreSQL. **RLS reste activé sur les tables** : ce rôle dédié le contourne uniquement côté serveur. Une erreur dans le backend pourrait donc franchir l’isolation RLS. Gardez son mot de passe uniquement dans le gestionnaire de secrets Render, limitez ses droits aux tables listées ci-dessous, et ne l’utilisez jamais depuis le navigateur.

> **Blocage de sécurité avant toute production avec données réelles :** le code actuel n’installe pas de contexte de tenant dans PostgreSQL. `BYPASSRLS` fait donc reposer l’isolation inter-organisations uniquement sur la validation du jeton, la résolution de l’appartenance et les filtres SQL du backend. Le rôle peut lire toutes les lignes des tables auxquelles il a accès et écrire en dehors d’une organisation si un défaut applicatif le permet. Les privilèges limités réduisent l’impact, mais ne remplacent pas RLS. Ne créez/n’utilisez ce rôle que pour un essai préproduction avec données synthétiques et après acceptation explicite de ce risque. Avant une production, concevoir et tester une isolation tenant au niveau base, ou faire valider formellement un modèle de confiance équivalent.

Générez un mot de passe aléatoire d’au moins 32 octets dans un gestionnaire de mots de passe ou un terminal local privé. Une valeur hexadécimale générée par `openssl rand -hex 32` ne contient pas de caractères à échapper dans le SQL ou le DSN. Ne collez pas cette valeur dans cette conversation, Git, un fichier du dépôt ou une requête SQL sauvegardée. Exécutez le SQL dans le SQL Editor du projet Supabase `ugiklcufbucfrjwdvzof`, après avoir vérifié sa référence de projet. Remplacez le marqueur de mot de passe uniquement dans la session sécurisée. Si le rôle existe déjà, arrêtez-vous et inspectez ses droits plutôt que de le supprimer ou de le réutiliser à l’aveugle.

```sql
CREATE ROLE imt_backend_runtime
  WITH LOGIN
       PASSWORD '<MOT_DE_PASSE_ALEATOIRE>'
       NOSUPERUSER
       NOCREATEDB
       NOCREATEROLE
       NOINHERIT
       BYPASSRLS;

GRANT CONNECT ON DATABASE postgres TO imt_backend_runtime;
GRANT USAGE ON SCHEMA imt TO imt_backend_runtime;

GRANT SELECT ON TABLE imt.profiles TO imt_backend_runtime;
GRANT SELECT, INSERT, UPDATE ON TABLE imt.imports TO imt_backend_runtime;
GRANT SELECT, INSERT ON TABLE imt.import_records TO imt_backend_runtime;
GRANT SELECT, INSERT ON TABLE imt.anomalies TO imt_backend_runtime;
GRANT SELECT, INSERT ON TABLE imt.trace_events TO imt_backend_runtime;
GRANT SELECT, INSERT, UPDATE ON TABLE imt.trace_receipts TO imt_backend_runtime;
GRANT SELECT, INSERT, UPDATE ON TABLE imt.idempotency_records TO imt_backend_runtime;
```

Ce compte n’a aucun droit `DELETE`, `TRUNCATE`, `CREATE` ou accès au schéma `storage`. Les opérations Storage restent côté API avec une clé serveur séparée. Le rôle PostgreSQL `service_role` n’est pas utilisé comme identifiant de connexion à la base.

Vérifiez les attributs du rôle et les droits accordés :

```sql
SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
FROM pg_roles
WHERE rolname = 'imt_backend_runtime';

SELECT table_name, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS privileges
FROM information_schema.role_table_grants
WHERE grantee = 'imt_backend_runtime'
  AND table_schema = 'imt'
GROUP BY table_name
ORDER BY table_name;
```

Résultat attendu pour cet essai uniquement : `rolcanlogin` et `rolbypassrls` à `true`, les indicateurs superuser/création à `false`, puis uniquement les sept tables et privilèges montrés dans le SQL. `rolbypassrls=true` confirme le contournement de RLS et **n’est pas** un contrôle d’isolation. N’exécutez aucune commande qui désactive RLS ou rend le bucket public.

## 3. Construire le DSN de connexion Supabase

Dans le tableau de bord Supabase du projet autorisé, ouvrez **Connect** et copiez la chaîne du **Shared Pooler, Transaction mode**. Utilisez l’hôte, le port et la base affichés par Supabase. Ne déduisez pas l’hôte depuis la région : Supabase peut avoir plusieurs clusters de pooler.

Pour le pooler partagé, le port transaction est `6543` et le nom utilisateur d’un rôle personnalisé est `imt_backend_runtime.ugiklcufbucfrjwdvzof`. Gardez le mot de passe du rôle dans le champ protégé Render. La chaîne doit correspondre à cette forme, sans remplacer les valeurs entre chevrons par des valeurs de l’exemple :

```text
postgresql://imt_backend_runtime.ugiklcufbucfrjwdvzof:<MOT_DE_PASSE>@<HOTE_COPIE_DU_TABLEAU_DE_BORD>:6543/postgres?sslmode=require
```

Le repository désactive les requêtes préparées pour rester compatible avec le pooler transaction. Ne fournissez jamais le DSN à Vercel ou au frontend.

## 4. Configurer uniquement le Web Service Render existant

Cette section s’applique uniquement si le service IMT correspondant existe déjà. Si aucun service n’est trouvé, arrêtez-vous : ne sélectionnez ni **New → Blueprint** ni **New → Web Service**. Ne synchronisez pas le Blueprint; cette action peut créer ou modifier des ressources. Le manifeste est une référence de configuration, pas une autorisation de provisionner.

`render.yaml` utilise `sync: false` pour éviter de versionner des valeurs secrètes. Sur un service existant, configurez ou mettez à jour uniquement ce service depuis son tableau de bord. Ne collez pas un fichier `.env` rempli de secrets dans GitHub.

### Paramètres du service existant

Dans **Settings**, vérifiez puis configurez les mêmes valeurs ci-dessous. Le répertoire racine doit être la racine du dépôt, pas `frontend`.

| Paramètre | Valeur |
| --- | --- |
| Runtime | Python |
| Branch | `main` après l’intégration validée du code P1 |
| Region | Frankfurt |
| Python | `3.12.12` |
| Build Command | `pip install '.[supabase,deploy]'` |
| Start Command | `uvicorn industrial_measurement_traceability.production:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/ready` |
| Automatic deploys | Sur commit; un push vers `main` peut déclencher un nouveau déploiement Render |

Render exige que le serveur écoute sur `0.0.0.0` et sur le port `$PORT`. Le fichier `render.yaml` contient déjà la commande de démarrage exacte.

## 5. Ajouter les variables Render

Dans **Environment**, ajoutez les variables suivantes. Collez les valeurs directement dans le champ sécurisé du service. Ne les transmettez pas dans cette conversation.

| Variable | Valeur attendue | Sensibilité |
| --- | --- | --- |
| `IMT_SUPABASE_URL` | `https://ugiklcufbucfrjwdvzof.supabase.co` | URL publique du projet, fixée par le code |
| `IMT_SUPABASE_ANON_KEY` | Clé publique anon/publishable du projet autorisé | Publique, mais gardée côté serveur dans cette configuration |
| `IMT_SUPABASE_DB_URL` | DSN pooler transaction du rôle `imt_backend_runtime` | Secret serveur |
| `IMT_SUPABASE_SERVICE_ROLE_KEY` | Clé serveur Supabase actuellement prise en charge par le backend pour l’upload Storage | Secret serveur privilégié |
| `IMT_CORS_ORIGINS` | Origine HTTPS exacte de Vercel, sans chemin ni barre finale | Configuration non secrète |
| `PYTHON_VERSION` | `3.12.12` | Configuration non secrète |

Le code accepte aussi des noms génériques (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `DATABASE_URL` et `SUPABASE_SERVICE_ROLE_KEY`), mais préférez les noms préfixés `IMT_` ci-dessus pour éviter toute confusion avec d’autres services. N’ajoutez pas de clé `service_role` aux variables `NEXT_PUBLIC_*` de Vercel.

Pour `IMT_CORS_ORIGINS`, après obtention de l’adresse frontend, mettez uniquement une origine exacte, par exemple `https://imt-votre-equipe.vercel.app`. N’inscrivez pas `*`, un chemin comme `/imports`, ni un motif générique d’aperçus. Pour tester un aperçu Vercel, ajoutez son domaine précis ou créez un environnement de test séparé. Le backend refuse le démarrage si la liste CORS est absente, contient `*`, n’est pas HTTPS ou contient un chemin.

La commande `uvicorn` écoute en HTTP à l’intérieur du service. Render termine TLS à l’entrée et fournit une URL publique HTTPS `*.onrender.com`. Le frontend doit appeler cette URL HTTPS.

## 6. Déployer et vérifier le backend

Vérifiez les noms des variables dans le tableau Render sans révéler leurs valeurs. Le push du commit `ec84fd6` peut avoir déclenché automatiquement un déploiement; consultez d’abord **Events/Deploys** pour éviter de lancer un doublon. Les journaux fournis sont antérieurs au push. Si les réglages du service n’ont pas été mis à jour depuis le tableau de bord, appliquez-les au service existant avant une nouvelle tentative.

Sur la page **Events/Deploys**, attendez la réussite du build, le démarrage de l’instance et le passage du health check. En cas d’échec, ne retirez pas le health check. Corrigez les variables ou la commande, puis redéployez.

Quand Render affiche le domaine du service, testez :

```bash
curl -i https://<DOMAINE-RENDER>/health
curl -i https://<DOMAINE-RENDER>/ready
```

`/health` doit répondre `200`. `/ready` répond `200` seulement si le backend peut exécuter `SELECT 1` dans PostgreSQL. En cas d’indisponibilité DB, il répond `503` sans renvoyer les détails de connexion. Ce contrôle ne valide ni Supabase Auth ni Storage ; ils doivent être testés séparément.

Consultez **Logs** et **Events** pour les erreurs de démarrage et les codes HTTP. Ne copiez pas de jeton d’authentification ou de chaîne de connexion dans un ticket ou une capture. Les requêtes d’import utilisent des données synthétiques uniquement. Évitez d’activer un journal qui enregistrerait le corps des requêtes.

## 7. Configurer Vercel après l’URL Render

Dans le projet Vercel existant, vérifiez que le dépôt est le même et que le **Root Directory** est `frontend`. Gardez le preset Next.js. Si Vercel déploie `main` en Production, vérifiez les variables publiques et le build déclenché; ne placez jamais de clé serveur ou de DSN dans Vercel ou le frontend.

Le navigateur conserve actuellement le jeton d’accès et le jeton de rafraîchissement dans `localStorage`. Une faille XSS de même origine pourrait les lire; le jeton de rafraîchissement permet de prolonger la session. Limitez les essais à des comptes et données synthétiques. Avant un usage de production, préférer une session backend avec cookie `HttpOnly`, `Secure`, `SameSite` ou faire accepter formellement ce risque après revue XSS/CSP.

Ajoutez seulement ces valeurs publiques au scope Vercel voulu :

```text
NEXT_PUBLIC_SUPABASE_URL=https://ugiklcufbucfrjwdvzof.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=<clé publique anon/publishable>
NEXT_PUBLIC_IMT_API_URL=https://<DOMAINE-RENDER>
```

L’application prend en charge la connexion et la déconnexion Supabase Auth, la consultation des imports, des anomalies et des rapports, ainsi que la vérification de traçabilité. La présence de ces variables affiche « API configurée · non vérifiée » ; cela ne certifie pas la disponibilité du backend. Après chaque changement de variables Vercel, relancez un build Preview.

## 8. Tests de production avec données synthétiques

Effectuez les tests sur un service de préversion avec deux comptes Supabase Auth synthétiques déjà rattachés à deux organisations de test distinctes. N’utilisez aucun fichier, compte ou nom de client réel. Ne partagez pas les jetons dans le chat. Gardez les jetons en mémoire dans un terminal privé et effacez-les après l’essai.

1. **Santé API :** `/health` et `/ready` répondent `200`.
2. **Frontend et Auth :** ouvrez le domaine Preview, connectez le compte A, consultez la liste, déconnectez-vous, puis connectez le compte B.
3. **Accès anonyme :** appelez `GET /api/v1/imports` sans `Authorization`. Le backend doit refuser la requête avec `401`.
4. **Import synthétique :** créez localement `/tmp/imt-synthetic.json` avec le contenu ci-dessous :

   ```json
   {
     "filename": "imt-synthetic.csv",
     "csv": "sensor,reading,observed_at\nsensor-a,1.5,2026-01-01T00:00:00Z\nsensor-a,2.5,2026-01-01T01:00:00Z\n",
     "spec": {
       "version": "imt-csv-import.v1",
       "columns": [
         {"source": "sensor", "target": "source_id"},
         {"source": "reading", "target": "pressure", "value_type": "number", "unit": "bar"},
         {"source": "observed_at", "target": "observed_at"}
       ],
       "timestamp": {"column": "observed_at"},
       "delimiter": ",",
       "encoding": "utf-8",
       "allow_extra_columns": false
     }
   }
   ```

   Lisez le jeton A sans l’inscrire dans l’historique du shell, puis envoyez l’import :

   ```bash
   read -rsp 'Jeton synthétique A : ' IMT_TOKEN; printf '\n'
   IMT_API='https://<DOMAINE-RENDER>'
   RESPONSE=$(curl --fail-with-body -sS -X POST "$IMT_API/api/v1/imports" \
     -H "Authorization: Bearer $IMT_TOKEN" \
     -H 'Content-Type: application/json' \
     --data-binary @/tmp/imt-synthetic.json)
   printf '%s\n' "$RESPONSE" | jq .
   IMPORT_ID=$(printf '%s' "$RESPONSE" | jq -r .import_id)
   unset IMT_TOKEN RESPONSE
   ```

   La réponse doit contenir `status: COMPLETED`, les compteurs de lignes et un `import_id`. Conservez cet identifiant synthétique pour les tests suivants.
5. **Persistance :** confirmez que la liste des imports et le détail sont visibles dans le frontend. Après une nouvelle lecture de `/ready`, le même import doit toujours apparaître. Render n’est pas la base de données : la persistance attendue est dans Supabase PostgreSQL.
6. **Rapport et intégrité :** ouvrez l’import, consultez le rapport JSON et les anomalies, puis lancez la vérification de traçabilité. Comparez `report_sha256` au résultat de vérification. SHA-256 vérifie le contenu ; ce n’est ni une signature cryptographique ni un ancrage externe.
7. **Isolation A/B :** avec le jeton B, demandez l’import A par identifiant. Le backend doit répondre comme pour un import inaccessible (`404`). Ajouter l’identifiant d’organisation A dans `X-Organization-Id` ne doit pas donner accès aux données A (`403` ou refus équivalent). Le compte A doit, lui, retrouver son import.
8. **Storage privé :** récupérez `storage_path` depuis la réponse de l’import. Avec une requête anonyme vers l’objet du bucket `imt-imports`, vérifiez que le contenu CSV ne peut pas être téléchargé. Seul un statut de refus ou introuvable est acceptable ; un `200` constitue un échec bloquant. Ne rendez pas le bucket public pour faire passer ce test.
9. **Redémarrage :** pendant une fenêtre de test, déclenchez un redéploiement manuel Render. Après retour de `/ready` à `200`, relisez le même import, son rapport et les résultats d’isolation.
10. **Vérification finale :** contrôlez les logs pour confirmer qu’ils ne contiennent ni mot de passe, ni clé, ni jeton. Notez les versions déployées et les résultats, sans joindre de secret aux preuves.

Tout échec d’isolation, accès anonyme, accès public Storage ou health check bloque la mise en service. Ne désactivez pas RLS et ne rendez pas le bucket public pour contourner un échec.

## 9. Après la validation et retour arrière

Le commit P1 est intégré à `main`; l’auto-déploiement du service existant est indiqué comme actif dans les informations fournies. Le push ne constitue pas une validation de mise en service : confirmez un nouveau déploiement sain, `/health` et `/ready`, les variables requises et l’accès PostgreSQL avant toute utilisation. N’appliquez pas les migrations tant que l’historique distant n’a pas été réconcilié.

Si un déploiement échoue, conservez l’instance précédente et utilisez le rollback Render seulement vers une version connue. Un hook de déploiement Render a été inclus dans une pièce jointe antérieure : régénérez-le avant toute réutilisation. Si une autre clé a été exposée, révoquez-la dans Supabase, créez une nouvelle valeur et remplacez-la uniquement dans les paramètres sécurisés du fournisseur. Ne modifiez pas les politiques ou la configuration d’un autre projet.

## Références officielles

- [Render : déployer FastAPI](https://render.com/docs/deploy-fastapi)
- [Render : Web Services et port d’écoute](https://render.com/docs/web-services)
- [Render : health checks](https://render.com/docs/health-checks)
- [Render : variables d’environnement et secrets](https://render.com/docs/configure-environment-variables)
- [Render : spécification Blueprint](https://render.com/docs/blueprint-spec)
- [Render : version Python](https://render.com/docs/python-version)
- [Render : limites du plan Free](https://render.com/docs/free)
- [Supabase : chaînes de connexion PostgreSQL et pooler](https://supabase.com/docs/guides/database/connecting-to-postgres)
- [Supabase : rôles PostgreSQL](https://supabase.com/docs/guides/database/postgres/roles)
- [Supabase : Row Level Security, grants et BYPASSRLS](https://supabase.com/docs/guides/database/postgres/row-level-security)
