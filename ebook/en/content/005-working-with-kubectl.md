# Working with kubectl

You already used `kubectl` to create Pods, read their logs and open a shell in them. This chapter covers the everyday skills that make the rest of the book easier: grouping objects with namespaces and labels, reading objects in different formats, finding field names, and changing objects safely. You need the kind cluster and the `notes:1.0` image from the Your First Cluster chapter.

## Namespaces

A namespace is a group of objects inside a cluster. Two objects can have the same name in different namespaces, so teams and environments can share one cluster. List the namespaces:

```bash
kubectl get namespaces
```

```text
NAME                 STATUS   AGE
default              Active   2m19s
kube-node-lease      Active   2m19s
kube-public          Active   2m19s
kube-system          Active   2m20s
local-path-storage   Active   2m16s
```

Your objects go to `default` unless you say otherwise. Kubernetes runs its own components in `kube-system`. Use `-n` (`--namespace`) to work in another namespace, for example `kubectl get pods -n kube-system`, and `-A` (`--all-namespaces`) to see all of them. Some objects, such as nodes and namespaces themselves, are cluster-wide.

## Labels and selectors

A label is a key and value pair on an object, such as `app=notes` or `env=dev`. Labels do not change how an object works. They let you, and Kubernetes, find groups of objects. Create a `practice` namespace, so you can delete everything at the end with one command, and start three Pods in it with different labels:

```bash
kubectl create namespace practice
kubectl run notes-dev --image=notes:1.0 --labels=app=notes,env=dev -n practice
kubectl run notes-prod --image=notes:1.0 --labels=app=notes,env=prod -n practice
kubectl run web --image=nginx:1.30 --labels=app=web,env=dev -n practice
kubectl get pods -n practice --show-labels
```

```text
namespace/practice created
pod/notes-dev created
pod/notes-prod created
pod/web created
NAME         READY   STATUS    RESTARTS   AGE   LABELS
notes-dev    1/1     Running   0          6s    app=notes,env=dev
notes-prod   1/1     Running   0          6s    app=notes,env=prod
web          1/1     Running   0          6s    app=web,env=dev
```

A selector is a query on labels, passed with `-l` (`--selector`). A comma means "and". Selectors can also use `!=`, `in` and `notin`, as in `-l 'env in (dev,prod)'`:

```bash
kubectl get pods -n practice -l app=notes,env=dev
```

```text
NAME        READY   STATUS    RESTARTS   AGE
notes-dev   1/1     Running   0          6s
```

![The selector app=notes picks the Pods notes-dev and notes-prod, which have the label app=notes, and skips the web Pod](../assets/images/labels-selectors.png)

Selectors are how Kubernetes objects find each other: a Deployment finds its Pods with a selector, and so does a Service. You will see both in the next two chapters.

`kubectl label` adds and changes labels. Changing an existing value needs `--overwrite`, and a key followed by a minus sign, such as `team-`, removes a label. Annotations are key and value pairs too, but you cannot select objects by them. They hold information for people and tools, such as an owner or a build number:

```bash
kubectl label pod notes-dev -n practice team=blue
kubectl label pod notes-dev -n practice env=test --overwrite
kubectl annotate pod notes-dev -n practice owner=alex@example.com
```

```text
pod/notes-dev labeled
pod/notes-dev labeled
pod/notes-dev annotated
```

## Output formats

The `-o` flag changes what `kubectl get` prints. You already know `-o wide` from the Pods chapter. `-o yaml` (or `-o json`) prints the whole object as the API server stores it: your fields, the defaults Kubernetes filled in, and the `status`:

```bash
kubectl get pod notes-dev -n practice -o yaml
```

```text
apiVersion: v1
kind: Pod
metadata:
  annotations:
    owner: alex@example.com
  labels:
    app: notes
    env: test
    team: blue
...
status:
...
  phase: Running
```

