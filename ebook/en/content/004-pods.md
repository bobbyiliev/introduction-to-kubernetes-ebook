# Pods

A **Pod** is the smallest thing Kubernetes runs. It wraps one or more containers that share an IP address and can share storage, and it always runs on a single node. In this chapter you run the notes app as a Pod and learn the kubectl commands you will use every day to look inside Pods.

You need the kind cluster and the `notes:1.0` image from the Your First Cluster chapter.

## Your first Pod

The fastest way to start a Pod is `kubectl run`:

```bash
kubectl run notes --image=notes:1.0 --port=8080
kubectl get pods
```

```text
pod/notes created
NAME    READY   STATUS    RESTARTS   AGE
notes   0/1     Pending   0          0s
```

The Pod is `Pending` while the scheduler picks a node and the kubelet starts the container. Run `kubectl get pods` again after a few seconds, and it shows `READY 1/1` and `STATUS Running`: the Pod has one container, and it is ready. `kubectl run` is good for quick tests, but you cannot keep the command in Git or review it. Delete the Pod with `kubectl delete pod notes`, and create it again from a file.

## A Pod manifest

Save this as `notes-pod.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: notes
  labels:
    app: notes
spec:
  containers:
    - name: notes
      image: notes:1.0
      ports:
        - containerPort: 8080
```

Every Kubernetes manifest has the same four top-level fields:

- `apiVersion`: the API group and version of the object. Pods are in the core group, so it is `v1`.
- `kind`: the type of object.
- `metadata`: the name of the object and its **labels**. Labels are key and value pairs, such as `app: notes`, that other objects use to find this Pod.
- `spec`: the desired state. For a Pod, it is mainly the list of containers, each with a name, an image and the ports it listens on.

You send a manifest to the cluster with `kubectl apply -f`. It creates the object if it does not exist, and updates it if it does.

## Look at a Pod

Apply the file and list the Pods. `-o wide` adds the Pod IP address and the node:

```bash
kubectl apply -f notes-pod.yaml
kubectl get pods -o wide
```

```text
pod/notes created
NAME    READY   STATUS    RESTARTS   AGE   IP           NODE           NOMINATED NODE   READINESS GATES
notes   1/1     Running   0          4s    10.244.1.3   kind-worker2   <none>           <none>
```

`kubectl describe` shows everything Kubernetes knows about the Pod. The **Events** at the end are the first place to look when a Pod does not start:

```bash
kubectl describe pod notes
```

```text
Name:             notes
...
Node:             kind-worker2/172.18.0.3
Labels:           app=notes
Status:           Running
IP:               10.244.1.3
...
Events:
  Type    Reason     Age   From               Message
  ----    ------     ----  ----               -------
  Normal  Scheduled  4s    default-scheduler  Successfully assigned default/notes to kind-worker2
  Normal  Pulled     4s    kubelet            spec.containers{notes}: Container image "notes:1.0" already present on machine and can be accessed by the pod
  Normal  Created    4s    kubelet            spec.containers{notes}: Container created
  Normal  Started    4s    kubelet            spec.containers{notes}: Container started
```

`kubectl exec` runs a command inside a running container, like `docker exec`. Everything after `--` is the command:

```bash
kubectl exec notes -- ls /app
```

```text
app.py
requirements.txt
```

For a shell inside the container, run `kubectl exec -it notes -- sh`, and type `exit` to leave it.

## Reach the Pod with port-forward

The Pod IP `10.244.1.3` only works inside the cluster. To test the app from your computer, `kubectl port-forward` opens a local port and sends its traffic to the Pod through the API server. It runs until you press Ctrl+C:

```bash
kubectl port-forward pod/notes 8080:8080
```

```text
Forwarding from 127.0.0.1:8080 -> 8080
Forwarding from [::1]:8080 -> 8080
```

In a second terminal, call the app and read its logs. `kubectl logs` prints what the container wrote to its standard output (add `-f` to follow new lines):

```bash
curl localhost:8080
kubectl logs notes
```

```text
Hello from notes 1.0 on notes
notes 1.0 listening on port 8080, storing notes in memory
GET / 200
```

The app prints the name of the host it runs on, and in Kubernetes the host name of a container is the Pod name. The logs show the start message and your request. Port forwarding is a tool for testing and debugging. The Services chapter shows how other Pods reach your app, and the Gateway API chapter shows how users outside the cluster reach it.

## Pod phases and restart policy

Each Pod has a **phase** that sums up where it is in its life:

- `Pending`: accepted by the cluster, but the containers are not running yet.
- `Running`: on a node, with at least one container running.
- `Succeeded`: all containers exited with code 0 and will not restart.
- `Failed`: all containers stopped, and at least one exited with an error.

What happens when a container exits depends on the Pod's `restartPolicy`. The default, `Always`, restarts the container every time it stops, which suits a web server. `OnFailure` restarts it only after an error, and `Never` never restarts it. Try two Pods with `Never`, one that succeeds and one that fails. Wait a few seconds, then print their phase with custom columns:

