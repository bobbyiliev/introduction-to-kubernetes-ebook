# How Kubernetes Works

Before you deploy anything, it helps to know what a cluster is made of. When something goes wrong later, you will know which part to look at. This chapter explains the parts and shows them on a real kind cluster.

You will create this cluster in the next chapter. You can read this chapter first and run the commands after that, or come back to it.

## Control plane and nodes

A Kubernetes cluster has two kinds of machines:

- The **control plane** is the brain of the cluster. It stores the desired state, decides where containers run, and watches that everything matches what you asked for. In production it usually runs on three machines, so it keeps working when one fails.
- The **worker nodes** run your containers. A cluster can have one worker node or thousands.

You never log in to a node to start a container. You send your manifests to the control plane, and the control plane tells the nodes what to run.

<!-- diagram: cluster-architecture: kubectl talking to the API server; the control plane with API server, etcd, scheduler and controller manager; two worker nodes, each with kubelet, container runtime, kube-proxy and a few Pods -->

## The control plane

The control plane is made of four main programs:

- **kube-apiserver** (the **API server**) is the front door of the cluster. Every request goes through it: from you, from the nodes, and from the other control plane parts. It checks who you are, checks that your request is valid, and saves it.
- **etcd** is a key-value database that stores the whole state of the cluster. Only the API server talks to it. If you lose etcd and have no backup, you lose the cluster.
- **kube-scheduler** (the **scheduler**) watches for new Pods that have no node yet and picks a node for each one, based on the free CPU and memory and any rules you set. A **Pod** is the unit Kubernetes runs: one or more containers that run together. The Pods chapter covers them.
- **kube-controller-manager** (the **controller manager**) runs many small control loops called **controllers**. Each one looks after one kind of object. For example, the Deployment controller makes sure each Deployment has the right ReplicaSet, and the ReplicaSet controller makes sure the right number of Pods exists. The Deployments chapter explains both.

On a cloud provider there is often a fifth part, the **cloud-controller-manager**, which creates cloud load balancers and connects the cluster to the provider's API.

## The nodes

Every node runs three programs:

- The **kubelet** is the agent of Kubernetes on the node. It asks the API server which Pods should run on its node, starts their containers, checks their health, and reports their status back.
- The **container runtime** pulls images and runs the containers. Kubernetes talks to it through the **Container Runtime Interface (CRI)**. The most common runtime is **containerd**, the same runtime Docker uses inside. Kubernetes does not need Docker on the nodes.
- **kube-proxy** sets up the network rules that send traffic for a Service to the right Pods. The Services chapter explains Services.

## See the parts on kind

kind runs each node as a Docker container named after the node: `kind-control-plane`, `kind-worker` and `kind-worker2`. The API server listens on port 6443 inside `kind-control-plane`, and Docker forwards a local port to it. This is how `kubectl` on your computer reaches the API server.

Most cluster parts run as Pods in the `kube-system` **namespace**. A namespace is a group of objects inside a cluster. The Working with kubectl chapter covers namespaces. List the Pods there, with the node each one runs on:

```bash
kubectl get pods -n kube-system -o wide
```

```text
NAME                                         READY   STATUS    RESTARTS   AGE     IP            NODE                 NOMINATED NODE   READINESS GATES
coredns-559f6c778d-w5bwd                     1/1     Running   0          9m55s   10.244.0.3    kind-control-plane   <none>           <none>
coredns-559f6c778d-wk2ql                     1/1     Running   0          33s     10.244.1.10   kind-worker2         <none>           <none>
etcd-kind-control-plane                      1/1     Running   0          10m     172.18.0.4    kind-control-plane   <none>           <none>
kindnet-5n77r                                1/1     Running   0          9m53s   172.18.0.3    kind-worker2         <none>           <none>
kindnet-6ncp4                                1/1     Running   0          9m53s   172.18.0.2    kind-worker          <none>           <none>
kindnet-zdhqz                                1/1     Running   0          9m55s   172.18.0.4    kind-control-plane   <none>           <none>
kube-apiserver-kind-control-plane            1/1     Running   0          10m     172.18.0.4    kind-control-plane   <none>           <none>
kube-controller-manager-kind-control-plane   1/1     Running   0          10m     172.18.0.4    kind-control-plane   <none>           <none>
kube-proxy-52ddk                             1/1     Running   0          9m55s   172.18.0.4    kind-control-plane   <none>           <none>
kube-proxy-jpqth                             1/1     Running   0          9m53s   172.18.0.2    kind-worker          <none>           <none>
kube-proxy-v9r7z                             1/1     Running   0          9m53s   172.18.0.3    kind-worker2         <none>           <none>
kube-scheduler-kind-control-plane            1/1     Running   0          10m     172.18.0.4    kind-control-plane   <none>           <none>
```

