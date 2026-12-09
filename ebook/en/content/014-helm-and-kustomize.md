# Helm and Kustomize

The notes app now has several YAML files. When you run the same app in more than one environment, or install software that other people wrote, copying and editing files by hand does not scale. Helm and Kustomize are the two common tools for this.

You need the kind cluster and the notes images from the Your First Cluster chapter. The examples use their own namespaces, so they do not touch the notes app in `default`.

## Helm in short

**Helm** is a package manager for Kubernetes:

- A **chart** is a package: a folder of YAML templates and a `values.yaml` file with the default settings.
- A **release** is one installed copy of a chart, with a name. You can install a chart many times under different names.
- A **repository** stores charts. A classic repository is a web server with an `index.yaml` file. Many charts now live in **OCI registries**, the same registries that store container images, with an `oci://` address.
- **Values** fill in the templates. You change them with a values file (`-f`) or on the command line (`--set`).

Install Helm with your package manager (for example `brew install helm`) or with the script from the [installation guide](https://helm.sh/docs/intro/install/). This book uses Helm 4.3. If you know Helm 3: new releases use server-side apply by default, `--atomic` is now `--rollback-on-failure`, `--force` is now `--force-replace`, and `--wait` uses a new wait strategy. The old flags still work with a warning, and Helm 3 charts still install. The [Helm overview](https://helm.sh/docs/overview/) lists all changes. Helm uses the same kubeconfig and context as `kubectl`.

## Installing a public chart

The examples use the chart of [podinfo](https://github.com/stefanprodan/podinfo), a small demo web app. You can find charts for other software on [Artifact Hub](https://artifacthub.io/). Install version 6.17.0 from its OCI registry as a release named `podinfo`:

```bash
helm install podinfo oci://ghcr.io/stefanprodan/charts/podinfo --version 6.17.0
```

```text
Pulled: ghcr.io/stefanprodan/charts/podinfo:6.17.0
...
NAME: podinfo
STATUS: deployed
REVISION: 1
...
```

Always pin the chart with `--version`. Without it, Helm installs the newest version, and the next install may get a different one. `helm list` shows the releases in the current namespace. podinfo is also published in a classic repository. You add such a repository once with `helm repo add podinfo https://stefanprodan.github.io/podinfo`, find charts with `helm search repo podinfo`, and install with `helm install podinfo podinfo/podinfo --version 6.17.0`.

## Values, upgrades and rollbacks

`helm show values oci://ghcr.io/stefanprodan/charts/podinfo --version 7.0.0` prints every setting of the chart with its default. Put only the values you change in your own file. Save this as `podinfo-values.yaml`:

```yaml
replicaCount: 2
ui:
  message: "Installed with Helm"
```

Upgrade the release to chart version 7.0.0 with your values. `--wait` makes Helm wait until the Pods are ready:

```bash
helm upgrade podinfo oci://ghcr.io/stefanprodan/charts/podinfo --version 7.0.0 \
  -f podinfo-values.yaml --wait
```

```text
Pulled: ghcr.io/stefanprodan/charts/podinfo:7.0.0
...
Release "podinfo" has been upgraded. Happy Helming!
```

Two podinfo Pods now run, and the app shows your message. `--set` changes one value on the command line, for example `--set replicaCount=3`, and wins over the values file. `helm template` takes the same arguments as `helm install` but only prints the rendered YAML, which is a good way to check what a value does before you change the cluster.

Each install, upgrade and rollback creates a new **revision** of the release. If an upgrade breaks something, go back to an earlier revision:

```bash
helm rollback podinfo 1 --wait
helm history podinfo
```

```text
Rollback was a success! Happy Helming!
REVISION	UPDATED                 	STATUS    	CHART         	APP VERSION	DESCRIPTION
1       	Tue Dec  8 23:36:50 2026	superseded	podinfo-6.17.0	6.17.0     	Install complete
2       	Tue Dec  8 23:37:02 2026	superseded	podinfo-7.0.0 	7.0.0      	Upgrade complete
3       	Tue Dec  8 23:37:23 2026	deployed  	podinfo-6.17.0	6.17.0     	Rollback to 1
```

The rollback created revision 3 with the content of revision 1. When you are done, `helm uninstall podinfo` deletes the release and every object it created.

## A chart for the notes app

`helm create` generates a large example chart. A chart for your own app can be much smaller. Create a folder `notes-chart` with a `templates` folder inside it. `notes-chart/Chart.yaml` describes the chart; `version` is the version of the chart and `appVersion` the version of the app:

```yaml
apiVersion: v2
name: notes-chart
description: The notes app from the Introduction to Kubernetes book
version: 0.1.0
appVersion: "1.0"
```

`notes-chart/values.yaml` holds the defaults:

```yaml
replicaCount: 2
image:
  repository: notes
  tag: "1.0"
greeting: Hello
```

`notes-chart/templates/deployment.yaml` is the notes Deployment with template expressions in `{{ }}`. To keep the example short, it leaves out the database settings, probes and resources of the earlier chapters; a real chart has them too. `.Release.Name` is the release name, `.Values` holds the values, and `quote` puts a value in quotes:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .Release.Name }}
spec:
  replicas: {{ .Values.replicaCount }}
  selector:
    matchLabels:
      app: notes
  template:
    metadata:
      labels:
        app: notes
    spec:
      containers:
        - name: notes
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          ports:
            - containerPort: 8080
          env:
            - name: GREETING
              value: {{ .Values.greeting | quote }}
