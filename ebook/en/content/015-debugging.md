# Debugging

Sooner or later a Pod will not start, or a Service will not answer. Kubernetes almost always tells you why, but the reason is spread over a few places. This chapter gives you a short method to find it, and then breaks the notes app on purpose in the most common ways so you can see each error once.

You need the kind cluster with the notes Deployment and Service, the `notes-config` ConfigMap, the `postgres-credentials` Secret and the `postgres` StatefulSet, as you built them in the chapters from Your First Cluster to Storage and StatefulSets.

## A method

When something does not work, go through these steps in order:

1. `kubectl get pods` shows the status of each Pod, such as `Pending`, `ImagePullBackOff` or `CrashLoopBackOff`. The status tells you where to look next.
2. `kubectl describe pod NAME` shows the Pod's settings and, at the bottom, its events. Events are short messages from the scheduler and the kubelet (the agent on each node), such as "failed to pull image".
3. `kubectl logs NAME` shows what the application printed. `kubectl logs NAME --previous` shows the logs of the container that ran before the last restart, which is where a crash message usually is.
4. `kubectl get events` shows the events of all objects in the namespace, when you do not know which Pod to look at.

![Start with kubectl get pods, then use the status to pick the next command: kubectl logs NAME --previous for CrashLoopBackOff, and kubectl describe pod NAME for Pending, ImagePullBackOff, CreateContainerConfigError and a Running Pod that is not ready](../assets/images/debug-flow.png)

## Pending: the Pod cannot be scheduled

A Pod stays `Pending` when the scheduler cannot find a node for it. A common reason is that the Pod asks for more CPU or memory than any node has free. Save this as `big.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: big
spec:
  containers:
    - name: notes
      image: notes:1.0
      resources:
        requests:
          cpu: "64"
```

Apply it. `kubectl get pod big` shows `Pending`, and the events explain why:

```bash
kubectl apply -f big.yaml
kubectl describe pod big
```

```text
...
  Warning  FailedScheduling  5s    default-scheduler  0/3 nodes are available: 1 node(s) had untolerated taint(s), 2 Insufficient cpu. preemption: 0/3 nodes are available: 3 Preemption is not helpful for scheduling.
```

The control-plane node has a taint that keeps normal Pods away, and the two workers do not have 64 CPUs. Other reasons you will see here are a `nodeSelector` that matches no node, or a PersistentVolumeClaim that cannot be bound. Lower the request or add nodes. Delete the Pod with `kubectl delete -f big.yaml`.

## ImagePullBackOff: the image cannot be pulled

Update the Deployment to a tag that does not exist:

```bash
kubectl set image deployment/notes notes=notes:1.1
kubectl get pods -l app=notes
```

```text
deployment.apps/notes image updated
NAME                     READY   STATUS             RESTARTS   AGE
notes-6b99fff567-2jvfx   0/1     ImagePullBackOff   0          25s
notes-fdb454f9d-bf25f    1/1     Running            0          51s
notes-fdb454f9d-hwbvg    1/1     Running            0          51s
notes-fdb454f9d-xbjz4    1/1     Running            0          51s
```

The rolling update created one new Pod and stopped there, because the new Pod never became ready. The three old Pods still serve traffic. Describe the new Pod:

```bash
kubectl describe pod notes-6b99fff567-2jvfx
```

```text
...
  Normal   Pulling    13s (x2 over 25s)  kubelet            spec.containers{notes}: Pulling image "notes:1.1"
  Warning  Failed     12s (x2 over 24s)  kubelet            spec.containers{notes}: Failed to pull image "notes:1.1": rpc error: code = NotFound desc = failed to pull and unpack image "docker.io/library/notes:1.1": failed to resolve reference "docker.io/library/notes:1.1": docker.io/library/notes:1.1: not found
  Warning  Failed     12s (x2 over 24s)  kubelet            spec.containers{notes}: Error: ErrImagePull
```

