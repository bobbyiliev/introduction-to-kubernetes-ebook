# Scaling

Traffic to an application goes up and down during the day. In this chapter you let Kubernetes add Pods when the notes app is busy and remove them when it is quiet, and you learn how to take a node out of service without taking the app down with it.

You need the state from the earlier chapters: the kind cluster and notes images from the Your First Cluster chapter, the notes Deployment and Service from the Deployments and Services chapters, the ConfigMap and Secret from the ConfigMaps and Secrets chapter, the `postgres` StatefulSet from the Storage and StatefulSets chapter, and the probes and resources from the Health Checks and Resources chapter.

## Scaling by hand

You already know the first way to scale from the Deployments chapter. `kubectl scale` changes the number of replicas:

```bash
kubectl scale deployment notes --replicas=5
kubectl get deployment notes
```

```text
deployment.apps/notes scaled
NAME    READY   UP-TO-DATE   AVAILABLE   AGE
notes   3/5     3            3           2m37s
```

A few seconds later all five Pods are ready. Scale back with `kubectl scale deployment notes --replicas=3`. This works, but someone has to watch the load and run the command. The rest of the chapter makes Kubernetes do it.

## Installing metrics-server

To scale on CPU, Kubernetes must know how much CPU each Pod uses. The **metrics-server** add-on collects CPU and memory usage from the kubelet on every node every 15 seconds and serves it through the Kubernetes API. Managed clusters often install it for you. On kind you install it yourself:

```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.1/components.yaml
```

On kind, the Pod starts but never becomes ready. Its logs show why:

```bash
kubectl -n kube-system logs deployment/metrics-server
```

```text
E1208 23:30:18.749605       1 scraper.go:149] "Failed to scrape node" err="Get \"https://172.18.0.3:10250/metrics/resource\": tls: failed to verify certificate: x509: cannot validate certificate for 172.18.0.3 because it doesn't contain any IP SANs" node="kind-worker2"
...
```

The kubelets in kind use self-signed certificates. For a local test cluster, tell metrics-server not to verify them by adding the `--kubelet-insecure-tls` argument. Do not do this on a production cluster.

```bash
kubectl -n kube-system patch deployment metrics-server --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
```

```text
deployment.apps/metrics-server patched
```

Wait about a minute for the first metrics, then use `kubectl top` to see the usage of nodes and Pods:

```bash
kubectl top nodes
kubectl top pods
```

```text
NAME                 CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)
kind-control-plane   46m          0%       627Mi           2%
kind-worker          11m          0%       218Mi           0%
kind-worker2         10m          0%       230Mi           0%
NAME                     CPU(cores)   MEMORY(bytes)
notes-6f5cc94b6c-2wtg4   1m           26Mi
notes-6f5cc94b6c-j5fvp   1m           25Mi
notes-6f5cc94b6c-ndwzc   1m           26Mi
postgres-0               1m           29Mi
```

`46m` means 46 millicores, or 4.6% of one CPU core. metrics-server keeps only the latest values. For graphs and history you need a monitoring system such as Prometheus.

## CPU requests

The autoscaler measures CPU as a percentage of the CPU **request**, the amount of CPU a container asks for. The notes container got a request of `cpu: 100m` in the Health Checks and Resources chapter. Without a request there is nothing to compare with. The autoscaler then shows `<unknown>` as the CPU value, and `kubectl describe hpa` reports `missing request for cpu in container notes`. Add requests before you autoscale a Deployment.

## A HorizontalPodAutoscaler