You can find every part from this chapter:

- `kube-apiserver`, `etcd`, `kube-scheduler` and `kube-controller-manager` run on the control plane node. The kubelet starts them from files in `/etc/kubernetes/manifests` on that node. Pods started this way are called **static Pods**.
- `kube-proxy` runs once on every node.
- `kindnet` is the network plugin of kind, also once on every node.
- `coredns` is the DNS server of the cluster. It gives Services names such as `notes.default.svc.cluster.local`.

The kubelet and containerd do not show up as Pods. They run as normal programs on each node, because they are the ones that start the Pods.

## Objects, spec and status

Everything you create in Kubernetes is an **object**: a Pod, a Deployment, a Service, a Secret. Each object has two important parts:

- **spec** is the desired state. You write it.
- **status** is the current state. Kubernetes writes it.

CoreDNS runs as a Deployment, so you can look at both parts. The output is long, so only some lines are shown here:

```bash
kubectl get deployment coredns -n kube-system -o yaml
```

```text
apiVersion: apps/v1
kind: Deployment
metadata:
  ...
  name: coredns
  namespace: kube-system
spec:
  ...
  replicas: 2
  ...
status:
  availableReplicas: 2
  ...
  readyReplicas: 2
  replicas: 2
```

The spec asks for two replicas, and the status says two are ready. When the two parts are different, a controller has work to do.

## The reconcile loop

Every controller runs the same loop, again and again:

1. Read the desired state (the spec).
2. Look at the current state.
3. If they are different, take a step to bring them closer.

This is called **reconciliation**. You can watch it work. Delete one of the CoreDNS Pods (on a kind cluster this is safe), then list them again:

```bash
kubectl delete pod -n kube-system coredns-559f6c778d-wk2ql
kubectl get pods -n kube-system -l k8s-app=kube-dns
```

```text
pod "coredns-559f6c778d-wk2ql" deleted from kube-system namespace
NAME                       READY   STATUS    RESTARTS   AGE
coredns-559f6c778d-9f6wb   1/1     Running   0          5s
coredns-559f6c778d-w5bwd   1/1     Running   0          10m
```

Use one of your own Pod names, because the names on your cluster are different. The `-l k8s-app=kube-dns` part selects Pods by their **label**, a key and value attached to an object. A new Pod took the place of the deleted one within seconds. The **events** of the namespace show each part doing its job:

```bash
kubectl events -n kube-system
```

```text
...
7s          Normal    SuccessfulCreate    ReplicaSet/coredns-559f6c778d                    Created pod: coredns-559f6c778d-9f6wb
7s          Normal    Scheduled           Pod/coredns-559f6c778d-9f6wb                     Successfully assigned kube-system/coredns-559f6c778d-9f6wb to kind-worker
7s          Normal    Killing             Pod/coredns-559f6c778d-wk2ql                     Stopping container coredns
7s          Warning   Unhealthy           Pod/coredns-559f6c778d-9f6wb                     Readiness probe failed: Get "http://10.244.2.5:8181/ready": dial tcp 10.244.2.5:8181: connect: connection refused
7s          Normal    Started             Pod/coredns-559f6c778d-9f6wb                     Container started
7s          Normal    Created             Pod/coredns-559f6c778d-9f6wb                     Container created
7s          Normal    Pulled              Pod/coredns-559f6c778d-9f6wb                     Container image "registry.k8s.io/coredns/coredns:v1.14.6" already present on machine and can be accessed by the pod
```