`ErrImagePull` is the first failure. `ImagePullBackOff` means the kubelet waits longer and longer between new tries. The message shows that the short name `notes:1.1` became `docker.io/library/notes:1.1`, so the node looked for it on Docker Hub. The exact text depends on the registry. On kind you get the same error when the tag is right but you forgot to load the image. An image you build with `docker build` is in your local Docker, not on the kind nodes. Run `kind load docker-image notes:1.1`, and the Pod starts on its next try. On a real cluster, check the tag, the registry name and, for a private registry, the `imagePullSecrets`. Here the tag was wrong, so run `kubectl apply -f notes-deployment.yaml` to go back to the image in your file.

## CrashLoopBackOff: the container keeps crashing

The notes app reads its port from the `PORT` variable. Give it a value that is not a number:

```bash
kubectl set env deployment/notes PORT=eighty
kubectl get pods -l app=notes
```

```text
deployment.apps/notes env updated
NAME                     READY   STATUS             RESTARTS      AGE
...
notes-7748446f58-8m89w   0/1     CrashLoopBackOff   4 (19s ago)   100s
```

The container starts, exits, and the kubelet restarts it with a longer wait each time. Between restarts the status is `CrashLoopBackOff`, and right after a crash it is `Error`. The container that crashed is gone, so ask for the logs of the previous one:

```bash
kubectl logs notes-7748446f58-8m89w --previous
```

```text
Traceback (most recent call last):
  File "/app/app.py", line 19, in <module>
    PORT = int(os.environ.get("PORT", "8080"))
ValueError: invalid literal for int() with base 10: 'eighty'
```

The events of the Pod also show `Startup probe failed`, because nothing listens on port 8080. Remove the variable with `kubectl set env deployment/notes PORT-`, where the `-` at the end deletes it. When the logs are empty, `kubectl describe pod` shows the exit code under `Last State`. Exit code 1 is an error in the application. `OOMKilled` with exit code 137 means the container used more memory than its limit (see the Health Checks and Resources chapter).

## CreateContainerConfigError: a missing Secret or key

Kubernetes cannot start a container when an environment variable points to a ConfigMap, a Secret or a key that does not exist. Save this as `notes-test.yaml`. It asks for a key named `PASSWORD`, but the Secret calls it `POSTGRES_PASSWORD`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: notes-test
spec:
  containers:
    - name: notes
      image: notes:1.0
      env:
        - name: POSTGRES_PASSWORD
          valueFrom:
            secretKeyRef:
              name: postgres-credentials
              key: PASSWORD
```

Apply it. `kubectl get pod notes-test` shows the status `CreateContainerConfigError`, and the events name the problem:

```bash
kubectl apply -f notes-test.yaml
kubectl describe pod notes-test
```

```text
...
  Warning  Failed     7s (x2 over 7s)  kubelet            spec.containers{notes}: Error: couldn't find key PASSWORD in Secret default/postgres-credentials
```

`kubectl describe secret postgres-credentials` lists the keys without their values. Fix the key name, then delete the Pod and apply it again, because you cannot change the environment of an existing Pod. Delete it when you are done with `kubectl delete -f notes-test.yaml`.

## A Service with no endpoints

A Service sends traffic to the ready Pods that match its selector. If no Pod matches, the Service has no endpoints and connections fail. Save this Service with a typo in the selector as `notes-web-service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: notes-web
spec:
  selector:
    app: note
  ports:
    - port: 80
      targetPort: 8080
```

Apply it and call it from a temporary Pod:

```bash
kubectl apply -f notes-web-service.yaml
kubectl run curl --image=curlimages/curl:8.23.0 --rm -it --restart=Never -- curl -sS -m 5 http://notes-web
```

```text
service/notes-web created
curl: (7) Failed to connect to notes-web:80 after 0 ms: Could not connect to server
...
```

The name resolved, so DNS works, but the Service has nowhere to send the request. Compare its selector with the labels of your Pods, using `kubectl describe service notes-web | grep -E "^(Selector|Endpoints)"` and `kubectl get pods -l app=notes --show-labels`:

```text
Selector:                 app=note
Endpoints:                
NAME                    READY   STATUS    RESTARTS   AGE     LABELS
notes-fdb454f9d-bf25f   1/1     Running   0          3m10s   app=notes,pod-template-hash=fdb454f9d
...
```

The selector says `app=note` and the Pods have `app=notes`. Fix the file and apply it, and the endpoints appear. Then delete the Service with `kubectl delete -f notes-web-service.yaml`.

The other reason for empty endpoints is a failing readiness probe. If you scale the database down with `kubectl scale statefulset postgres --replicas=0`, the notes Pods stay `Running` but show `0/1` in the `READY` column, their events say `Readiness probe failed: HTTP probe failed with statuscode: 503`, and the `Endpoints` line of the `notes` Service is empty. Scale the database back to 1 replica and the endpoints return.

## DNS

Pods find Services by name through the cluster DNS server, CoreDNS. A short name such as `notes` only works inside the same namespace. Create a namespace with `kubectl create namespace other`, and try both names from a Pod there:

```bash
kubectl run curl -n other --image=curlimages/curl:8.23.0 --rm -it --restart=Never -- \
  sh -c "curl -sS -m 5 http://notes; curl -sS -m 5 http://notes.default"
