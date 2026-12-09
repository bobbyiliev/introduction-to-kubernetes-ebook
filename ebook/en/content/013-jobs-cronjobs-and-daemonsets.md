# Jobs, CronJobs and DaemonSets

A Deployment keeps a web app running all the time. Not every workload looks like that: a database migration runs once and stops, a backup runs every night, and a log collector must run on every node. Kubernetes has a separate object for each of these: Jobs, CronJobs and DaemonSets.

You need the kind cluster from the Your First Cluster chapter, the `postgres-credentials` Secret from the ConfigMaps and Secrets chapter and the `postgres` StatefulSet from the Storage and StatefulSets chapter.

## Jobs

A **Job** runs one or more Pods until they finish with success. When a container exits with code 0, the Job counts a completion. When it fails, the Job starts a new Pod, up to a limit. Save this as `hello-job.yaml`:

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: hello
spec:
  completions: 4
  parallelism: 2
  backoffLimit: 3
  ttlSecondsAfterFinished: 600
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: hello
          image: busybox:1.37
          command: ["sh", "-c", "echo Working on $(hostname); sleep 5"]
```

- `completions` is how many Pods must finish with success, and `parallelism` how many run at the same time. Both default to 1.
- `backoffLimit` is how many times the Job retries failed Pods before it gives up. The default is 6.
- `ttlSecondsAfterFinished` deletes the finished Job and its Pods after this time. Without it, they stay until you delete them.
- `restartPolicy` must be `Never` or `OnFailure`. The Pod default, `Always`, is not allowed in a Job.

Apply it. `kubectl wait` blocks until the Job is complete:

```bash
kubectl apply -f hello-job.yaml
kubectl wait --for=condition=complete job/hello --timeout=120s
kubectl get pods -l job-name=hello
```

```text
job.batch/hello created
job.batch/hello condition met
NAME          READY   STATUS      RESTARTS   AGE
hello-55jt2   0/1     Completed   0          8s
hello-67l7s   0/1     Completed   0          16s
hello-lxsn5   0/1     Completed   0          16s
hello-t5krg   0/1     Completed   0          8s
```

Two Pods ran at a time, as the ages show. Finished Pods stay `Completed`, so `kubectl logs job/hello` still works.

To see a failure, save a Job that always fails, with a lower `backoffLimit`, as `fail-job.yaml`:

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: fail
spec:
  backoffLimit: 2
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: fail
          image: busybox:1.37
          command: ["sh", "-c", "echo Something went wrong; exit 1"]
```

Apply it, wait for it to fail and look at its Pods:

```bash
kubectl apply -f fail-job.yaml
kubectl wait --for=condition=failed job/fail --timeout=180s
kubectl get pods -l job-name=fail
```

```text
job.batch/fail created
job.batch/fail condition met
NAME         READY   STATUS   RESTARTS   AGE
fail-2lpb8   0/1     Error    0          4s
fail-sk24c   0/1     Error    0          25s
fail-xkltt   0/1     Error    0          36s
```

The Job ran the first Pod and two retries, with a longer wait before each retry, and then gave up. `kubectl describe job fail` shows the event `BackoffLimitExceeded: Job has reached the specified backoff limit`. Delete both Jobs with `kubectl delete job hello fail`, which also deletes their Pods.

## CronJobs

A **CronJob** creates a Job on a schedule, like `cron` on a Linux server. A good use for the notes app is a nightly backup of the database with `pg_dump`. Save this as `notes-backup.yaml`. It has a PersistentVolumeClaim for the backup files and the CronJob:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: notes-backups
spec:
  accessModes: ["ReadWriteOnce"]
  resources:
    requests:
      storage: 1Gi
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: notes-backup
spec:
  schedule: "0 2 * * *"
  timeZone: "Europe/Amsterdam"
  concurrencyPolicy: Forbid
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: OnFailure
          containers:
            - name: backup
              image: postgres:19
              envFrom:
                - secretRef:
                    name: postgres-credentials
              command:
                - sh
                - -c
                - |
                  export PGPASSWORD="$POSTGRES_PASSWORD"
                  FILE=/backups/notes-$(date +%Y%m%d-%H%M%S).sql
                  pg_dump -h postgres -U "$POSTGRES_USER" "$POSTGRES_DB" > "$FILE"
                  ls -l /backups
              volumeMounts:
                - name: backups
                  mountPath: /backups
          volumes:
            - name: backups
              persistentVolumeClaim:
                claimName: notes-backups
