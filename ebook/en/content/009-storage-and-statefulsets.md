# Storage and StatefulSets

Files that a container writes are gone when the container is replaced. That is fine for the notes app, but a database must keep its data when its Pod restarts or moves to another node. In this chapter you give Pods storage that outlives them, and you run PostgreSQL in the cluster with a StatefulSet.

You need the kind cluster with the notes images loaded (the Your First Cluster chapter), the `notes` Deployment and Service (the Deployments and Services chapters), and the `notes-config` ConfigMap and `postgres-credentials` Secret (the ConfigMaps and Secrets chapter).

## Volumes and emptyDir

A **volume** is a directory that Kubernetes mounts into the containers of a Pod. You list volumes in `spec.volumes`, and each container mounts the ones it needs with `volumeMounts`. The simplest type is **emptyDir**: an empty directory that Kubernetes creates when the Pod starts and deletes when the Pod is removed. It is useful for scratch space and for sharing files between the containers of one Pod:

```yaml
  volumes:
    - name: cache
      emptyDir: {}
```

A container that mounts `cache` keeps its files across container restarts, but the files are deleted together with the Pod. A database needs something that lives longer.

## PersistentVolumes and PersistentVolumeClaims

For data that must outlive a Pod, Kubernetes uses two objects. A **PersistentVolume** (PV) is a piece of storage in the cluster: a cloud disk, a network share, or a directory on a node. It exists on its own, outside any Pod. A **PersistentVolumeClaim** (PVC) is a request for storage, for example "1 GiB that one node can write to". A Pod uses a PVC, and Kubernetes binds the PVC to a matching PV.

You rarely create PVs by hand. A **StorageClass** describes a kind of storage and the provisioner that creates it. When you create a PVC, the provisioner creates a PV for it. This is called dynamic provisioning. kind comes with one StorageClass:

```bash
kubectl get storageclass
```

```text
NAME                 PROVISIONER             RECLAIMPOLICY   VOLUMEBINDINGMODE      ALLOWVOLUMEEXPANSION   AGE
standard (default)   rancher.io/local-path   Delete          WaitForFirstConsumer   false                  3m18s
```

The `standard` class creates a directory on the node where the Pod runs. It is the default class, so PVCs that do not name a class use it. On a managed cluster the default class creates cloud disks instead, as you will see in the A Managed Cluster chapter. Save a claim and a Pod that uses it as `pvc-demo.yaml`:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: demo-data
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: pvc-demo
spec:
  containers:
    - name: app
      image: busybox:1.37
      command: ["sh", "-c", "sleep 3600"]
      volumeMounts:
        - name: demo-data
          mountPath: /data
  volumes:
    - name: demo-data
      persistentVolumeClaim:
        claimName: demo-data
```

Apply it. The claim is `Pending` for a moment because the binding mode is `WaitForFirstConsumer`: the provisioner waits until the Pod is scheduled, so it can create the volume on that Pod's node. A few seconds later the claim is bound to a new PV:

```bash
kubectl apply -f pvc-demo.yaml
kubectl wait --for=condition=Ready pod/pvc-demo
kubectl get pvc demo-data
kubectl get pv
```

```text
...
pod/pvc-demo condition met
NAME        STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
demo-data   Bound    pvc-926a745a-cadf-4575-a1e9-0c878578bd01   1Gi        RWO            standard       <unset>                 5s
NAME                                       CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS   CLAIM               STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
pvc-926a745a-cadf-4575-a1e9-0c878578bd01   1Gi        RWO            Delete           Bound    default/demo-data   standard       <unset>                          2s
```

Write a file, delete the Pod, create it again, and read the file:

```bash
kubectl exec pvc-demo -- sh -c "echo hello from the first Pod > /data/hello.txt"
kubectl delete pod pvc-demo
kubectl apply -f pvc-demo.yaml
kubectl wait --for=condition=Ready pod/pvc-demo
kubectl exec pvc-demo -- cat /data/hello.txt
```

```text
...
hello from the first Pod
```

The file survived because it lives in the volume, not in the Pod.

![The pvc-demo Pod uses the demo-data PVC, which is bound to a PV that the standard StorageClass created, and the PV points to real storage on a node or in the cloud](../assets/images/pv-pvc-storageclass.png)

The **access mode** says how a volume can be mounted. `ReadWriteOnce` (RWO) means read and write from one node, which is what most cloud disks support. `ReadWriteOncePod` (RWOP) limits it to a single Pod, `ReadOnlyMany` (ROX) allows many nodes to read, and `ReadWriteMany` (RWX) allows many nodes to write, which needs network storage such as NFS.

The **reclaim policy** of a PV says what happens when its PVC is deleted. With `Delete`, the default for dynamic volumes, the PV and its data are deleted. With `Retain`, they stay until an administrator removes them, so use a StorageClass with `reclaimPolicy: Retain` for data you cannot lose. Delete the demo with `kubectl delete -f pvc-demo.yaml`, and a few seconds later the PV is gone too.

## StatefulSets

You could run PostgreSQL in a Deployment with one PVC, but a Deployment treats its Pods as identical and replaceable. They get random names, and during an update a new Pod can start before the old one stops, so two Pods would use the same disk. A **StatefulSet** is made for applications that keep state. Each of its Pods gets a stable name with a number (`postgres-0`, `postgres-1`), its own PVC created from `volumeClaimTemplates`, and a stable DNS name through a **headless Service**, a Service with `clusterIP: None` whose DNS name returns the Pod IPs instead of one virtual IP. A replaced Pod gets the same name and the same PVC back.

A StatefulSet also creates its Pods one at a time, in order, and removes them in reverse order. Save the headless Service and the StatefulSet as `postgres.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: postgres
spec:
  clusterIP: None
  selector:
    app: postgres
  ports:
    - port: 5432
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: postgres
spec:
  serviceName: postgres
  replicas: 1
  selector:
    matchLabels:
      app: postgres
  template:
    metadata:
      labels:
        app: postgres
    spec:
      containers:
        - name: postgres
          image: postgres:19
          ports:
            - containerPort: 5432
          envFrom:
            - secretRef:
                name: postgres-credentials
          volumeMounts:
            - name: data
              mountPath: /var/lib/postgresql
  volumeClaimTemplates:
    - metadata:
        name: data
      spec:
        accessModes:
          - ReadWriteOnce
        resources:
          requests:
            storage: 1Gi
