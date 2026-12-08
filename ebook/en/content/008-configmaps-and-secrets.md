# ConfigMaps and Secrets

The same image should run in every environment, with different settings: a different greeting, a different database, a different password. Kubernetes keeps settings out of the image with two objects: a ConfigMap for normal settings and a Secret for passwords and keys. You need the `notes` Deployment and Service from the Deployments and Services chapters.

## A ConfigMap

A ConfigMap stores key and value pairs. The notes app reads its greeting from the `GREETING` environment variable, so put that in a ConfigMap. You can create one from the command line with `kubectl create configmap`, but a file is easier to keep in Git. Save this as `notes-config.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: notes-config
data:
  GREETING: Hi
```

Apply it and look at it:

```bash
kubectl apply -f notes-config.yaml
kubectl get configmap notes-config
```

```text
configmap/notes-config created
NAME           DATA   AGE
notes-config   1      0s
```

## ConfigMap values as environment variables

To pass every key of the ConfigMap to the container as an environment variable, add `envFrom` to the container in `notes-deployment.yaml`. The end of the file now looks like this:

```yaml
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

Apply it. The Pod template changed, so the Deployment rolls out new Pods:

```bash
kubectl apply -f notes-deployment.yaml
kubectl rollout status deployment/notes
```

```text
deployment.apps/notes configured
Waiting for deployment "notes" rollout to finish: 0 out of 3 new replicas have been updated...
...
deployment "notes" successfully rolled out
```

To call the app several times in this chapter, start a Pod with curl that keeps running, wait until it is ready, and run curl in it with `kubectl exec`:

```bash
kubectl run curl --image=curlimages/curl:8.23.0 -- sleep infinity
kubectl wait --for=condition=Ready pod/curl
kubectl exec curl -- curl -s http://notes
```

```text
pod/curl created
pod/curl condition met
Hi from notes 1.0 on notes-74c5f789f4-7qx7s
```

The app now says `Hi` instead of the default `Hello`, without a new image. To pick single keys, or to give a variable a different name than the key, use `env` instead of `envFrom`, with an entry that has a `name` and a `valueFrom.configMapKeyRef` with the ConfigMap `name` and the `key`.

## ConfigMap values as files

Some applications read their settings from files. A ConfigMap can also be mounted as a volume: each key becomes a file, and the value becomes its content. The notes app does not read files, so try it with a small busybox Pod. The `volumes` section names the ConfigMap, and `volumeMounts` puts it at `/etc/notes` in the container. Save this as `config-demo.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: config-demo
spec:
  containers:
    - name: demo
      image: busybox:1.37
      command: ["sleep", "3600"]
      volumeMounts:
        - name: config
          mountPath: /etc/notes
  volumes:
    - name: config
      configMap:
        name: notes-config
```

Apply it and look at the files:

```bash
kubectl apply -f config-demo.yaml
kubectl exec config-demo -- ls /etc/notes
kubectl exec config-demo -- cat /etc/notes/GREETING
```

```text
pod/config-demo created
GREETING
Hi
```

<!-- diagram: config-to-pod: the notes-config ConfigMap and the postgres-credentials Secret, each feeding a Pod in two ways: as environment variables and as files in a mounted volume -->

## Updating a ConfigMap

Change the greeting to `Hey` in `notes-config.yaml` and apply it. Wait a minute, then check the mounted file and the app:

```bash
kubectl apply -f notes-config.yaml
kubectl exec config-demo -- cat /etc/notes/GREETING
kubectl exec curl -- curl -s http://notes
```

```text
configmap/notes-config configured
Hey
Hi from notes 1.0 on notes-74c5f789f4-7qx7s
```

The two ways behave differently. Mounted files are updated by the kubelet after a short delay, usually within a minute. Environment variables are set once, when the container starts, so the app still says `Hi`. To load the new value, restart the Pods. `kubectl rollout restart` replaces them with a rolling update, so the app stays available:

```bash
kubectl rollout restart deployment/notes
kubectl rollout status deployment/notes
kubectl exec curl -- curl -s http://notes
```

```text
deployment.apps/notes restarted
...
deployment "notes" successfully rolled out
Hey from notes 1.0 on notes-6c4499d7c-bmbj9
```

The next chapters use `Hi`. Change it back in `notes-config.yaml`, then apply and restart again:

```bash
kubectl apply -f notes-config.yaml
kubectl rollout restart deployment/notes
kubectl delete pod config-demo
```

```text
configmap/notes-config configured
deployment.apps/notes restarted
pod "config-demo" deleted from default namespace
```

## Immutable ConfigMaps and Secrets

If a ConfigMap or Secret should never change, add `immutable: true` at the top level of its manifest, next to `data`. Kubernetes then rejects every change to its data with an error such as ``The ConfigMap "notes-release" is invalid: data: Forbidden: field is immutable when `immutable` is set``. This protects you from accidental updates and saves the kubelet from watching the object. To change an immutable object, delete it and create a new one.

## A Secret

A Secret looks like a ConfigMap, but it is meant for sensitive data. Kubernetes keeps Secrets apart from other objects, so you can give people and tools access to ConfigMaps without access to Secrets, and the kubelet keeps mounted Secret files in memory instead of on the node's disk. Create the Secret with the PostgreSQL credentials that the Storage and StatefulSets chapter uses:

```bash
kubectl create secret generic postgres-credentials \
  --from-literal=POSTGRES_USER=notes \
  --from-literal=POSTGRES_PASSWORD=change-me-please \
  --from-literal=POSTGRES_DB=notes
