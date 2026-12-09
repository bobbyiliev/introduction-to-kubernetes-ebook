# Deployments

A Pod that you create by hand is gone for good when it is deleted or when its node fails. A Deployment fixes that: you tell it which Pod to run and how many copies you want, and it keeps that number running, replaces broken Pods and updates them to a new version without downtime. This chapter runs the notes app with a Deployment. You need the kind cluster with the `notes:1.0` and `notes:2.0` images loaded, as shown in the Your First Cluster chapter.

## The notes Deployment

Save this as `notes-deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: notes
  labels:
    app: notes
spec:
  replicas: 3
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
```

Deployments are in the `apps/v1` API group. The `spec` has three main parts:

- `replicas` is the number of Pods you want, here 3. Each copy of the Pod is called a replica.
- `template` is a Pod template: the `metadata` and `spec` of the Pods to create. It is the same as a Pod manifest without `apiVersion` and `kind`.
- `selector` tells the Deployment which Pods belong to it. It must match the labels in the template, here `app: notes`.

Apply the file and check the Deployment:

```bash
kubectl apply -f notes-deployment.yaml
kubectl get deployments
```

```text
deployment.apps/notes created
NAME    READY   UP-TO-DATE   AVAILABLE   AGE
notes   3/3     3            3           5s
```

`READY` shows how many Pods are ready out of how many you want. `UP-TO-DATE` counts the Pods that run the latest template, and `AVAILABLE` counts the Pods that are ready to serve users.

## ReplicaSets

A Deployment does not create Pods itself. It creates a ReplicaSet, an object whose only job is to keep a set number of identical Pods running, and the ReplicaSet creates the Pods:

```bash
kubectl get replicasets
kubectl get pods -o wide
```

```text
NAME              DESIRED   CURRENT   READY   AGE
notes-b64646465   3         3         3       5s
NAME                    READY   STATUS    RESTARTS   AGE   IP           NODE           NOMINATED NODE   READINESS GATES
notes-b64646465-5rjrn   1/1     Running   0          5s    10.244.1.4   kind-worker2   <none>           <none>
notes-b64646465-hrc2q   1/1     Running   0          5s    10.244.1.5   kind-worker2   <none>           <none>
notes-b64646465-s7ght   1/1     Running   0          5s    10.244.2.5   kind-worker    <none>           <none>
```

![The notes Deployment owns the ReplicaSet notes-b64646465, which owns three Pods spread over kind-worker and kind-worker2](../assets/images/deployment-replicaset-pods.png)

The names show the chain. The ReplicaSet is named after the Deployment plus a hash of the Pod template, and each Pod adds a random suffix. The hash is also a label on every Pod, `pod-template-hash`, so each ReplicaSet can find its own Pods. The scheduler placed the Pods on the two worker nodes. You rarely work with ReplicaSets directly: you change the Deployment, and it manages the ReplicaSets for you.

## Self-healing

Delete one of the Pods, then list the Pods again:

```bash
kubectl delete pod notes-b64646465-5rjrn
kubectl get pods
```

```text
pod "notes-b64646465-5rjrn" deleted from default namespace
NAME                    READY   STATUS    RESTARTS   AGE
notes-b64646465-75gfg   1/1     Running   0          1s
notes-b64646465-hrc2q   1/1     Running   0          10s
notes-b64646465-s7ght   1/1     Running   0          10s
```

The ReplicaSet saw two Pods instead of three and created a new one within a second. This is the reconcile loop from the How Kubernetes Works chapter: a controller compares what you asked for with what runs, and fixes the difference. The same happens when a node fails: the Pods on it are created again on the other nodes.

## Scaling

To run more or fewer Pods, change the number of replicas. `kubectl scale` does it from the command line:

```bash
kubectl scale deployment notes --replicas=5
kubectl get deployment notes
```

```text
deployment.apps/notes scaled
NAME    READY   UP-TO-DATE   AVAILABLE   AGE
notes   5/5     5            5           16s
```

Your file still says `replicas: 3`, so `kubectl apply -f notes-deployment.yaml` scales the Deployment back to 3. Run it now. `kubectl scale` is fine for a quick test, but change the file when you want the new number to stay. The Scaling chapter shows how Kubernetes can change the number of replicas for you based on load.

## Rolling updates

To release a new version, change the image in the Pod template. Kubernetes then performs a rolling update: it starts new Pods and stops old ones a few at a time, so some Pods serve users during the whole update. You would normally change `image:` in the file and apply it. Here, use `kubectl set image` so the file keeps `notes:1.0` for the later steps. The argument is the container name and the new image:

```bash
kubectl set image deployment/notes notes=notes:2.0
kubectl rollout status deployment/notes
```

```text
deployment.apps/notes image updated
Waiting for deployment "notes" rollout to finish: 1 out of 3 new replicas have been updated...
Waiting for deployment "notes" rollout to finish: 1 out of 3 new replicas have been updated...
...
Waiting for deployment "notes" rollout to finish: 2 out of 3 new replicas have been updated...
...
Waiting for deployment "notes" rollout to finish: 1 old replicas are pending termination...
deployment "notes" successfully rolled out
```

