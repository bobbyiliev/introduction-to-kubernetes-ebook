# Your First Cluster

In this chapter you install two tools, kubectl and kind, and create a Kubernetes cluster on your own computer. Then you build the example application of this book and copy its images into the cluster. Every later chapter uses the cluster and the images you create here.

## What you need

- **Docker**. kind runs each Kubernetes node as a Docker container. Docker Desktop, OrbStack and Docker Engine on Linux all work. See the [Docker install guide](https://docs.docker.com/engine/install/) if you do not have it yet. The cluster in this book needs about 4 GB of memory for Docker.
- **kubectl**, the command-line tool you use to talk to any Kubernetes cluster.
- **kind** (Kubernetes in Docker), the tool that creates the cluster.
- **git**, to download the example application.

## Install kubectl and kind

On macOS, with Homebrew:

```bash
brew install kubectl kind
```

On Linux, download both binaries and put them in your `PATH` (on an ARM computer, replace `amd64` with `arm64`):

```bash
curl -LO "https://dl.k8s.io/release/v1.37.3/bin/linux/amd64/kubectl"
curl -Lo kind https://kind.sigs.k8s.io/dl/v0.33.0/kind-linux-amd64
sudo install -m 0755 kubectl kind /usr/local/bin/
```

On Windows, with winget:

```bash
winget install -e --id Kubernetes.kubectl
winget install -e --id Kubernetes.kind
```

Check that both work:

```bash
kubectl version --client
kind version
```

```text
Client Version: v1.37.3
Kustomize Version: v5.8.1
kind v0.33.0 go1.26.7 linux/arm64
```

The [kubectl install page](https://kubernetes.io/docs/tasks/tools/) and the [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/) list other ways to install them. kubectl supports clusters one minor version older or newer than itself, so kubectl 1.37 works with clusters from 1.36 to 1.38.

## A one-node cluster

Create a cluster with the default settings:

```bash
kind create cluster
```

```text
Creating cluster "kind" ...
 ✓ Ensuring node image (kindest/node:v1.37.0) 🖼️
 ✓ Preparing nodes 📦
 ✓ Writing configuration 📜
 ✓ Starting control-plane 🕹️
 ✓ Installing CNI 🔌
 ✓ Installing StorageClass 💾
Set kubectl context to "kind-kind"
...
```

The first run downloads the node image `kindest/node:v1.37.0`, so it takes a minute or two. kind then starts one container, sets up Kubernetes 1.37.0 in it, and configures kubectl to use the new cluster. Ask the cluster for its nodes:

```bash
kubectl get nodes
```

```text
NAME                 STATUS   ROLES           AGE   VERSION
kind-control-plane   Ready    control-plane   22s   v1.37.0
```

One node does both jobs: it runs the control plane and your Pods. This is enough to try things, but a cluster with several nodes shows better how Kubernetes spreads Pods. Delete this cluster with `kind delete cluster`.

## The cluster for this book

kind reads the layout of a cluster from a config file. Save this as `kind-config.yaml`:

```yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
```

This asks for one control plane node and two worker nodes. Create the cluster from it and list the nodes. The output of `kind create cluster` is the same as before, with one more step at the end, `Joining worker nodes`:

```bash
kind create cluster --config kind-config.yaml
kubectl get nodes
```

```text
NAME                 STATUS   ROLES           AGE   VERSION
kind-control-plane   Ready    control-plane   24s   v1.37.0
kind-worker          Ready    <none>          15s   v1.37.0
kind-worker2         Ready    <none>          15s   v1.37.0
```

If a node shows `NotReady`, wait a few seconds and run the command again. The nodes are Docker containers, and `docker ps` shows them as `kind-control-plane`, `kind-worker` and `kind-worker2`. This is the cluster used in the rest of the book. See the [kind configuration guide](https://kind.sigs.k8s.io/docs/user/configuration/) for other options.

![kind runs the nodes kind-control-plane, kind-worker and kind-worker2 as Docker containers on your computer, and kubectl talks to the API server on port 6443 in kind-control-plane](../assets/images/kind-cluster.png)

## kubeconfig and contexts

kubectl finds clusters through a **kubeconfig** file, by default `~/.kube/config`. kind added an entry for the new cluster there. The file has three lists:

- **clusters**: the address of each API server and its certificate.
- **users**: the credentials kubectl sends.
- **contexts**: a pair of a cluster and a user, with a name.

The **current context** is the one kubectl uses. View the part of the file for the current context (the certificates are left out):

```bash
kubectl config view --minify
```

```text
apiVersion: v1
clusters:
- cluster:
    certificate-authority-data: DATA+OMITTED
    server: https://127.0.0.1:39683
  name: kind-kind
contexts:
- context:
    cluster: kind-kind
    user: kind-kind
  name: kind-kind
current-context: kind-kind
kind: Config
users:
- name: kind-kind
  ...
```

The context is named `kind-kind`: kind adds `kind-` in front of the cluster name, and the default cluster name is `kind`. List all contexts:

```bash
kubectl config get-contexts
```

```text
CURRENT   NAME        CLUSTER     AUTHINFO    NAMESPACE
*         kind-kind   kind-kind   kind-kind
```

When you work with more than one cluster, for example kind and a cloud cluster, switch between them with `kubectl config use-context kind-kind`. Always check the current context before you change or delete anything. `kubectl cluster-info` shows where the current context points:

```bash
kubectl cluster-info
```

```text
Kubernetes control plane is running at https://127.0.0.1:39683
CoreDNS is running at https://127.0.0.1:39683/api/v1/namespaces/kube-system/services/kube-dns:dns/proxy
...
```

## Delete and create the cluster again

A kind cluster is cheap. When you break something, or when you are done for the day, delete it:

```bash
kind delete cluster
```

```text
Deleting cluster "kind" ...
Deleted nodes: ["kind-worker" "kind-worker2" "kind-control-plane"]
```

To get it back, run `kind create cluster --config kind-config.yaml` again. The new cluster is empty: your objects are gone, and so are the images you load in the next section, so load them again too. Later chapters remind you of this.

## The example application

The book uses a small web application called **notes**. It is a Python web server that answers with a greeting and stores short notes. Its endpoints and settings are described in the `app/README.md` file of the book's repository. Clone the repository:

```bash
git clone https://github.com/bobbyiliev/introduction-to-kubernetes-ebook.git
cd introduction-to-kubernetes-ebook
```

The `app` folder has the code and a Dockerfile. Build two versions of the image. The second one passes a build argument that changes the version the app reports:

```bash
docker build -t notes:1.0 app
docker build --build-arg APP_VERSION=2.0 -t notes:2.0 app
docker images notes
```

```text
IMAGE       ID             DISK USAGE   CONTENT SIZE   EXTRA
notes:1.0   5c5e1e59b954        241MB         53.3MB
notes:2.0   8d760f190ebc        241MB         53.3MB
```

The same two images are also published on GitHub Container Registry, for `amd64` and `arm64`. If you do not want to build them, pull them instead and give them the short names this book uses:

```bash
docker pull ghcr.io/bobbyiliev/notes:1.0
docker pull ghcr.io/bobbyiliev/notes:2.0
docker tag ghcr.io/bobbyiliev/notes:1.0 notes:1.0
docker tag ghcr.io/bobbyiliev/notes:2.0 notes:2.0
```

The images are in your local Docker, but the kind nodes have their own container runtime and cannot see them. Without the next step, Kubernetes would try to download `notes:1.0` from Docker Hub and fail. `kind load docker-image` copies an image into every node of the cluster:

```bash
kind load docker-image notes:1.0
kind load docker-image notes:2.0
```

```text
Image: "notes:1.0" with ID "sha256:5c5e1e59b954f96f493bf0836aa14a2271c8c9b16ffa2bccafa367e82ad64de0" not yet present on node "kind-worker2", loading...
Image: "notes:1.0" with ID "sha256:5c5e1e59b954f96f493bf0836aa14a2271c8c9b16ffa2bccafa367e82ad64de0" not yet present on node "kind-worker", loading...
Image: "notes:1.0" with ID "sha256:5c5e1e59b954f96f493bf0836aa14a2271c8c9b16ffa2bccafa367e82ad64de0" not yet present on node "kind-control-plane", loading...
...
```

When you change the app and build it again, use a new tag (for example `notes:1.1`) and load that. A new tag makes it clear to Kubernetes, and to you, which version each Pod runs.

## Make kubectl faster to type

You will type `kubectl` hundreds of times. Turn on tab completion and add a short alias. For bash, install the `bash-completion` package of your system, then add these lines to `~/.bashrc`. For zsh, add them to `~/.zshrc`, write `zsh` instead of `bash` in the first line, and leave out the `complete` line.

```bash
source <(kubectl completion bash)
alias k=kubectl
complete -o default -F __start_kubectl k
```

Open a new terminal. Now `k get nodes` works, and the Tab key completes commands, object types and even Pod names. The book always writes `kubectl` in full, so the commands work for every reader. See the [kubectl completion reference](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_completion/) for other shells.

[k9s](https://k9scli.io/) is a terminal UI for Kubernetes that shows your Pods and logs in one screen. It is useful once you know the kubectl commands from this book.

## Summary

- kind runs a Kubernetes cluster as Docker containers. `kind-config.yaml` gives you one control plane node and two workers.
- kubectl reads clusters, users and contexts from `~/.kube/config`. The kind cluster's context is `kind-kind`.
- `kind delete cluster` removes everything. After you create the cluster again, load the images again.
- The notes app images are `notes:1.0` and `notes:2.0`, and `kind load docker-image` copies them into the nodes.

In the next chapter, you will run the notes app in the cluster as a Pod.