The ReplicaSet controller saw one Pod missing and created a new Pod object. The scheduler picked `kind-worker` for it. The kubelet on `kind-worker` saw the new Pod, found the image already on the node, and started the container with containerd. Events from the same second can show up in any order. The warning is normal: the new container was not ready to answer for a moment after it started.

None of these parts talked to each other directly. Each one only read and wrote objects through the API server.

## Everything goes through the API

`kubectl` is an HTTP client for the API server. Add `-v=6` to any command to see the requests it sends:

```bash
kubectl get nodes -v=6
```

```text
I1208 23:38:32.402631   14786 loader.go:408] Config loaded from file:  /root/.kube/config
...
I1208 23:38:32.411017   14786 round_trippers.go:632] "Response" verb="GET" url="https://127.0.0.1:39683/api/v1/nodes?limit=500" status="200 OK" milliseconds=3
NAME                 STATUS   ROLES           AGE     VERSION
kind-control-plane   Ready    control-plane   9m44s   v1.37.0
kind-worker          Ready    <none>          9m35s   v1.37.0
kind-worker2         Ready    <none>          9m35s   v1.37.0
```

The first line shows where kubectl found its settings, and the `Response` line shows the HTTP request: a `GET` on the `/api/v1/nodes` path of the API server.

Each kind of object is a **resource** in the API. `kubectl api-resources` lists all of them, with their short names, API group and version:

```bash
kubectl api-resources
```

```text
NAME                                SHORTNAMES   APIVERSION                        NAMESPACED   KIND
bindings                                         v1                                true         Binding
componentstatuses                   cs           v1                                false        ComponentStatus
configmaps                          cm           v1                                true         ConfigMap
...
pods                                po           v1                                true         Pod
...
services                            svc          v1                                true         Service
...
deployments                         deploy       apps/v1                           true         Deployment
replicasets                         rs           apps/v1                           true         ReplicaSet
...
```

The `APIVERSION` column is the value you write in the `apiVersion` field of a manifest, and `KIND` is the value of the `kind` field. The short names save typing: `kubectl get po` is the same as `kubectl get pods`. `NAMESPACED` tells you if the object lives in a namespace (a Pod) or belongs to the whole cluster (a Node).

The API can also be extended. A **CustomResourceDefinition (CRD)** adds a new kind of object, and tools such as the Gateway API and Argo CD use CRDs. You will install some in later chapters.

## Plugins and add-ons

Kubernetes leaves some jobs to plugins, through three standard interfaces:

- **CRI** (Container Runtime Interface): how the kubelet talks to the container runtime, such as containerd or CRI-O.
- **CNI** (Container Network Interface): how Pods get IP addresses and reach each other across nodes. kind uses kindnet; other common plugins are Calico and Cilium.
- **CSI** (Container Storage Interface): how disks from a cloud provider or a storage system are attached to Pods.

**Add-ons** are extra features that run in the cluster as normal Pods. CoreDNS is an add-on that almost every cluster has. Others you will install in this book are metrics-server (CPU and memory numbers for autoscaling), Envoy Gateway (traffic from outside the cluster) and Argo CD (GitOps). See the [add-ons page](https://kubernetes.io/docs/concepts/cluster-administration/addons/) for more, and the [cluster components page](https://kubernetes.io/docs/concepts/overview/components/) for the details of each part.

## Summary

- The control plane (API server, etcd, scheduler, controller manager) stores and manages the desired state.
- Each node runs the kubelet, a container runtime and kube-proxy, and runs your Pods.
- Every object has a spec (what you want) and a status (what is there), and controllers reconcile the two in a loop.
- All parts talk only to the API server, and `kubectl` is a client of the same API.

In the next chapter, you will install kind and kubectl and create the cluster you saw here.
