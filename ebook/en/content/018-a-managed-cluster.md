# A Managed Cluster

Your kind cluster runs on your own computer, which is right for learning but not for real users. In this chapter you move the notes app to a managed cluster in the cloud: DigitalOcean Kubernetes, also called DOKS. You use the same manifests as before, and you see what changes when the cluster is real.

This chapter costs money while the cluster runs, so delete everything at the end. You need the notes image and the manifests from the earlier chapters: `notes-deployment.yaml`, `notes-service.yaml`, the ConfigMap and Secret, and the `postgres` StatefulSet from the Storage and StatefulSets chapter.

## What a managed cluster does for you

In a managed cluster, the provider runs the control plane: the API server, etcd, the scheduler and the controller manager. You do not see those machines and you do not pay for them on DOKS. The provider also takes care of:

- **Upgrades.** You choose a new Kubernetes version, and the provider upgrades the control plane and replaces the nodes one by one.
- **Node pools.** A node pool is a group of worker nodes of the same size. You set how many nodes you want, or a minimum and maximum for autoscaling, and the provider creates the virtual machines.
- **Load balancers.** A Service of type `LoadBalancer` gets a real cloud load balancer with a public IP address.
- **Storage.** A PersistentVolumeClaim gets a real block storage volume that can move between nodes.

You still own everything inside the cluster: your Deployments, Services, Secrets, RBAC rules and their security.

![The provider runs the control plane and creates the nodes of the node pool, load balancers and block storage volumes, while you manage your workloads with kubectl](../assets/images/managed-cluster.png)

## Install and set up doctl