```

The `postgres:19` image already has `pg_dump`, and the Secret gives it the user, password and database name. The CronJob fields:

- `schedule` uses the cron format, `minute hour day-of-month month day-of-week`. `0 2 * * *` means every day at 02:00. `timeZone` is a name from the IANA time zone database. Without it, the time zone of the kube-controller-manager is used, which is usually UTC.
- `concurrencyPolicy` decides what happens when the previous Job still runs. `Allow` (the default) starts another one, `Forbid` skips the new run, and `Replace` stops the old Job and starts a new one. Two backups at the same time help nobody, so this one uses `Forbid`.
- `jobTemplate` is a normal Job spec. By default the CronJob keeps the last 3 successful Jobs and the last failed one (`successfulJobsHistoryLimit` and `failedJobsHistoryLimit`).

You do not have to wait until 02:00 to test it. `kubectl create job --from` creates a Job from the template of the CronJob and runs it now:

```bash
kubectl apply -f notes-backup.yaml
kubectl get cronjob notes-backup
kubectl create job --from=cronjob/notes-backup notes-backup-manual
kubectl wait --for=condition=complete job/notes-backup-manual --timeout=180s
kubectl logs job/notes-backup-manual
```

```text
persistentvolumeclaim/notes-backups created
cronjob.batch/notes-backup created
NAME           SCHEDULE    TIMEZONE           SUSPEND   ACTIVE   LAST SCHEDULE   AGE
notes-backup   0 2 * * *   Europe/Amsterdam   False     0        <none>          0s
job.batch/notes-backup-manual created
job.batch/notes-backup-manual condition met
total 4
-rw-r--r-- 1 root root 2014 Dec  8 23:40 notes-20261208-234005.sql
```

The dump on the volume holds the notes from the database. A backup in the same cluster does not help if you lose the cluster, so in production copy it to object storage such as DigitalOcean Spaces or Amazon S3.

To pause a CronJob, for example while you work on the database, set `suspend` to `true` with `kubectl patch cronjob notes-backup -p '{"spec":{"suspend":true}}'`. The `SUSPEND` column then shows `True`, and no new Jobs start until you set it back to `false`.

## DaemonSets

A **DaemonSet** runs one copy of a Pod on every node, and adds a Pod when a new node joins. It is the right object for node agents: log collectors, monitoring agents, network and storage plugins. Your kind cluster already runs two DaemonSets in `kube-system`: `kube-proxy` and `kindnet`, the network plugin. Save this as `node-agent.yaml`:

```yaml
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: node-agent
spec:
  selector:
    matchLabels:
      app: node-agent
  template:
    metadata:
      labels:
        app: node-agent
    spec:
      tolerations:
        - key: node-role.kubernetes.io/control-plane
          operator: Exists
          effect: NoSchedule
      containers:
        - name: agent
          image: busybox:1.37
          command: ["sh", "-c", "while true; do echo Checking node $NODE_NAME; sleep 60; done"]
          env:
            - name: NODE_NAME
              valueFrom:
                fieldRef:
                  fieldPath: spec.nodeName
```

A DaemonSet has no `replicas` field. The `fieldRef` puts the name of the node into an environment variable. The control plane node has a **taint**, a mark that keeps Pods away from a node: `kubectl describe node kind-control-plane` shows `Taints: node-role.kubernetes.io/control-plane:NoSchedule`. A Pod can run on a tainted node only with a matching **toleration**, which is what the `tolerations` field gives the agent. Apply it:

```bash
kubectl apply -f node-agent.yaml
kubectl get pods -l app=node-agent -o wide
```

```text
daemonset.apps/node-agent created
NAME               READY   STATUS    RESTARTS   AGE   IP            NODE                 NOMINATED NODE   READINESS GATES
node-agent-7h46q   1/1     Running   0          1s    10.244.1.24   kind-worker          <none>           <none>
node-agent-pchwf   1/1     Running   0          1s    10.244.0.6    kind-control-plane   <none>           <none>
node-agent-wcpqm   1/1     Running   0          1s    10.244.2.24   kind-worker2         <none>           <none>
```

One Pod runs on each node. Without the toleration, there would be only two, on the workers. Delete it with `kubectl delete -f node-agent.yaml`.

## Choosing nodes

By default the scheduler picks any node with enough free CPU and memory. A **nodeSelector** puts Pods only on nodes with given labels. A **taint** keeps away all Pods without a matching toleration; a toleration allows a Pod on the node, but does not send it there. A common pattern combines the two to reserve a node for batch work. Label `kind-worker2` and taint it:

```bash
kubectl label node kind-worker2 disktype=ssd
kubectl taint node kind-worker2 dedicated=batch:NoSchedule
```

```text
node/kind-worker2 labeled
node/kind-worker2 tainted
```

Add `nodeSelector: {disktype: ssd}` under `spec` of the Pod template in `hello-job.yaml` and apply it. The Pods stay `Pending`, and `kubectl describe pod` explains why:

```text
  Warning  FailedScheduling  5s    default-scheduler  0/3 nodes are available: 1 node(s) didn't match Pod's node affinity/selector, 2 node(s) had untolerated taint(s). preemption: 0/3 nodes are available: 3 Preemption is not helpful for scheduling.
```

The selector matches only the tainted node, and the Pods do not tolerate the taint. Delete the Job, add a toleration next to the nodeSelector and apply it again. Now the Pods run on `kind-worker2`, and other Pods stay away from it:

```yaml
      nodeSelector:
        disktype: ssd
      tolerations:
        - key: dedicated
          operator: Equal
          value: batch
          effect: NoSchedule
```

When you are done, remove the taint and the label with a `-` at the end: `kubectl taint node kind-worker2 dedicated=batch:NoSchedule-` and `kubectl label node kind-worker2 disktype-`.

Two more tools in short. **Node affinity** is a more flexible nodeSelector, with rules such as "one of these zones" and preferences instead of hard rules, and **Pod anti-affinity** keeps Pods away from each other. **Topology spread constraints** (`topologySpreadConstraints` in the Pod template) spread the Pods of a Deployment evenly over nodes or zones, so one failed node does not take all of them. Start with `whenUnsatisfiable: ScheduleAnyway`: with `DoNotSchedule`, Pods stay `Pending` when the rule cannot be met, and on kind the tainted control plane node counts as a node with zero Pods, so a four-replica test Deployment got only two running Pods. The [assigning Pods to nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/) page covers these rules.

Jobs and CronJobs run work that ends, DaemonSets run one Pod per node, and labels, taints and spread rules decide where Pods go. In the next chapter you package the notes app with Helm and Kustomize.
