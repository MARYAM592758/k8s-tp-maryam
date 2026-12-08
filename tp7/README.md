# TP 7 Kubernetes : packaging Helm et sécurité

**GL ENSAH · Année universitaire 2026 / 2027 · Réalisé par : Dafali Maryam**

L'application 3-tiers du TP 6 (**frontend nginx → API Flask → PostgreSQL**) est packagée en un **chart Helm** paramétrable par environnement (dev / prod), puis sécurisée : **RBAC**, conteneurs non privilégiés, **Pod Security Admission** (`restricted`) et **NetworkPolicies**.

Environnement : cluster kind `tp-k8s` (1 control-plane + 2 workers, kind v0.24.0), Helm 3, Envoy Gateway (Gateway API).

## Contenu du dossier

```
tp7/
├── ensah-app/                    # chart Helm
│   ├── Chart.yaml
│   ├── values.yaml               # valeurs par défaut
│   ├── values.schema.json        # défi : validation des valeurs
│   ├── .helmignore
│   └── templates/
│       ├── _helpers.tpl          # étiquettes communes
│       ├── secret.yaml           # identifiants PostgreSQL
│       ├── postgres.yaml         # StatefulSet + Service headless + PVC
│       ├── api.yaml              # Deployment + Service de l'API (durci)
│       ├── frontend.yaml         # ConfigMap index.html + Deployment nginx + Service
│       ├── httproute.yaml        # route vers la Gateway partagée
│       └── NOTES.txt
├── values-dev.yaml               # 1 réplica, 1Gi
├── values-prod.yaml              # 3 réplicas, 5Gi, limites plus hautes
├── gateway-partagee.yaml         # GatewayClass + Gateway eg (namespace default)
├── rbac-lecteur.yaml             # ServiceAccount, Role, RoleBinding
├── netpol-default-deny.yaml      # refus par défaut du trafic entrant (dev)
├── netpol-allow.yaml             # autorisations Gateway → frontend/API → PostgreSQL
└── netpol-egress-api.yaml        # question 3 : sorties de l'API (DNS + PostgreSQL)
```

## Valeurs par environnement

| Paramètre | dev | prod |
|---|---|---|
| Réplicas API / frontend | 1 / 1 | 3 / 2 |
| Stockage PostgreSQL | 1Gi | 5Gi |
| Limites API | 500m / 256Mi | 1 CPU / 512Mi |
| Nom d'hôte | `dev.localhost` | `prod.localhost` |

## Partie A : chart Helm

```bash
kubectl apply -f gateway-partagee.yaml

helm lint ./ensah-app
helm template ./ensah-app -f values-dev.yaml | less

helm install app-dev  ./ensah-app -f values-dev.yaml  -n dev  --create-namespace
helm install app-prod ./ensah-app -f values-prod.yaml -n prod --create-namespace

helm upgrade app-dev ./ensah-app -f values-dev.yaml --set api.replicas=2 -n dev
helm history app-dev -n dev
helm rollback app-dev 1 -n dev
```

Accès (port-forward du proxy Envoy) :

```bash
ENVOY_SVC=$(kubectl get svc -n envoy-gateway-system \
  -l gateway.envoyproxy.io/owning-gateway-name=eg,gateway.envoyproxy.io/owning-gateway-namespace=default \
  -o jsonpath='{.items[0].metadata.name}')
kubectl -n envoy-gateway-system port-forward svc/$ENVOY_SVC 8888:80
# http://dev.localhost:8888   et   http://prod.localhost:8888
```

## Partie B : RBAC et sécurité

```bash
kubectl apply -f rbac-lecteur.yaml
kubectl auth can-i list pods    -n dev --as=system:serviceaccount:dev:lecteur   # yes
kubectl auth can-i delete pods  -n dev --as=system:serviceaccount:dev:lecteur   # no
kubectl auth can-i list secrets -n dev --as=system:serviceaccount:dev:lecteur   # no
kubectl get pods -n prod --as=system:serviceaccount:dev:lecteur                 # Forbidden

kubectl label ns prod pod-security.kubernetes.io/enforce=restricted
helm upgrade app-prod ./ensah-app -f values-prod.yaml -n prod
```

Sécurité des pods (compatible avec le niveau `restricted`) :

| Composant | Configuration |
|---|---|
| api | `runAsNonRoot`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem` (+ `emptyDir` sur `/tmp`), `capabilities: drop ALL`, `seccompProfile: RuntimeDefault` |
| frontend | image `nginxinc/nginx-unprivileged` (UID 101, port 8080), `drop ALL`, `seccompProfile` |
| postgres | UID/GID 70, `fsGroup: 70`, `drop ALL`, `seccompProfile` |

## Partie C : NetworkPolicies (namespace dev)

```bash
kubectl run pirate -n dev --rm -it --image=busybox:1.36 --restart=Never -- nc -zv -w 3 app-dev-postgres 5432
kubectl apply -f netpol-default-deny.yaml
kubectl apply -f netpol-allow.yaml
```

| Politique | Pods protégés | Trafic autorisé |
|---|---|---|
| `default-deny-ingress` | tous | aucun |
| `postgres-depuis-api` | `app: postgres` | pods `app: api`, port 5432 |
| `api-depuis-gateway` | `app: api` | namespace `envoy-gateway-system`, port 8000 |
| `frontend-depuis-gateway` | `app: frontend` | namespace `envoy-gateway-system`, port 8080 |

Résultat : le pod « pirate » ne joint plus ni PostgreSQL ni l'API, l'application fonctionne via la Gateway.

## Défi : values.schema.json

```bash
helm lint ./ensah-app -f values-dev.yaml                          # valide
helm lint ./ensah-app -f values-dev.yaml --set api.replicas=0     # refusé : minimum 1
helm lint ./ensah-app -f values-dev.yaml --set api.image.tag=""   # refusé : tag vide
```

## Compte rendu

Le compte rendu complet (captures et réponses aux questions) est fourni séparément.
