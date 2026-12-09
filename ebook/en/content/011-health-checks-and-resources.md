# Health Checks and Resources

Kubernetes restarts a container when its process exits, but a process can also hang, or run while it cannot do its job. Kubernetes also needs to know how much CPU and memory each container uses, to place Pods on nodes that have room. In this chapter you add health checks to the notes app and give it CPU and memory requests and limits.

You need the `notes` Deployment connected to the `postgres` StatefulSet, as set up in the Storage and StatefulSets chapter.

## Three kinds of probes

A **probe** is a check that the kubelet runs against a container on a schedule. For an HTTP probe, any status code from 200 to 399 is a success. There are three kinds:

- A **liveness probe** checks that the process still works. When it fails a few times in a row, the kubelet restarts the container.
- A **readiness probe** checks that the container can serve requests right now. When it fails, the Pod is removed from the endpoints of its Services, so it gets no traffic. The container keeps running.
- A **startup probe** checks that the app has finished starting. The other two probes wait until it succeeds, so a slow start does not cause restarts.

The notes app has two endpoints for this. `/healthz` returns `ok` while the process runs. `/readyz` returns `ready` only when the database answers. Add the probes to the container in `notes-deployment.yaml`, below `env`:

```yaml
          startupProbe:
            httpGet:
              path: /healthz
              port: 8080
            periodSeconds: 2
            failureThreshold: 30
          livenessProbe:
            httpGet:
              path: /healthz
              port: 8080
            periodSeconds: 10
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
            periodSeconds: 5
```

The startup probe gives the app up to 60 seconds to start (30 checks, 2 seconds apart). After that, the liveness probe checks every 10 seconds and the readiness probe every 5 seconds. Apply the change, wait for the rollout, and look at the probes of one Pod:

```bash
kubectl apply -f notes-deployment.yaml
kubectl rollout status deployment/notes
kubectl describe pod -l app=notes | grep -E "Liveness|Readiness|Startup" | head -3
```

```text
...
deployment "notes" successfully rolled out
    Liveness:       http-get http://:8080/healthz delay=0s timeout=1s period=10s successThreshold=1 failureThreshold=3
    Readiness:      http-get http://:8080/readyz delay=0s timeout=1s period=5s successThreshold=1 failureThreshold=3
    Startup:        http-get http://:8080/healthz delay=0s timeout=1s period=2s successThreshold=1 failureThreshold=30
```

Kubernetes filled in the defaults: each probe times out after one second and fails after three failures in a row. Use the liveness probe only to catch a stuck process, and do not check the database in it. If the database is down, restarting the notes app does not help, and Kubernetes would restart every Pod at once.

## When the readiness probe fails

Stop the database by scaling the StatefulSet to zero, wait a few seconds, and look at the notes Pods:

```bash
kubectl scale statefulset postgres --replicas=0
kubectl get pods -l app=notes
```

```text
statefulset.apps/postgres scaled
NAME                    READY   STATUS    RESTARTS   AGE
notes-57c8cd4c7-7p6dz   0/1     Running   0          26s
notes-57c8cd4c7-cpxfb   0/1     Running   0          30s
notes-57c8cd4c7-wsjjg   0/1     Running   0          33s
```

The Pods are still `Running` with no restarts, but none is ready. The events say why, and the Service has no endpoints left:

```bash
kubectl events --for pod/notes-57c8cd4c7-7p6dz | tail -1
kubectl describe service notes | grep Endpoints
```

```text
4s (x5 over 19s)   Warning   Unhealthy   Pod/notes-57c8cd4c7-7p6dz   Readiness probe failed: HTTP probe failed with statuscode: 503
Endpoints:
```

A request to the Service now fails at once, instead of reaching a Pod that would answer with an error. Start the database again with `kubectl scale statefulset postgres --replicas=1`. A few seconds later the Pods are ready, and the `Endpoints` line lists their three addresses again.

## When the liveness probe fails

To see a failing liveness probe, run a Pod that checks a path the app does not have. Save this as `liveness-demo.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: liveness-demo
spec:
  containers:
    - name: notes
      image: notes:1.0
      livenessProbe:
        httpGet:
          path: /broken
          port: 8080
        periodSeconds: 5
        failureThreshold: 2
```

Apply it with `kubectl apply -f liveness-demo.yaml`, wait about 45 seconds, and look at the Pod and its events:

```bash
kubectl get pod liveness-demo
kubectl events --for pod/liveness-demo
```

```text
NAME            READY   STATUS             RESTARTS     AGE
liveness-demo   0/1     CrashLoopBackOff   3 (4s ago)   45s
...
4s (x8 over 39s)    Warning   Unhealthy   Pod/liveness-demo   Liveness probe failed: HTTP probe failed with statuscode: 404
4s (x4 over 34s)    Normal    Killing     Pod/liveness-demo   Container notes failed liveness probe, will be restarted
3s (x2 over 4s)     Warning   BackOff     Pod/liveness-demo   Back-off restarting failed container notes in pod liveness-demo_default(7a3a4e81-215c-45f6-b5b0-0b9c33b3963a)
```

The kubelet restarts the container after each two failed checks, and waits longer between restarts each time (`CrashLoopBackOff`). Delete the Pod with `kubectl delete pod liveness-demo`.

## Graceful shutdown