A **HorizontalPodAutoscaler** (HPA) changes the `replicas` field of a Deployment based on a metric. "Horizontal" means more or fewer Pods. Save this as `notes-hpa.yaml`:

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: notes
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: notes
  minReplicas: 2
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 50
```

The HPA keeps between 2 and 10 Pods and aims for an average CPU use of 50% of the request, which is 50m per Pod. Apply it and check it:

```bash
kubectl apply -f notes-hpa.yaml
kubectl get hpa notes
```

```text
horizontalpodautoscaler.autoscaling/notes created
NAME    REFERENCE          TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
notes   Deployment/notes   cpu: 1%/50%   2         10        3          105s
```

Every 15 seconds the HPA controller reads the metrics and computes the replicas it wants: the current replicas times the current usage divided by the target, rounded up. With 3 Pods at 190% and a target of 50%, it wants `3 * 190 / 50 = 11.4`, so 12 Pods, capped at `maxReplicas`. `kubectl autoscale deployment notes --cpu=50% --min=2 --max=10` creates the same HPA from the command line, but a file is easier to review and keep in Git.

![metrics-server reads the CPU use of the notes Pods from the kubelets, the notes HPA compares it with its 50% target and changes the replicas of the notes Deployment, which adds or removes Pods](../assets/images/hpa-loop.png)

## Watching it scale

The notes app has a `/work?ms=N` endpoint that uses the CPU for N milliseconds. Start a Pod that calls it in a loop through the `notes` Service:

```bash
kubectl run load --image=busybox:1.37 --restart=Never -- \
  /bin/sh -c "while true; do wget -q -O- http://notes/work?ms=100 > /dev/null; done"
```

Watch the HPA in a second terminal. Press `Ctrl+C` to stop watching:

```bash
kubectl get hpa notes --watch
```

```text
NAME    REFERENCE          TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
notes   Deployment/notes   cpu: 1%/50%   2         10        3          111s
notes   Deployment/notes   cpu: 17%/50%   2         10        3          2m
notes   Deployment/notes   cpu: 190%/50%   2         10        3          2m15s
notes   Deployment/notes   cpu: 167%/50%   2         10        6          2m30s
notes   Deployment/notes   cpu: 75%/50%    2         10        10         2m45s
notes   Deployment/notes   cpu: 59%/50%    2         10        10         3m
```

Within a minute the Deployment grows from 3 to 10 Pods, and the load is spread over all of them. Now stop the load and keep watching:

```bash
kubectl delete pod load
kubectl get hpa notes --watch
```

```text
pod "load" deleted from default namespace
NAME    REFERENCE          TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
notes   Deployment/notes   cpu: 58%/50%   2         10        10         3m16s
notes   Deployment/notes   cpu: 19%/50%   2         10        10         3m31s
notes   Deployment/notes   cpu: 1%/50%    2         10        10         3m46s
notes   Deployment/notes   cpu: 1%/50%    2         10        10         8m16s
notes   Deployment/notes   cpu: 1%/50%    2         10        4          8m31s
notes   Deployment/notes   cpu: 1%/50%    2         10        2          8m46s
```

CPU use drops to 1% within a minute, but the HPA waits about five minutes before it removes Pods, and then it goes down to `minReplicas`. `kubectl describe hpa notes` lists each change as an event, for example `New size: 10; reason: cpu resource utilization (percentage of request) above target` and `New size: 2; reason: All metrics below target`.

## Scaling behavior

The HPA scales up fast and scales down slowly. By default it can double the Pods, or add 4 if that is more, every 15 seconds, which is why the Deployment went from 3 to 6 to 10. When it scales down, it uses the highest replica count it computed in the last 5 minutes. This **stabilization window** stops the Deployment from shrinking and growing again when the load goes up and down for a short time. You can change this in the `behavior` field of the HPA. For example, to scale down after 1 minute and remove at most 2 Pods per minute, add this under `spec` in `notes-hpa.yaml`:

```yaml
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 60
      policies:
        - type: Pods
          value: 2
          periodSeconds: 60
```

The HPA can also scale on memory, and on custom metrics such as requests per second when an adapter like the Prometheus Adapter or KEDA provides them. CPU is the place to start. The [HPA walkthrough](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/) in the Kubernetes docs covers the other metric types.

## Bigger Pods: in-place resize and the VPA

Sometimes a Pod needs more CPU or memory instead of more copies. Since Kubernetes 1.35 you can change the CPU and memory of a running Pod without restarting it. This is called **in-place Pod resize**, and it works through the `resize` subresource of the Pod:

```bash
kubectl patch pod notes-57fc948d8d-8qd7c --subresource resize \
  --patch '{"spec":{"containers":[{"name":"notes","resources":{"requests":{"cpu":"200m"},"limits":{"cpu":"800m"}}}]}}'