kubectl describe secret postgres-credentials
```

```text
secret/postgres-credentials created
Name:         postgres-credentials
Namespace:    default
...
Type:  Opaque

Data
====
POSTGRES_DB:        5 bytes
POSTGRES_PASSWORD:  16 bytes
POSTGRES_USER:      5 bytes
```

Use your own password. `generic` creates a Secret of type `Opaque`, which holds any keys you like. `describe` shows only the size of each value, not the value.

## base64 is not encryption

Look at the whole object, then decode the password:

```bash
kubectl get secret postgres-credentials -o yaml
kubectl get secret postgres-credentials -o jsonpath='{.data.POSTGRES_PASSWORD}' | base64 -d
```

```text
apiVersion: v1
data:
  POSTGRES_DB: bm90ZXM=
  POSTGRES_PASSWORD: Y2hhbmdlLW1lLXBsZWFzZQ==
  POSTGRES_USER: bm90ZXM=
kind: Secret
...
change-me-please
```

The values are base64 encoded. base64 is a way to store any bytes as text, and anyone can decode it. Anyone who can read the Secret can read the password. Treat access to Secrets like access to the passwords themselves, and do not commit Secret manifests to Git. When you write a Secret manifest by hand, you can use `stringData` instead of `data` to write the values as plain text, and Kubernetes encodes them for you.

## Using a Secret in a Pod

A Pod uses a Secret the same ways as a ConfigMap: `secretRef` in `envFrom`, `secretKeyRef` in `env`, or a `secret` volume. Save this as `secret-demo.yaml`, a Pod that prints two of the variables:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: secret-demo
spec:
  restartPolicy: Never
  containers:
    - name: demo
      image: busybox:1.37
      command: ["sh", "-c", "echo user=$POSTGRES_USER db=$POSTGRES_DB"]
      envFrom:
        - secretRef:
            name: postgres-credentials
```

Apply it, wait a few seconds until the Pod has run, and read its output:

```bash
kubectl apply -f secret-demo.yaml
kubectl logs secret-demo
```

```text
pod/secret-demo created
user=notes db=notes
```

Inside the container, the values are plain text again. The Storage and StatefulSets chapter passes this Secret to PostgreSQL and to the notes app in the same way. Clean up the demo Pods with `kubectl delete pod secret-demo curl`.

## Keeping Secrets safe

By default, the API server stores Secrets in etcd without encryption, so anyone with access to etcd or its backups can read them. Production clusters should turn on [encryption at rest](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/), which managed clusters often do for you, and use RBAC (covered in the Security chapter) to limit who can read Secrets. Many teams also keep secrets outside the cluster, in a secret manager such as HashiCorp Vault or the secret manager of their cloud provider, and sync them into Kubernetes Secrets with a tool such as the External Secrets Operator. The [good practices for Secrets](https://kubernetes.io/docs/concepts/security/secrets-good-practices/) page has more advice.

Your notes app now takes its settings from the cluster, and the database credentials are ready. In the next chapter, you give PostgreSQL storage that survives Pod restarts and connect the app to it.