When a Pod is deleted, during a rolling update or a scale down, Kubernetes removes it from the Service endpoints and sends `SIGTERM` to its containers. The app should then finish the requests it is serving and exit. If it is still running after `terminationGracePeriodSeconds` (30 seconds by default), the kubelet sends `SIGKILL`. The notes app handles `SIGTERM`. Follow the log of one Pod in a second terminal with `kubectl logs -f <pod name>`, delete that Pod, and the last line of the log is `Received SIGTERM, shutting down`.

Removing a Pod from the endpoints takes a moment to reach every node, so a few requests can still arrive after `SIGTERM`. A `preStop` hook runs before `SIGTERM` is sent, and a short `sleep` there gives the network time to catch up. Add it to the container, and set the grace period on the Pod `spec` next to `containers`:

```yaml
    spec:
      terminationGracePeriodSeconds: 30
      containers:
        - name: notes
          # image, ports, env and probes as before
          lifecycle:
            preStop:
              sleep:
                seconds: 5
```

With this change, `kubectl delete pod` takes about five seconds longer, and the `SIGTERM` line appears five seconds after the delete.

## Requests and limits

Each container can set **requests** and **limits** for CPU and memory. A **request** is what the container is guaranteed: the scheduler places a Pod only on a node that still has that much capacity unreserved. A **limit** is the most the container may use. A container that goes over its memory limit is killed. A container that reaches its CPU limit is slowed down, which is called **CPU throttling**.

CPU is measured in cores, and `100m` (100 millicores) is a tenth of a core. Memory is measured in bytes, with suffixes such as `Mi` (mebibytes) and `Gi`. Add this to the notes container:

```yaml
          resources:
            requests:
              cpu: 100m
              memory: 64Mi
            limits:
              cpu: 500m
              memory: 128Mi
```

Apply it, wait for the rollout, then see how much of a node is reserved:

```bash
kubectl apply -f notes-deployment.yaml
kubectl rollout status deployment/notes
kubectl describe node kind-worker | grep -A6 "Allocated resources"
```

```text
...
deployment "notes" successfully rolled out
Allocated resources:
  (Total limits may be over 100 percent, i.e., overcommitted.)
  Resource           Requests    Limits
  --------           --------    ------
  cpu                300m (1%)   1 (6%)
  memory             178Mi (0%)  256Mi (1%)
```

If no node has enough unreserved capacity, a new Pod stays `Pending`. The Debugging chapter shows that case.

### QoS classes

From the requests and limits, Kubernetes gives each Pod a **Quality of Service (QoS) class**. A Pod is `Guaranteed` when every container has CPU and memory requests equal to its limits, `BestEffort` when no container sets any, and `Burstable` in all other cases. When a node runs out of memory, it evicts `BestEffort` Pods first, then `Burstable`, and `Guaranteed` last.

```bash
kubectl get pods -o custom-columns=NAME:.metadata.name,QOS:.status.qosClass
```

```text
NAME                    QOS
notes-866b8f89f-4hgs7   Burstable
notes-866b8f89f-w884j   Burstable
notes-866b8f89f-zkt2k   Burstable
postgres-0              BestEffort
```

The database is `BestEffort` because it sets nothing. Give it requests too, so the scheduler reserves room for it.

### OOMKilled and CPU throttling

Save this Pod as `memory-demo.yaml`. It tries to use 200 MiB with a 64 MiB limit. Apply it, wait a few seconds, and look at the container state:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: memory-demo
spec:
  restartPolicy: Never
  containers:
    - name: hog
      image: notes:1.0
      command: ["python", "-c", "data = bytearray(200 * 1024 * 1024)"]
      resources:
        limits:
          memory: 64Mi
```

```bash
kubectl apply -f memory-demo.yaml
kubectl describe pod memory-demo | grep -A3 "State:"
```

```text
pod/memory-demo created
    State:          Terminated
      Reason:       OOMKilled
      Exit Code:    137
```

The Linux kernel killed the process (the out-of-memory killer, OOM), and exit code 137 means it got `SIGKILL`. In a Deployment, the container would restart and end in `CrashLoopBackOff`. The fix is a higher limit or a program that uses less memory.

CPU is different: a container at its CPU limit keeps running, only slower. The same Python loop takes 0.3 seconds in a notes Pod with a `500m` limit, and 3.0 seconds in a Pod with a `100m` limit. A slow app with no errors can be a throttled app. Many teams set a CPU request and no CPU limit for this reason, and set a memory limit always. Delete the demo with `kubectl delete pod memory-demo`.

## LimitRange and ResourceQuota

Two objects help a cluster administrator control resources per namespace. A **LimitRange** sets default requests and limits for containers that do not set their own, and a minimum and maximum. A **ResourceQuota** caps the total that all Pods in a namespace may request, and the number of objects:

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: team-a-quota
  namespace: team-a
spec:
  hard:
    requests.cpu: "1"
    requests.memory: 1Gi
    limits.memory: 2Gi
    pods: "10"
```

To try it, create the `team-a` namespace with `kubectl create namespace team-a` and apply the file. `kubectl describe quota -n team-a` then shows the use against the limits. With a quota on CPU and memory, every new Pod must set those values, either itself or through a LimitRange default, or the API server rejects it. When a Deployment needs more than the quota allows, its extra Pods are not created, and the ReplicaSet events say `exceeded quota`. See [Resource Quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/) and [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) for more.

The notes app now tells Kubernetes when it is healthy and how much it needs. In the next chapter you use those CPU requests to scale it automatically.