```bash
kubectl run once --image=busybox:1.37 --restart=Never -- sh -c "echo the work is done"
kubectl run fails --image=busybox:1.37 --restart=Never -- sh -c "echo something went wrong; exit 1"
kubectl get pods -o custom-columns=NAME:.metadata.name,PHASE:.status.phase,RESTART-POLICY:.spec.restartPolicy
```

```text
NAME    PHASE       RESTART-POLICY
fails   Failed      Never
notes   Running     Always
once    Succeeded   Never
```

In `kubectl get pods`, they show the status `Error` and `Completed`. Delete them with `kubectl delete pod once fails`.

With the default policy, a container that keeps failing is restarted again and again, and Kubernetes waits a little longer after each crash. While it waits, the Pod shows the status `CrashLoopBackOff`, and the `RESTARTS` column grows. The Debugging chapter shows how to find out why a container crashes.

## Init containers

An **init container** runs before the app containers start, and must finish with success first. Use it to wait for a dependency or to prepare files. Save this as `notes-init.yaml`. The init container waits until the cluster DNS knows a Service named `postgres`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: notes-init
spec:
  initContainers:
    - name: wait-for-db
      image: busybox:1.37
      command: ["sh", "-c", "until nslookup postgres.default.svc.cluster.local > /dev/null; do echo waiting for postgres; sleep 2; done"]
  containers:
    - name: notes
      image: notes:1.0
```

Apply it, then check the Pod and the logs of the init container. `-c` picks one container in a Pod that has more than one:

```bash
kubectl apply -f notes-init.yaml
kubectl get pod notes-init
kubectl logs notes-init -c wait-for-db
```

```text
pod/notes-init created
NAME         READY   STATUS     RESTARTS   AGE
notes-init   0/1     Init:0/1   0          8s
waiting for postgres
waiting for postgres
...
```

`Init:0/1` means zero of one init containers have finished, so the app container has not started. The Pod stays like this until a Service named `postgres` exists. When one appears (you create it in the Storage and StatefulSets chapter), the init container exits and the notes container starts. Delete this Pod with `kubectl delete -f notes-init.yaml`.

## Sidecar containers

A **sidecar container** runs next to the app container for the whole life of the Pod, for example a log shipper or a proxy. Kubernetes has native sidecars, stable since version 1.33: a sidecar is an init container with `restartPolicy: Always`. It starts before the app container, keeps running, and stops after it. Save this as `notes-sidecar.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: notes-sidecar
spec:
  initContainers:
    - name: checker
      image: busybox:1.37
      restartPolicy: Always
      command: ["sh", "-c", "while true; do sleep 5; wget -qO- http://localhost:8080/healthz; done"]
  containers:
    - name: notes
      image: notes:1.0
```

The checker calls the app on `localhost`, because all containers in a Pod share one network. Apply the file, wait a few seconds, and look at the logs of both containers:

```bash
kubectl apply -f notes-sidecar.yaml
kubectl get pod notes-sidecar
kubectl logs notes-sidecar -c checker
kubectl logs notes-sidecar
```

```text
pod/notes-sidecar created
NAME            READY   STATUS    RESTARTS   AGE
notes-sidecar   2/2     Running   0          18s
ok
ok
Defaulted container "notes" out of: notes, checker (init)
notes 1.0 listening on port 8080, storing notes in memory
GET /healthz 200
GET /healthz 200
```

`2/2` counts the sidecar too, and without `-c`, `kubectl logs` picks the app container. Delete the Pod with `kubectl delete -f notes-sidecar.yaml`. It takes about 30 seconds, because the shell in the checker ignores the stop signal and Kubernetes waits before it kills it. The Health Checks and Resources chapter explains this.

![A Pod with one IP address, where the init container wait-for-db runs first, then the checker sidecar and the notes container run side by side and talk over localhost](../assets/images/pod-anatomy.png)

## Why you rarely create Pods by hand

Delete the notes Pod with `kubectl delete -f notes-pod.yaml`. `kubectl get pods` now prints `No resources found in default namespace.` The Pod is gone, and nothing brings it back. The same happens when its node fails, because no controller looks after a Pod you created by hand. In real work you create a **Deployment**, which creates the Pods for you, replaces them when they fail, runs several copies and updates them step by step. You write the same container spec inside it. See the [Pods page](https://kubernetes.io/docs/concepts/workloads/pods/) and the [Pod lifecycle page](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/) for more.

## Summary

- A Pod is one or more containers that share a network and run on one node.
- A manifest has `apiVersion`, `kind`, `metadata` and `spec`, and `kubectl apply -f` sends it to the cluster.
- `get -o wide`, `describe`, `logs`, `exec` and `port-forward` are the daily tools to look inside a Pod.
- `restartPolicy` decides what happens when a container exits. Init containers run first, and sidecars run next to the app.
- Pods created by hand are not replaced when they fail, so you use Deployments instead.

In the next chapter, you will learn more about kubectl itself: namespaces, labels, output formats and how to generate YAML.