`kubectl rollout status` waits until the update is done. A new Pod template means a new ReplicaSet. The Deployment scaled the new one up and the old one down, and it keeps the old ReplicaSet with 0 replicas in case you want to go back:

```bash
kubectl get replicasets
```

```text
NAME               DESIRED   CURRENT   READY   AGE
notes-56ffbff584   3         3         3       1s
notes-b64646465    0         0         0       2s
```

![During a rolling update each new notes:2.0 Pod starts before an old notes:1.0 Pod stops, so the old ReplicaSet goes from 3 Pods to 0 and the new one from 0 to 3 without ever having fewer than 3 Pods](../assets/images/rolling-update.png)

Use `port-forward` from the Pods chapter to check the new version. `kubectl port-forward` also works with a Deployment, and it picks one of its Pods:

```bash
kubectl port-forward deployment/notes 8080:8080
```

```text
Forwarding from 127.0.0.1:8080 -> 8080
Forwarding from [::1]:8080 -> 8080
```

In a second terminal, send a request, then press `Ctrl+C` in the first terminal to stop the port forward:

```bash
curl localhost:8080
```

```text
Hello from notes 2.0 on notes-56ffbff584-4wksc
```

## Rolling back

A rolling update also protects you from a bad release. Update to an image that does not exist, `notes:2.1`, and give `rollout status` a time limit:

```bash
kubectl set image deployment/notes notes=notes:2.1
kubectl rollout status deployment/notes --timeout=60s
kubectl get pods
```

```text
deployment.apps/notes image updated
Waiting for deployment "notes" rollout to finish: 1 out of 3 new replicas have been updated...
Waiting for deployment "notes" rollout to finish: 1 out of 3 new replicas have been updated...
error: timed out waiting for the condition
NAME                     READY   STATUS         RESTARTS   AGE
notes-56ffbff584-db22b   1/1     Running        0          61s
notes-56ffbff584-hzsh9   1/1     Running        0          60s
notes-56ffbff584-tcxc6   1/1     Running        0          61s
notes-6fcf48f5cf-kgjcb   0/1     ErrImagePull   0          60s
```

The new Pod cannot pull its image, so it never becomes ready. The Deployment does not stop any old Pod until a new one is ready, so the three `notes 2.0` Pods still serve users. Each change to the template is a revision:

```bash
kubectl rollout history deployment/notes
```

```text
deployment.apps/notes
REVISION  CHANGE-CAUSE
1         <none>
2         <none>
3         <none>
```

Add `--revision=2` to see the Pod template of one revision. `CHANGE-CAUSE` comes from the `kubernetes.io/change-cause` annotation, which you can set on the Deployment with `kubectl annotate` after each change. Go back to the previous revision with `kubectl rollout undo` (add `--to-revision=N` to pick another one):

```bash
kubectl rollout undo deployment/notes
```

```text
Warning: resource deployments/notes was previously managed with 'kubectl apply'. Rolling back will not update the kubectl.kubernetes.io/last-applied-configuration annotation, which may cause unexpected behavior on future 'kubectl apply' operations. Consider using 'kubectl apply' with your previous configuration file instead.
deployment.apps/notes rolled back
```

The Deployment runs `notes:2.0` again. The warning makes the point from the Working with kubectl chapter: `undo` changes the cluster, not your file. When your files are the source of truth, the usual way to roll back is to apply the previous version of the file. Do that now to return to `notes:1.0`, the version the next chapters start from:

```bash
kubectl apply -f notes-deployment.yaml
kubectl get deployment notes -o wide
```

```text
deployment.apps/notes configured
NAME    READY   UP-TO-DATE   AVAILABLE   AGE   CONTAINERS   IMAGES      SELECTOR
notes   3/3     3            3           70s   notes        notes:1.0   app=notes
```

## maxSurge and maxUnavailable

Two settings control the speed of a rolling update. `maxSurge` is how many extra Pods, above `replicas`, may exist during the update, and `maxUnavailable` is how many Pods may be not ready during the update. Both take a number or a percentage, and both default to 25%. With 3 replicas, 25% surge rounds up to 1 Pod and 25% unavailable rounds down to 0 Pods. That is why the update above started one new Pod, waited until it was ready, and only then stopped an old one. To set the values yourself, add a `strategy` under the Deployment `spec`:

```yaml
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
```

A higher `maxSurge` makes updates faster but needs room for extra Pods in the cluster. A higher `maxUnavailable` saves room but leaves fewer Pods to serve users during the update.

## The Recreate strategy

`RollingUpdate` runs old and new Pods side by side for a short time. Some applications cannot allow that, for example when two versions would write to the same database in different formats. The `Recreate` strategy stops all old Pods first and then starts the new ones. To use it, set `type: Recreate` under `strategy` and leave out `rollingUpdate`. The price is downtime: no Pod serves users between the two steps. Use `Recreate` only when the application needs it. The [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) page in the Kubernetes docs covers more options, such as pausing a rollout.

Your three notes Pods each have their own IP address, and those addresses change every time a Pod is replaced. The next chapter gives them one stable address with a Service.