```

Copy `notes-service.yaml` from the Services chapter to `notes-chart/templates/service.yaml` and change its name to `{{ .Release.Name }}`. Check the chart with `helm lint notes-chart`, look at the result with `helm template notes ./notes-chart --set greeting=Hey`, then install it into a new namespace with your own greeting:

```bash
helm install notes ./notes-chart --namespace notes-helm --create-namespace --set greeting=Hey --wait
kubectl run curl -n notes-helm --image=curlimages/curl:8.23.0 --rm -i --restart=Never -q -- curl -s http://notes
```

```text
NAME: notes
...
STATUS: deployed
REVISION: 1
...
Hey from notes 1.0 on notes-7dd8d9956-5khj8
```

To release notes 2.0, run `helm upgrade notes ./notes-chart -n notes-helm --set greeting=Hey --set image.tag=2.0 --wait`. Each upgrade starts again from `values.yaml`, so a value you set before is lost if you leave it out. Keep your values in a file and pass it with `-f` every time. When the chart is ready to share, `helm package` and `helm push` store it in an OCI registry (see [Helm registries](https://helm.sh/docs/topics/registries/)). Remove the release with `helm uninstall notes -n notes-helm` and `kubectl delete namespace notes-helm`.

## Kustomize

**Kustomize** works without templates. You keep plain YAML in a **base**, and each environment has an **overlay** that lists its changes. Kustomize is built into `kubectl`. For the notes app, create a `notes-deploy` folder with a `base` folder (`kustomization.yaml`, `deployment.yaml` and `service.yaml`) and two overlays, `overlays/dev` and `overlays/prod`, each with a `kustomization.yaml`.

![The base files feed the dev overlay, with namespace notes-dev and 1 replica, and the prod overlay, with namespace notes-prod, 3 replicas and the greeting Welcome, and kubectl apply -k sends each result to the cluster](../assets/images/kustomize-overlays.png)

`base/deployment.yaml` is a short notes Deployment with one replica that reads its settings from the `notes-config` ConfigMap. Add the probes and resources from the Health Checks and Resources chapter when you use it for real:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: notes
spec:
  replicas: 1
  selector:
    matchLabels:
      app: notes
  template:
    metadata:
      labels:
        app: notes
    spec:
      containers:
        - name: notes
          image: notes:1.0
          ports:
            - containerPort: 8080
          envFrom:
            - configMapRef:
                name: notes-config
```

`base/service.yaml` is a copy of `notes-service.yaml`. `base/kustomization.yaml` lists the files and generates the ConfigMap:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - deployment.yaml
  - service.yaml
configMapGenerator:
  - name: notes-config
    literals:
      - GREETING=Hello
```

`overlays/dev/kustomization.yaml` uses the base, puts everything in the `notes-dev` namespace and runs one replica:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: notes-dev
resources:
  - ../../base
replicas:
  - name: notes
    count: 1
```

`overlays/prod/kustomization.yaml` runs three replicas in `notes-prod` and changes the greeting:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
namespace: notes-prod
resources:
  - ../../base
replicas:
  - name: notes
    count: 3
configMapGenerator:
  - name: notes-config
    behavior: merge
    literals:
      - GREETING=Welcome
```

`kubectl kustomize notes-deploy/overlays/prod` prints the result without applying it, which is a good way to check an overlay. Create the namespaces, apply both overlays with `kubectl apply -k`, and check the result:

```bash
kubectl create namespace notes-dev
kubectl create namespace notes-prod
kubectl apply -k notes-deploy/overlays/dev
kubectl apply -k notes-deploy/overlays/prod
kubectl get deployment notes -n notes-dev
kubectl get deployment notes -n notes-prod
kubectl run curl -n notes-prod --image=curlimages/curl:8.23.0 --rm -i --restart=Never -q -- curl -s http://notes
```

```text
namespace/notes-dev created
namespace/notes-prod created
configmap/notes-config-9tc2667tk4 created
service/notes created
deployment.apps/notes created
configmap/notes-config-bf657m9ct9 created
service/notes created
deployment.apps/notes created
NAME    READY   UP-TO-DATE   AVAILABLE   AGE
notes   1/1     1            1           1s
NAME    READY   UP-TO-DATE   AVAILABLE   AGE
notes   3/3     3            3           1s
Welcome from notes 1.0 on notes-78dffbff45-6w965
```

The same base now runs in two shapes. The generated ConfigMap names end with a hash of their content, and Kustomize puts the same name in the Deployment. When you change the greeting, the name changes, so the Deployment rolls out new Pods that read the new value.

Keep the `notes-deploy` folder: the GitOps with Argo CD chapter deploys it from a Git repository. To remove the objects, run `kubectl delete -k notes-deploy/overlays/dev` and the same for prod.

## Which one to use

Use **Helm** to install software that other people package, such as Envoy Gateway in the Gateway API chapter, databases or monitoring tools: you get releases with history and rollback. Use **Kustomize** for your own apps when environments differ in a few fields, because the files stay plain YAML that anyone can read. Many teams use both.

In the next chapter you learn how to find out why a Pod does not start or a Service does not answer.
