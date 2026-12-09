# GitOps with Argo CD

Until now you changed the cluster by running `kubectl apply` on your own computer. That works for one person, but in a team nobody knows who applied what, and the cluster slowly drifts away from the files. GitOps fixes this: the manifests live in a Git repository, and a program in the cluster keeps the cluster equal to the repository. In this chapter you set up Argo CD, a popular GitOps tool for Kubernetes.

You need the kind cluster with the `notes:1.0` and `notes:2.0` images loaded, from the Your First Cluster chapter, and the `notes-deploy` Kustomize folder from the Helm and Kustomize chapter. You also need a GitHub account.

## The GitOps idea

With GitOps, the desired state of the cluster is written down as YAML in a Git repository. A change to the cluster is a commit: you review it in a pull request, and Git keeps the history of who changed what and why. An agent in the cluster pulls the repository and applies it, so nobody runs `kubectl apply` by hand and your CI system does not need the cluster's credentials. The agent keeps comparing the cluster with Git, and when they differ, it reports it or fixes it. This is the reconcile loop from the How Kubernetes Works chapter, one level up: Git holds the desired state, and Argo CD is the controller.

![A developer pushes a commit to the notes-deploy repository on GitHub, and Argo CD in the cluster pulls the repository and applies the change to the notes Deployment in notes-dev](../assets/images/gitops-flow.png)

## Put notes-deploy in Git

Create an empty public repository named `notes-deploy` on GitHub, then push the folder to it. Replace `alex` with your GitHub user name:

```bash
cd notes-deploy
git init -b main
git add .
git commit -m "Add notes manifests"
git remote add origin https://github.com/alex/notes-deploy.git
git push -u origin main
```

The repository has the layout from the Helm and Kustomize chapter: `base/` with the Deployment, the Service and the `notes-config` generator, and `overlays/dev` and `overlays/prod`. For a private repository, give Argo CD its credentials with `argocd repo add`. If the dev objects from the Helm and Kustomize chapter still run, delete them with `kubectl delete -k overlays/dev`, so you can watch Argo CD create them.

## Install Argo CD

Argo CD runs in its own namespace. Install it from the official manifests, with the version pinned:

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.4/manifests/install.yaml
```

```text
namespace/argocd created
customresourcedefinition.apiextensions.k8s.io/applications.argoproj.io serverside-applied
customresourcedefinition.apiextensions.k8s.io/applicationsets.argoproj.io serverside-applied
...
networkpolicy.networking.k8s.io/argocd-server-network-policy serverside-applied
```

Some Argo CD CustomResourceDefinitions are too large for a normal `kubectl apply`, so the Argo CD docs use server-side apply. Wait until all Pods run:

```bash
kubectl get pods -n argocd
```

```text
NAME                                                READY   STATUS    RESTARTS   AGE
argocd-application-controller-0                     1/1     Running   0          44s
...
argocd-repo-server-867cf7b956-zwk6r                 1/1     Running   0          44s
argocd-server-854cd5596c-89mjb                      1/1     Running   0          44s
```

The `application-controller` compares the cluster with Git and syncs it. The `repo-server` clones repositories and renders Kustomize and Helm. The `server` gives you the web UI and the API.

## The CLI and the UI

Install the `argocd` CLI as the [CLI installation guide](https://argo-cd.readthedocs.io/en/stable/cli_installation/) shows, for example with `brew install argocd`. The Argo CD server is not exposed outside the cluster, so forward a port to it. Run this in a second terminal and leave it running:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
```

Argo CD creates a random password for the `admin` user. Print it, then log in with it. The server uses a self-signed certificate, so the CLI needs `--insecure`:

```bash
argocd admin initial-password -n argocd
argocd login localhost:8080 --username admin --insecure
```

```text
r221ufHQPHUuOWyx

 This password must be only used for first time login. We strongly recommend you update the password using `argocd account update-password`.
Password: 
'admin:login' logged in successfully
Context 'localhost:8080' updated
```

Open `https://localhost:8080` in your browser, accept the certificate warning and log in with the same user name and password. The UI shows each application as a tree of its objects, with its sync and health status. Everything in this chapter also works in the UI.

## An Application

Argo CD has its own resource, the Application, which connects a folder in a Git repository to a namespace in a cluster. Save this as `notes-dev.yaml`, outside the `notes-deploy` folder:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: notes-dev
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/alex/notes-deploy.git
    targetRevision: main
    path: overlays/dev
  destination:
    server: https://kubernetes.default.svc
    namespace: notes-dev
  syncPolicy:
    syncOptions:
      - CreateNamespace=true
```

The `source` is the repository, the branch (`targetRevision`) and the folder. Argo CD finds `kustomization.yaml` in `overlays/dev` and runs Kustomize for you. The `destination` is the cluster and namespace, where `https://kubernetes.default.svc` means the cluster Argo CD runs in. `CreateNamespace=true` creates the namespace if it does not exist. Apply it and look at the application:

```bash
kubectl apply -f notes-dev.yaml
argocd app get notes-dev
```