kubectl get pod notes-57fc948d8d-8qd7c -o jsonpath='{.status.containerStatuses[0].resources}'
```

```text
pod/notes-57fc948d8d-8qd7c patched
{"limits":{"cpu":"800m","memory":"128Mi"},"requests":{"cpu":"200m","memory":"64Mi"}}
```

Use the name of one of your notes Pods. The container now has more CPU, and its restart count is still 0. The change lives only in this Pod: the next Pod the Deployment creates gets the values from the Pod template again. If a node does not have room for the new size, the Pod gets a `PodResizePending` condition that explains why.

The **Vertical Pod Autoscaler** (VPA) is an add-on that does this for you. It watches the real usage of your Pods over time, recommends requests, and can apply them, by resizing Pods in place where possible or by recreating them. Do not let the VPA and an HPA both act on the CPU of the same Deployment, because they work against each other. The VPA is not part of Kubernetes itself; see the [VPA project](https://github.com/kubernetes/autoscaler/tree/master/vertical-pod-autoscaler) to install it.

## Adding nodes: cluster autoscaling

The HPA adds Pods, but the Pods need room on the nodes. When the scheduler cannot place a Pod because no node has enough free CPU or memory, the Pod stays `Pending`. A cluster autoscaler watches for such Pods and adds nodes, and it removes nodes that stay mostly empty. The [Cluster Autoscaler](https://github.com/kubernetes/autoscaler/tree/master/cluster-autoscaler) works with node groups that you define in your cloud, and [Karpenter](https://karpenter.sh/) picks and creates the right node for the waiting Pods. On a managed cluster such as DigitalOcean Kubernetes, you turn on autoscaling for a node pool with a minimum and maximum number of nodes (see the A Managed Cluster chapter). A kind cluster has a fixed number of nodes.

## Node maintenance: cordon, drain and PodDisruptionBudgets

Before you upgrade or repair a node, you move its Pods away. `kubectl cordon` marks a node as unschedulable, so no new Pods start there. `kubectl drain` cordons the node and then **evicts** its Pods, and their controllers start new Pods on other nodes.

Draining can still hurt you: if both notes Pods run on the same node, both go away at once. A **PodDisruptionBudget** (PDB) limits how many Pods of an app may be down at the same time because of planned work such as a drain. Save this as `notes-pdb.yaml`:

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: notes
spec:
  maxUnavailable: 1
  selector:
    matchLabels:
      app: notes
```

```bash
kubectl apply -f notes-pdb.yaml
kubectl get pdb notes
```

```text
poddisruptionbudget.policy/notes created
NAME    MIN AVAILABLE   MAX UNAVAILABLE   ALLOWED DISRUPTIONS   AGE
notes   N/A             1                 1                     0s
```

You can use `minAvailable` instead, but a PDB that allows zero disruptions blocks a drain forever. Now drain `kind-worker`. `--ignore-daemonsets` skips Pods that run on every node, and `--delete-emptydir-data` allows evicting Pods with `emptyDir` volumes:

```bash
kubectl drain kind-worker --ignore-daemonsets --delete-emptydir-data
```

```text
node/kind-worker cordoned
Warning: ignoring DaemonSet-managed Pods: kube-system/kindnet-p59c5, kube-system/kube-proxy-rjfl8
evicting pod kube-system/metrics-server-76558b4bb9-mxd9f
evicting pod default/notes-57fc948d8d-gl6tb
pod/notes-57fc948d8d-gl6tb evicted
pod/metrics-server-76558b4bb9-mxd9f evicted
node/kind-worker drained
```

`kubectl get nodes` now shows `kind-worker` as `Ready,SchedulingDisabled`, and the evicted notes Pod starts again on `kind-worker2`. When an eviction would break the budget, `drain` waits and retries, and prints `Cannot evict pod as it would violate the pod's disruption budget` until a replacement Pod is ready. Your node pool must have room for the evicted Pods, or the drain waits forever. One more thing to know on kind: the volume of `postgres-0` lives on one node, so if you drain that node, the database Pod stays `Pending` until the node is back. When the work is done, make the node schedulable again with `kubectl uncordon kind-worker`.

Managed clusters drain nodes this way during upgrades, so a PDB for each important app is worth the few lines of YAML. See [configuring a PodDisruptionBudget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/) for more.

The HPA adds Pods, in-place resize and the VPA make Pods bigger, a cluster autoscaler adds nodes, and a PodDisruptionBudget keeps the app up while you drain a node. In the next chapter you run work that finishes, such as backups, with Jobs and CronJobs.