`doctl` is the DigitalOcean command line tool. Install it as the [doctl install guide](https://docs.digitalocean.com/reference/doctl/how-to/install/) shows for your system, for example with `brew install doctl` on macOS. Then create an API token in the DigitalOcean control panel under **API**, and give it to doctl:

```bash
doctl auth init
```

doctl asks for the token and saves it in its config file. Keep the token secret, because it gives full access to your account.

## Create a cluster

List the Kubernetes versions and the node sizes you can use:

```bash
doctl kubernetes options versions
```

```text
Slug            Kubernetes Version    Supported Features
1.37.2-do.1     1.37.2                cluster-autoscaler, docr-integration, ha-control-plane, token-authentication
1.36.6-do.1     1.36.6                cluster-autoscaler, docr-integration, ha-control-plane, token-authentication
1.35.10-do.1    1.35.10               cluster-autoscaler, docr-integration, ha-control-plane, token-authentication
```

`doctl kubernetes options sizes` and `doctl kubernetes options regions` list the node sizes and regions in the same way. Create a cluster named `notes-cluster` in the Frankfurt region with one node pool of two nodes:

```bash
doctl kubernetes cluster create notes-cluster \
  --region fra1 \
  --version 1.37.2-do.1 \
  --node-pool "name=notes-pool;size=s-2vcpu-4gb;count=2"
```

```text
Notice: Cluster is provisioning, waiting for cluster to be running
.................................................................
Notice: Cluster created, fetching credentials
Notice: Adding cluster credentials to kubeconfig file found in "/home/alex/.kube/config"
Notice: Setting current-context to do-fra1-notes-cluster
ID                                      Name             Region    Version        Auto Upgrade    Status     Node Pools
6d0e3a7c-2f4b-4c8e-9b1a-5e7f2c9d8a14    notes-cluster    fra1      1.37.2-do.1    false           running    notes-pool
```

It takes a few minutes. doctl adds the cluster to your kubeconfig and makes its context, `do-fra1-notes-cluster`, the current one. Check the nodes:

```bash
kubectl get nodes
```

```text
NAME               STATUS   ROLES    AGE   VERSION
notes-pool-r7k2m   Ready    <none>   2m    v1.37.2
notes-pool-r7k2x   Ready    <none>   2m    v1.37.2
```

There is no control-plane node in the list, because DigitalOcean runs it for you. The node pool can also grow and shrink on its own. Turn on autoscaling with a minimum and a maximum number of nodes:

```bash
doctl kubernetes cluster node-pool update notes-cluster notes-pool --auto-scale --min-nodes 2 --max-nodes 4
```

DOKS then runs the Cluster Autoscaler from the Scaling chapter for you. When Pods stay `Pending` because their resource requests do not fit, it adds a node, and it removes nodes that are not needed. Your kind cluster is still in your kubeconfig as `kind-kind`. Use `kubectl config use-context` to switch between them, and always check which cluster you are talking to before you delete something.

## Save the kubeconfig on another computer

On another computer, or after you remove the context, download the credentials again:

```bash
doctl kubernetes cluster kubeconfig save notes-cluster
```

```text
Notice: Adding cluster credentials to kubeconfig file found in "/home/alex/.kube/config"
Notice: Setting current-context to do-fra1-notes-cluster
```

## Push the image to a registry

The nodes of a cloud cluster cannot see the images on your computer, and `kind load` does not exist here. The image must be in a registry that the nodes can pull from. Create a DigitalOcean Container Registry. The name must be unique, so use your own instead of `alex`:

```bash
doctl registry create alex --region fra1 --subscription-tier starter
```

```text
Name    Endpoint                          Region slug
alex    registry.digitalocean.com/alex    fra1
```

Log Docker in to the registry, then build and push the image:

```bash
doctl registry login
docker buildx build --platform linux/amd64 -t registry.digitalocean.com/alex/notes:1.0 --push app
```

DOKS nodes use the `amd64` architecture. If your computer has an ARM processor, such as an Apple Silicon Mac, `--platform linux/amd64` builds an image the nodes can run. Without it, the Pods fail with an `exec format error`.

Allow the cluster to pull from your private registry:

```bash
doctl kubernetes cluster registry add notes-cluster
```

This adds a pull Secret to every namespace of the cluster and to the `default` ServiceAccount, so you do not need `imagePullSecrets` in your manifests.

## Deploy the same manifests

Change one line in `notes-deployment.yaml`, the image:

```yaml
        image: registry.digitalocean.com/alex/notes:1.0
```

In `notes-service.yaml`, change the type to `LoadBalancer`:

```yaml
spec:
  type: LoadBalancer
```

Then create the ConfigMap and the Secret as you did in the ConfigMaps and Secrets chapter, and apply the files:

```bash
kubectl apply -f postgres.yaml -f notes-deployment.yaml -f notes-service.yaml
kubectl get pods
```

```text
NAME                     READY   STATUS    RESTARTS   AGE
notes-6f9c7b5d48-2xkqp   1/1     Running   0          51s
notes-6f9c7b5d48-8vzlm   1/1     Running   0          51s
notes-6f9c7b5d48-tj4wn   1/1     Running   0          51s
postgres-0               1/1     Running   0          51s
```

Use the file names you used in the Storage and StatefulSets chapter. Nothing else changes. That is the main benefit of Kubernetes: the same YAML works on your computer and in the cloud.

## A public load balancer

DigitalOcean creates a load balancer for the `notes` Service. It takes a minute or two, and the `EXTERNAL-IP` column shows `<pending>` until it is ready:

```bash
kubectl get service notes
```

```text
NAME    TYPE           CLUSTER-IP      EXTERNAL-IP    PORT(S)        AGE
notes   LoadBalancer   10.245.112.37   203.0.113.25   80:31544/TCP   2m14s
```

The app is now on the internet:

```bash
curl http://203.0.113.25
```

```text
Hi from notes 1.0 on notes-6f9c7b5d48-8vzlm
```

Every `LoadBalancer` Service creates a separate load balancer, and each one costs money. With many apps, put one Gateway in front of them, as the Gateway API chapter shows, and give only the Gateway a load balancer. The [load balancer docs](https://docs.digitalocean.com/products/kubernetes/how-to/add-load-balancers/) list the annotations for settings such as HTTPS and health checks.

## Block storage

DOKS has a default StorageClass that creates DigitalOcean volumes:

```bash
kubectl get storageclass
```

```text
NAME                          PROVISIONER                 RECLAIMPOLICY   VOLUMEBINDINGMODE   ALLOWVOLUMEEXPANSION   AGE
do-block-storage (default)    dobs.csi.digitalocean.com   Delete          Immediate           true                   9m
do-block-storage-retain       dobs.csi.digitalocean.com   Retain          Immediate           true                   9m
do-block-storage-xfs          dobs.csi.digitalocean.com   Delete          Immediate           true                   9m
do-block-storage-xfs-retain   dobs.csi.digitalocean.com   Retain          Immediate           true                   9m
```

The `postgres` StatefulSet did not name a StorageClass, so its PersistentVolumeClaim got a volume from `do-block-storage`. Volumes support `ReadWriteOnce`, so one node at a time can mount each one. If the node with `postgres-0` fails, Kubernetes moves the Pod to another node and the volume follows it. With the `Delete` reclaim policy, the volume is deleted with its claim. Use `do-block-storage-retain` for data you want to keep even if someone deletes the claim. For a production database, a managed database service is often the better choice, as the Storage and StatefulSets chapter explains.

## Upgrades and the version skew policy

Kubernetes releases a new minor version about three times a year, and each one gets patches for about fourteen months. Plan to upgrade a few times a year. When DigitalOcean releases a new version, `get-upgrades` lists it, and `upgrade` moves the cluster to the newest one:

```bash
doctl kubernetes cluster get-upgrades notes-cluster
doctl kubernetes cluster upgrade notes-cluster
```

DOKS replaces the control plane first, then the nodes one by one. It drains each node like `kubectl drain` does, so the PodDisruptionBudgets from the Scaling chapter keep enough replicas running. Patch upgrades can also run on their own in a weekly maintenance window:

```bash
doctl kubernetes cluster update notes-cluster --auto-upgrade=true --maintenance-window saturday=02:00
```

Minor version upgrades you always start yourself, until DigitalOcean stops supporting your version and upgrades the cluster for you.

The [version skew policy](https://kubernetes.io/releases/version-skew-policy/) says which versions can work together. The kubelet on a node may be up to three minor versions older than the API server, but never newer. `kubectl` should be within one minor version of the API server. Upgrade one minor version at a time, and read the release notes for removed APIs before you start.

## Cost and deleting the cluster

DOKS charges for the worker nodes by the second, at the same price as Droplets (DigitalOcean virtual machines), and for each load balancer and volume. The control plane is free, unless you turn on the high-availability control plane. The [pricing page](https://docs.digitalocean.com/products/kubernetes/details/pricing/) has the details.

When you are done, delete the cluster. The `--dangerous` flag also deletes the load balancers and volumes that the cluster created, which otherwise keep running and cost money:

```bash
doctl kubernetes cluster delete notes-cluster --dangerous
doctl registry delete
```

Both commands ask you to confirm. The first one also removes the cluster's context from your kubeconfig.

## Other managed services

Every large cloud has a managed Kubernetes service, and your manifests work on all of them:

- **Amazon EKS** (Elastic Kubernetes Service) is often created with the `eksctl` tool.
- **Google GKE** (Google Kubernetes Engine) has an Autopilot mode, where Google also manages the nodes.
- **Azure AKS** (Azure Kubernetes Service) is created with `az aks create`.

The differences are in the add-ons: the load balancers, the StorageClasses, how nodes are created and how cloud users map to Kubernetes RBAC.

## Creating clusters with Terraform

Clicking in a control panel or typing doctl commands is fine to learn, but a team usually describes its clusters in code. With Terraform, a `digitalocean_kubernetes_cluster` resource holds the name, region, version and node pools, and `terraform apply` creates or changes the cluster. The cluster's settings then live in Git and go through code review, like your Kubernetes manifests in the GitOps with Argo CD chapter. See the [Terraform resource docs](https://registry.terraform.io/providers/digitalocean/digitalocean/latest/docs/resources/kubernetes_cluster) for an example.

## Summary

- A managed cluster runs the control plane, upgrades, nodes, load balancers and storage for you.
- `doctl kubernetes cluster create` creates a DOKS cluster and adds it to your kubeconfig.
- Push images to a registry, and build for `amd64` if your computer is ARM.
- The same manifests work. A `LoadBalancer` Service gets a public IP, and claims get `do-block-storage` volumes.
- Upgrade often, one minor version at a time, and delete the cluster with `--dangerous` when you are done.
