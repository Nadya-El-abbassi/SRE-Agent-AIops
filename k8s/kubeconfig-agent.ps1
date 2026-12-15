# Crée agent.kubeconfig : un accès au cluster avec l'identité du compte de service sre-agent.
# Le jeton expire au bout de 24 h (relancer le script pour en obtenir un nouveau).
# Ce fichier contient un secret : il est exclu de Git (*.kubeconfig dans .gitignore).
# Usage (depuis la racine du dépôt) : .\k8s\kubeconfig-agent.ps1
$ErrorActionPreference = "Stop"
$fichier = "agent.kubeconfig"

$jeton = kubectl create token sre-agent -n sre-demo --duration=24h
if (-not $jeton) { throw "Jeton non créé : le compte de service sre-agent existe-t-il ? (kubectl apply -f k8s/03-rbac-agent.yaml)" }
$serveur = kubectl config view --minify -o jsonpath="{.clusters[0].cluster.server}"
$ca = kubectl config view --minify -o jsonpath="{.clusters[0].cluster.certificate-authority}"
if (-not $ca) {
    # certificat déjà intégré au kubeconfig : on l'écrit dans un fichier temporaire
    $ca = (New-TemporaryFile).FullName
    $donnees = kubectl config view --minify --raw -o jsonpath="{.clusters[0].cluster.certificate-authority-data}"
    [IO.File]::WriteAllBytes($ca, [Convert]::FromBase64String($donnees))
}

kubectl config set-cluster minikube --server=$serveur --certificate-authority=$ca --embed-certs=true --kubeconfig=$fichier | Out-Null
kubectl config set-credentials sre-agent --token=$jeton --kubeconfig=$fichier | Out-Null
kubectl config set-context sre-agent --cluster=minikube --user=sre-agent --namespace=sre-demo --kubeconfig=$fichier | Out-Null
kubectl config use-context sre-agent --kubeconfig=$fichier | Out-Null
Write-Output "Créé : $fichier (identité sre-agent, namespace sre-demo, jeton valable 24 h)"
Write-Output "Pour l'agent : `$env:KUBECONFIG = `"$((Resolve-Path $fichier).Path)`""
