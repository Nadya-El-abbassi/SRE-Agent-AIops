# Vérifie les droits de l'agent : ce qui doit être autorisé, et ce qui doit être refusé.
# Usage (avec l'accès administrateur habituel) : .\k8s\verifier-rbac-agent.ps1
$agent = "system:serviceaccount:sre-demo:sre-agent"
$tests = @(
    # attendu, verbe, ressource, options
    @("oui", "list",   "pods",                      "-n sre-demo"),
    @("oui", "get",    "pods",                      "-n sre-demo --subresource=log"),
    @("oui", "list",   "events",                    "-n sre-demo"),
    @("oui", "list",   "replicasets.apps",          "-n sre-demo"),
    @("oui", "patch",  "deployments/skypulse-api",  "-n sre-demo"),
    @("oui", "patch",  "deployments/skypulse-api",  "-n sre-demo --subresource=scale"),
    @("non", "delete", "pods",                      "-n sre-demo"),
    @("non", "delete", "deployments/skypulse-api",  "-n sre-demo"),
    @("non", "create", "deployments",               "-n sre-demo"),
    @("non", "patch",  "deployments/autre",         "-n sre-demo"),
    @("non", "get",    "secrets",                   "-n sre-demo"),
    @("non", "create", "pods",                      "-n sre-demo --subresource=exec"),
    @("non", "list",   "pods",                      "-n monitoring"),
    @("non", "list",   "nodes",                     "")
)
$erreurs = 0
foreach ($t in $tests) {
    $options = if ($t[3]) { $t[3].Split(" ") } else { @() }
    $reponse = (kubectl auth can-i $t[1] $t[2] @options --as=$agent 2>$null) | Select-Object -First 1
    if (-not $reponse) { $reponse = "no" }
    $obtenu = if ($reponse -eq "yes") { "oui" } else { "non" }
    $statut = if ($obtenu -eq $t[0]) { "OK " } else { $erreurs++; "KO " }
    Write-Output ("{0} attendu={1,-3} obtenu={2,-3} {3} {4} {5}" -f $statut, $t[0], $obtenu, $t[1], $t[2], $t[3])
}
Write-Output ("{0} test(s) sur {1} conformes" -f ($tests.Count - $erreurs), $tests.Count)