`-o jsonpath` picks single fields from that structure, and `-o custom-columns` builds your own table with a name and a path for each column. The [JSONPath support](https://kubernetes.io/docs/reference/kubectl/jsonpath/) page lists the full syntax.

```bash
kubectl get pods -n practice -o custom-columns=NAME:.metadata.name,IMAGE:.spec.containers[0].image,NODE:.spec.nodeName
kubectl get pods -n practice -o jsonpath='{.items[*].metadata.name}'
```

```text
NAME         IMAGE        NODE
notes-dev    notes:1.0    kind-worker2
notes-prod   notes:1.0    kind-worker2
web          nginx:1.30   kind-worker
notes-dev notes-prod web
```

## kubectl explain

`kubectl explain` shows the documentation of any field, from your cluster's own API. Use dots to go deeper, and add `--recursive` to list all the fields under an object:

```bash
kubectl explain pod.spec.restartPolicy
```

```text
KIND:       Pod
VERSION:    v1

FIELD: restartPolicy <string>
ENUM:
    Always
    Never
    OnFailure
...
```

## Generating YAML with a dry run

You do not need to write manifests from memory. `--dry-run=client` builds an object without sending it to the cluster, and `-o yaml` prints it:

```bash
kubectl run hello --image=notes:1.0 --port=8080 --dry-run=client -o yaml > hello-pod.yaml
cat hello-pod.yaml
```

```text
apiVersion: v1
kind: Pod
metadata:
  labels:
    run: hello
  name: hello
spec:
  containers:
  - image: notes:1.0
    name: hello
    ports:
    - containerPort: 8080
    resources: {}
  dnsPolicy: ClusterFirst
  restartPolicy: Always
status: {}
```

Remove the empty fields such as `status: {}` and you have a clean manifest. This works for other objects too, for example `kubectl create deployment`.

## apply, create and diff

`kubectl create` makes a new object and fails if it exists. `kubectl apply` makes the object match the file: it creates it the first time and updates it after that.

```bash
kubectl apply -f hello-pod.yaml -n practice
kubectl apply -f hello-pod.yaml -n practice
kubectl create -f hello-pod.yaml -n practice
```

```text
pod/hello created
pod/hello unchanged
Error from server (AlreadyExists): error when creating "hello-pod.yaml": pods "hello" already exists
```

Because `apply` gives the same result every time you run it, it is the command to use with files you keep in Git, and the rest of the book uses it. Before you apply a changed file, `kubectl diff` shows what would change. Add the label `env: dev` under `labels` in `hello-pod.yaml` and run:

```bash
kubectl diff -f hello-pod.yaml -n practice
```

```text
--- /tmp/LIVE-4077492059/v1.Pod.practice.hello
+++ /tmp/MERGED-3190969383/v1.Pod.practice.hello
...
   labels:
+    env: dev
     run: hello
...
```

Lines with `+` will be added and lines with `-` removed. Run `kubectl apply -f hello-pod.yaml -n practice` to make the change.

## kubectl edit and server-side apply

`kubectl edit pod hello -n practice` opens the live object in your editor (set by `KUBE_EDITOR` or `EDITOR`) and saves your changes when you close it. Change the image to `notes:2.0`, save and close, and kubectl prints `pod/hello edited`. This is useful for a quick test, but the change is only in the cluster. Your file still says `notes:1.0`, so keep your files as the source of truth.

The `apply` you used so far runs in kubectl, which compares the file with the live object and sends the difference. With server-side apply, the API server does that work and records which tool, called a field manager, owns each field. When you change a field that another manager set, you get a conflict instead of a silent overwrite. Add `--force-conflicts` to take over the field:

```bash
kubectl apply --server-side -f hello-pod.yaml -n practice
kubectl apply --server-side --force-conflicts -f hello-pod.yaml -n practice
```

```text
error: Apply failed with 1 conflict: conflict with "kubectl-edit" using v1: .spec.containers[name="hello"].image
...
pod/hello serverside-applied
```

Kubernetes noticed that `kubectl edit` set the image, and the second command set it back to the value in your file. Server-side apply helps when several tools manage the same objects. Both forms of `apply` work for this book. The [server-side apply](https://kubernetes.io/docs/reference/using-api/server-side-apply/) docs have the details.

## Changing the default namespace

Instead of typing `-n practice` on every command, set the namespace of your current context:

```bash
kubectl config set-context --current --namespace=practice
kubectl config get-contexts
```

```text
Context "kind-kind" modified.
CURRENT   NAME        CLUSTER     AUTHINFO    NAMESPACE
*         kind-kind   kind-kind   kind-kind   practice
```

Now `kubectl get pods` shows the Pods in `practice`. Switch back to `default`, which the next chapters use, and delete the `practice` namespace with everything inside it:

```bash
kubectl config set-context --current --namespace=default
kubectl delete namespace practice
```

```text
Context "kind-kind" modified.
namespace "practice" deleted
```

The [kubectl quick reference](https://kubernetes.io/docs/reference/kubectl/quick-reference/) has many more examples. In the next chapter, you run the notes app with a Deployment, which keeps the right number of Pods running for you.