```text
application.argoproj.io/notes-dev created
Name:               argocd/notes-dev
...
- Repo:             https://github.com/alex/notes-deploy.git
  Target:           main
  Path:             overlays/dev
SyncWindow:         Sync Allowed
Sync Policy:        Manual
Sync Status:        OutOfSync from main (cf92890)
Health Status:      Missing

GROUP  KIND        NAMESPACE  NAME                     STATUS     HEALTH   HOOK  MESSAGE
       ConfigMap   notes-dev  notes-config-9tc2667tk4  OutOfSync  Missing        
       Service     notes-dev  notes                    OutOfSync  Missing        
apps   Deployment  notes-dev  notes                    OutOfSync  Missing        
```

`OutOfSync` means the cluster does not match Git, and `Missing` means the objects do not exist yet. The sync policy is `Manual`, so Argo CD only compares.

## Sync by hand

Sync the application, and Argo CD applies the manifests from Git:

```bash
argocd app sync notes-dev
```

```text
...
GROUP  KIND        NAMESPACE  NAME                     STATUS   HEALTH       HOOK  MESSAGE
       Namespace              notes-dev                Running  Synced             namespace/notes-dev created
       ConfigMap   notes-dev  notes-config-9tc2667tk4  Synced                      configmap/notes-config-9tc2667tk4 created
       Service     notes-dev  notes                    Synced   Healthy            service/notes created
apps   Deployment  notes-dev  notes                    Synced   Progressing        deployment.apps/notes created
```

The health changes to `Healthy` when the Pod is ready. The dev overlay asks for one replica, so `kubectl get pods -n notes-dev` shows one notes Pod.

## A change through Git

Now make a change the GitOps way. In `notes-deploy`, set `count: 2` in `overlays/dev/kustomization.yaml`, then commit and push:

```bash
git commit -am "Run 2 notes replicas in dev"
git push
```

Argo CD checks the repository every three minutes. To check now, ask for a refresh and look at the difference:

```bash
argocd app diff notes-dev --refresh
```

```text

===== apps/Deployment notes-dev/notes ======
...
 spec:
   progressDeadlineSeconds: 600
-  replicas: 1
+  replicas: 2
   revisionHistoryLimit: 10
...
```

Run `argocd app sync notes-dev` again, and the second Pod starts.

## Automatic sync and self-heal

Syncing by hand gives you a last check, but most teams let Argo CD sync on its own. Add an `automated` section to the `syncPolicy` in `notes-dev.yaml`:

```yaml
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=true
```

`automated` syncs every new commit without asking. `selfHeal: true` also syncs when someone changes the cluster, for example with `kubectl`. `prune: true` deletes objects that you removed from Git; without it, Argo CD only marks them as extra. Apply the file, then change the cluster behind Argo CD's back:

```bash
kubectl apply -f notes-dev.yaml
kubectl scale deployment notes -n notes-dev --replicas=5
kubectl get deployment notes -n notes-dev
```

```text
application.argoproj.io/notes-dev configured
deployment.apps/notes scaled
NAME    READY   UP-TO-DATE   AVAILABLE   AGE
notes   2/5     5            2           12s
```

Ten seconds later, the same command shows `2/2` again: Argo CD has put the Deployment back to the 2 replicas in Git. With self-heal on, Git always wins. A quick fix with `kubectl` during an incident is reverted, so make the fix in Git, or turn off automatic sync for that application while you work.

## Roll back with git revert

Release notes 2.0 to dev first. Add an `images` entry at the end of `overlays/dev/kustomization.yaml`:

```yaml
images:
  - name: notes
    newTag: "2.0"
```

```bash
git commit -am "Release notes 2.0 to dev"
git push
```

Within three minutes Argo CD deploys it, and a request to the dev Service from a temporary Pod, `kubectl run curl -n notes-dev --image=curlimages/curl:8.23.0 --rm -i --restart=Never -q -- curl -s http://notes`, returns `Hello from notes 2.0 on notes-565ddd45cb-447v7`. If 2.0 has a bug, you do not roll back in the cluster. You roll back in Git, with a new commit that undoes the last one:

```bash
git revert --no-edit HEAD
git push
```

Argo CD syncs the revert, and dev runs `notes:1.0` again. `argocd app history notes-dev` lists every sync with its commit:

```text
SOURCE  https://github.com/alex/notes-deploy.git
ID      DATE                           REVISION
0       2026-12-09 00:19:43 +0000 UTC  main (cf92890)
1       2026-12-09 00:19:50 +0000 UTC  main (4e3024a)
2       2026-12-09 00:20:10 +0000 UTC  main (b84124a)
3       2026-12-09 00:20:20 +0000 UTC  main (f595210)
```

`argocd app rollback` also exists, but it does not work while automatic sync is on, and it leaves Git and the cluster different. A `git revert` keeps Git as the single source of truth, and the history shows who rolled back and why.

## Clean up and next steps

`argocd app delete notes-dev` deletes the Application and the objects it created. To remove Argo CD, delete its namespace with `kubectl delete namespace argocd`.

The usual next step is one Application per environment, such as `notes-prod` for `overlays/prod`. Flux is the other big GitOps tool in the CNCF. It works in the same way, with a set of controllers and no built-in UI. The [Argo CD docs](https://argo-cd.readthedocs.io/en/stable/getting_started/) cover private repositories, Helm charts and notifications. The next chapter moves the notes app from kind to a managed cluster in the cloud.
