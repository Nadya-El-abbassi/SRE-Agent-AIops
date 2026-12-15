# Déploie sur Minikube l'image d'un commit, après sa recette par le CD (onglet Actions, workflow CD vert).
# Usage :  .\k8s\deployer.ps1            -> dernier commit de origin/main
#          .\k8s\deployer.ps1 <sha>      -> un commit précis (SHA complet)
# Retour arrière : kubectl rollout undo deployment/skypulse-api -n sre-demo
param([string]$Sha = "")

$ErrorActionPreference = "Stop"
$image = "ghcr.io/nadya-el-abbassi/sre-agent-aiops/service"

if (-not $Sha) {
    git fetch --quiet origin main
    $Sha = (git rev-parse origin/main).Trim()
}
if ($Sha -notmatch '^[0-9a-f]{40}$') { throw "SHA complet attendu (40 caractères), reçu : $Sha" }
$court = $Sha.Substring(0, 7)

Write-Host "Déploiement de $image`:$court dans sre-demo..."
kubectl set image deployment/skypulse-api -n sre-demo "api=$image`:$Sha"
if ($LASTEXITCODE -ne 0) { throw "kubectl set image a échoué" }
kubectl annotate deployment/skypulse-api -n sre-demo --overwrite "kubernetes.io/change-cause=deploiement image $court"
kubectl rollout status deployment/skypulse-api -n sre-demo --timeout=300s
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Le déploiement n'est pas devenu prêt : retour à la version précédente."
    kubectl rollout undo deployment/skypulse-api -n sre-demo
    exit 1
}
kubectl rollout history deployment/skypulse-api -n sre-demo
Write-Host "OK : $court déployé. Pense à mettre ce SHA dans k8s/01-deployment.yaml pour que kubectl apply -f k8s/ ne revienne pas à l'ancienne image."