```

```text
curl: (6) Could not resolve host: notes
Hi from notes 1.0 on notes-fdb454f9d-hwbvg
...
```

`Could not resolve host` means the name did not resolve. From another namespace, use `notes.default` or the full name `notes.default.svc.cluster.local`. If no name resolves at all, check that the CoreDNS Pods run with `kubectl get pods -n kube-system -l k8s-app=kube-dns`. Delete the namespace with `kubectl delete namespace other`.

## kubectl debug

The notes image is small. It has no `ps`, `curl` or `wget`, so `kubectl exec` cannot help much. `kubectl debug` adds an ephemeral container to a running Pod: a temporary container with the tools you choose. With `--target`, it shares the process list of the app container:

```bash
kubectl debug -it notes-fdb454f9d-bf25f --image=busybox:1.37 --target=notes
```

```text
Targeting container "notes". If you don't see processes from this container it may be because the container runtime doesn't support this feature.
Defaulting debug container name to debugger-wmwnp.
...
```

Inside the debug shell you see the app's process and can call it on `localhost`. Type `exit` when you are done. The ephemeral container stops, but it stays in the Pod spec until the Pod is replaced.

```bash
ps
wget -qO- localhost:8080/readyz
```

```text
PID   USER     TIME  COMMAND
    1 10001     0:00 python app.py
   61 root      0:00 sh
   71 root      0:00 ps
ready
```

You can also debug a node. `kubectl debug node/kind-worker -it --image=busybox:1.37` starts a Pod on that node with the node's file system mounted at `/host`. Inside, `chroot /host` gives you the node's own tools, for example `crictl ps` to list the containers that run there. Delete the `node-debugger-...` Pod when you are done. The [debugging docs](https://kubernetes.io/docs/tasks/debug/) have more examples.

## Events for the whole namespace

When you do not know where to start, list the warnings in the namespace, sorted by time:

```bash
kubectl get events --field-selector type=Warning --sort-by=.lastTimestamp
```

```text
LAST SEEN   TYPE      REASON             OBJECT                       MESSAGE
4m9s        Warning   FailedScheduling   pod/big                      0/3 nodes are available: 1 node(s) had untolerated taint(s), 2 Insufficient cpu. preemption: 0/3 nodes are available: 3 Preemption is not helpful for scheduling.
...
119s        Warning   BackOff            pod/notes-7748446f58-8m89w   Back-off restarting failed container notes in pod notes-7748446f58-8m89w_default(40e3b9dd-74be-4ddb-8e62-86a1834e17e7)
91s         Warning   Failed             pod/notes-test               Error: couldn't find key PASSWORD in Secret default/postgres-credentials
...
```

`kubectl events --types=Warning` shows the same list, and `kubectl events --for pod/NAME --watch` follows one Pod. Kubernetes keeps events for one hour by default, so look soon after a problem. To read the logs of many Pods at once, use a label: `kubectl logs -l app=notes --prefix` puts the Pod name in front of each line.

To sum up: start with `get`, then `describe` and its events, then `logs --previous`. `Pending` is a scheduling problem, `ImagePullBackOff` an image problem, `CrashLoopBackOff` an application problem, and empty endpoints mean a wrong selector or Pods that are not ready. The next chapter is about security: who can do what in the cluster, and how to limit what a Pod can do.
