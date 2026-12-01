# TP 6 Kubernetes : application 3-tiers prête pour la production

**GL ENSAH · Année universitaire 2026 / 2027 · Réalisé par : Dafali Maryam**

Déploiement d'une application **Frontend (nginx) → API (Flask) → PostgreSQL** sur un cluster kind (`tp-k8s`, 1 control-plane + 2 workers), dans le namespace `dev`.

Objectifs : construire sa propre image, rendre l'API robuste (probes et ressources), l'exposer avec la **Gateway API** (Envoy Gateway), la faire monter en charge automatiquement (**HPA**) et réaliser un **déploiement canary**.

## Contenu du dossier

| Fichier | Rôle |
|---|---|
| `api/app.py`, `api/Dockerfile` | Code de l'API Flask et image `ensah/api:1.0` |
| `api.yaml` | Deployment de 2 réplicas (probes, requests/limits, Secret `db-cred`) et Service `api` (port 8000) |
| `frontend.yaml` | ConfigMap `index.html`, Deployment nginx et Service `frontend` (port 80) |
| `gateway.yaml` | GatewayClass `eg`, Gateway `eg` et HTTPRoute `app` (`/api` → api, `/` → frontend) |
| `api-v2/app.py`, `api-v2/Dockerfile` | Version canary `ensah/api:2.0` (réponse avec `"version": "2.0"`) |
| `api-v2.yaml` | Deployment et Service `api-v2` |
| `httproute-canary.yaml` | HTTPRoute pondérée : 90 % vers `api`, 10 % vers `api-v2` |
| `resultats.txt` | Résultat des 100 requêtes du test canary |
| `Compte_rendu_TP6_Kubernetes_Dafali_Maryam.docx` | Compte rendu complet avec captures et réponses aux questions |

## Prérequis

- Cluster kind `tp-k8s` avec le StatefulSet `postgres` et le Secret `db-cred` du TP 5 (namespace `dev`)
- ResourceQuota `dev-quota` porté à 20 pods (le TP nécessite jusqu'à 13 pods)
- Helm 3

## Déploiement

```bash
kubectl config set-context --current --namespace=dev

# Partie A : image de l'API
docker build -t ensah/api:1.0 ./api
kind load docker-image ensah/api:1.0 --name tp-k8s

# Partie B : API et frontend
kubectl apply -f api.yaml -f frontend.yaml

# Partie C : Gateway API (Envoy Gateway)
helm install eg oci://docker.io/envoyproxy/gateway-helm --version v1.8.1 \
  -n envoy-gateway-system --create-namespace
kubectl apply -f gateway.yaml
ENVOY_SVC=$(kubectl get svc -n envoy-gateway-system \
  -l gateway.envoyproxy.io/owning-gateway-name=eg -o jsonpath='{.items[0].metadata.name}')
kubectl -n envoy-gateway-system port-forward svc/$ENVOY_SVC 8888:80
# Navigateur : http://localhost:8888 et http://localhost:8888/api/visites

# Partie D : metrics-server et HPA
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl autoscale deployment api --cpu=50% --min=2 --max=8

# Défi : canary 90 % / 10 %
docker build -t ensah/api:2.0 ./api-v2
kind load docker-image ensah/api:2.0 --name tp-k8s
kubectl apply -f api-v2.yaml -f httproute-canary.yaml
```

## Résultats

- **Gateway** : `/` sert le frontend et `/api` l'API, et le compteur de visites est stocké dans PostgreSQL.
- **HPA** : sous charge, l'utilisation CPU monte à 261 % de la cible et l'API passe de **2 → 4 → 8 réplicas**.
- **Canary** : **9 requêtes sur 100** sont servies par la version 2.0 (10 % attendus).
- **Remarque** : sur kind, la Gateway reste `PROGRAMMED False` (`AddressNotAssigned`), car il n'y a pas de LoadBalancer. L'accès se fait donc par port-forward.
