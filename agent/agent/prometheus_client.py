import os

import requests

PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")

# Alertes du service, définies par la plateforme. Tout le reste est du bruit.
ALERTES_SUIVIES = {
    "HighErrorRate", "HighLatencyP95", "PodRestarting", "PodOOMKilled", "DataDrift"
}


def _normaliser(brute: dict) -> dict:
    """Convertit une alerte Prometheus au format interne de l'agent."""
    labels = brute.get("labels", {})
    return {
        "name": labels.get("alertname"),
        "severity": labels.get("severity", "inconnue"),
        "state": brute.get("state"),
        "fired_at": brute.get("activeAt"),
        "labels": labels,
        "annotations": brute.get("annotations", {}),
    }


def lire_alertes_actives(filtrer: bool = True, url: str = None) -> list:
    """Interroge Prometheus.
    Avec filtrer=True : seulement les alertes 'firing' du service."""
    base = url or os.getenv("PROMETHEUS_URL", PROMETHEUS_URL)
    reponse = requests.get(f"{base}/api/v1/alerts", timeout=10)
    reponse.raise_for_status()
    alertes = [_normaliser(a) for a in reponse.json()["data"]["alerts"]]
    if filtrer:
        alertes = [a for a in alertes
                   if a["state"] == "firing" and a["name"] in ALERTES_SUIVIES]
    return alertes


NAMESPACE = os.getenv("SRE_NAMESPACE", "sre-demo")
ROUTES_METIER = 'path!~"/health|/ready|/metrics"'


def requete(promql: str, url: str = None):
    """Exécute une requête PromQL instantanée. Renvoie la liste des résultats."""
    base = url or os.getenv("PROMETHEUS_URL", PROMETHEUS_URL)
    reponse = requests.get(f"{base}/api/v1/query", params={"query": promql}, timeout=10)
    reponse.raise_for_status()
    return reponse.json()["data"]["result"]


def _valeur(promql: str):
    """Valeur d'une requête qui renvoie un seul nombre, ou None si Prometheus n'a rien."""
    resultats = requete(promql)
    if not resultats:
        return None
    valeur = float(resultats[0]["value"][1])
    return None if valeur != valeur else valeur   # NaN (division par zéro) -> None


def _arrondi(x, n=2):
    return None if x is None else round(x, n)


def lire_metriques(ns: str = None) -> dict:
    """Métriques du service, au même format que les fausses alertes.
    Une valeur absente (pas de trafic, pas de données) vaut None, jamais 0."""
    ns = ns or NAMESPACE

    taux_5xx = _valeur(
        f'(sum(rate(http_requests_total{{namespace="{ns}",{ROUTES_METIER},status=~"5.."}}[2m])) or vector(0))'
        f' / sum(rate(http_requests_total{{namespace="{ns}",{ROUTES_METIER}}}[2m]))')

    p95_s = _valeur(
        f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket'
        f'{{namespace="{ns}",path="/predict"}}[2m])))')

    # Pod le plus chargé : c'est lui qui est tué ou saturé en premier
    mem_octets = _valeur(
        f'max(container_memory_working_set_bytes{{namespace="{ns}",container="api"}})')
    mem_limite = _valeur(
        f'max(kube_pod_container_resource_limits{{namespace="{ns}",resource="memory",container="api"}})')

    cpu_coeurs = _valeur(
        f'max(sum by (pod) (rate(container_cpu_usage_seconds_total'
        f'{{namespace="{ns}",container="api"}}[2m])))')
    cpu_limite = _valeur(
        f'max(kube_pod_container_resource_limits{{namespace="{ns}",resource="cpu",container="api"}})')

    redemarrages = _valeur(
        f'sum(increase(kube_pod_container_status_restarts_total{{namespace="{ns}"}}[15m]))')

    distance = _valeur(
        f'sum(rate(vol_distance_miles_sum{{namespace="{ns}"}}[5m]))'
        f' / sum(rate(vol_distance_miles_count{{namespace="{ns}"}}[5m]))')

    return {
        "memory_usage_mb": _arrondi(mem_octets / 1024**2 if mem_octets else None, 0),
        "memory_limit_mb": _arrondi(mem_limite / 1024**2 if mem_limite else None, 0),
        "cpu_usage_percent": _arrondi(cpu_coeurs / cpu_limite * 100 if cpu_coeurs and cpu_limite else None, 0),
        "error_rate_5xx": _arrondi(taux_5xx, 3),
        "latency_p95_ms": _arrondi(p95_s * 1000 if p95_s is not None else None, 0),
        "restart_count": _arrondi(redemarrages, 0),
        "distance_moyenne_miles": _arrondi(distance, 0),
    }