```

The Pod template looks like a Deployment's. `serviceName` names the headless Service, and `volumeClaimTemplates` creates one PVC per Pod. The Secret gives the image `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB`, and the image creates that user and database on its first start.

>{notice} Since PostgreSQL 18, the official image keeps its data in `/var/lib/postgresql/<major version>/docker`, so you mount the volume at `/var/lib/postgresql`. Older guides mount `/var/lib/postgresql/data`, which is wrong for these versions. See the `PGDATA` section of the [postgres image docs](https://hub.docker.com/_/postgres).

Apply the file and check the result:

```bash
kubectl apply -f postgres.yaml
kubectl rollout status statefulset/postgres
kubectl get pods -l app=postgres
kubectl get pvc
```

```text
...
partitioned roll out complete: 1 new pods have been updated...
NAME         READY   STATUS    RESTARTS   AGE
postgres-0   1/1     Running   0          10s
NAME              STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
data-postgres-0   Bound    pvc-b47d4bf0-8428-4244-ba96-0a6859e619ce   1Gi        RWO            standard       <unset>                 10s
```

The PVC name is the template name plus the Pod name, `data-postgres-0`. The Pod also gets its own DNS name, `postgres-0.postgres.default.svc.cluster.local`. Setting `replicas: 3` would give you three separate databases with three disks. Replication between them is the job of the database itself or of a database operator.

## Connecting the notes app

The notes app reads its connection string from `DATABASE_URL`. Kubernetes can build that string from other variables: in `env`, `$(NAME)` is replaced by the value of a variable already defined for the container, including variables from `envFrom`. Update the container in `notes-deployment.yaml` so it loads the Secret and sets `DATABASE_URL` (keep any other fields you added in earlier chapters):

```yaml
      containers:
        - name: notes
          image: notes:1.0
          ports:
            - containerPort: 8080
          envFrom:
            - configMapRef:
                name: notes-config
            - secretRef:
                name: postgres-credentials
          env:
            - name: DATABASE_URL
              value: postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@postgres:5432/$(POSTGRES_DB)
```

The host name `postgres` is the headless Service. The password becomes part of a URL, so keep it to letters, numbers and dashes. Apply the change and check the log of one Pod:

```bash
kubectl apply -f notes-deployment.yaml
kubectl rollout status deployment/notes
kubectl logs deployment/notes
```

```text
...
deployment "notes" successfully rolled out
Found 3 pods, using pod/notes-76c948457b-bwnkj
notes 1.0 listening on port 8080, storing notes in PostgreSQL
```

## Data survives a Pod restart

In a second terminal, run `kubectl port-forward service/notes 8080:80` and leave it running. In the first terminal, add two notes and list them:

```bash
curl -s -X POST -d '{"text": "buy milk"}' localhost:8080/notes
curl -s -X POST -d '{"text": "learn StatefulSets"}' localhost:8080/notes
curl -s localhost:8080/notes
```

```text
{"id": 1, "text": "buy milk"}
{"id": 2, "text": "learn StatefulSets"}
[{"id": 1, "text": "buy milk"}, {"id": 2, "text": "learn StatefulSets"}]
```

Now delete the database Pod. The StatefulSet creates a new `postgres-0` with the same PVC:

```bash
kubectl delete pod postgres-0
kubectl wait --for=condition=Ready pod/postgres-0
curl -s localhost:8080/notes
```

```text
pod "postgres-0" deleted from default namespace
pod/postgres-0 condition met
[{"id": 1, "text": "buy milk"}, {"id": 2, "text": "learn StatefulSets"}]
```

The notes are still there. If you get `failed to resolve host 'postgres'` instead, wait a few seconds and try again: the DNS record of the headless Service is updated a moment after the new Pod becomes ready. When you delete a StatefulSet, Kubernetes keeps its PVCs by default, so the data also survives `kubectl delete -f postgres.yaml`. You delete the PVC yourself when you no longer need the data.

## When to use a managed database

Running a database in Kubernetes means you also run its backups, upgrades, replication and failover. For production, a managed database from your cloud provider, such as DigitalOcean Managed Databases or Amazon RDS, is often the better choice: you point `DATABASE_URL` at it and the provider does the rest. If you run databases in the cluster, use a database operator such as CloudNativePG, which handles replication and backups. A single-Pod StatefulSet is fine for learning and development. The [StatefulSet docs](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) and the [PersistentVolumes docs](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) have the details.

You now have storage that outlives Pods and a database that keeps its data. Keep `postgres` running. In the next chapter you send traffic from outside the cluster to the notes app with the Gateway API.
