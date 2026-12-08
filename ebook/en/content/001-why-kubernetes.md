# Why Kubernetes

Kubernetes is an open-source system that runs containers on a group of servers and keeps them running. This chapter explains the problem it solves, what it does for you and what it leaves to you, and when a smaller tool is the better choice.

## From one container to many

You already know how to run a container with Docker:

```bash
docker run -d -p 8080:8080 notes:1.0
```

On your own computer this is all you need. Now imagine the same application in production. You want three copies of it, so it keeps working when one copy fails. The copies should run on different servers, so one broken server does not take the whole application down. You also need to:

- start a new copy when a container crashes or a server dies
- spread the containers over the servers that have free CPU and memory
- send traffic only to the copies that are healthy
- update to `notes:2.0` one copy at a time, without downtime, and go back if the new version is broken
- give the containers their configuration, passwords and storage
- add more copies when traffic grows and remove them when it drops

You can do all of this by hand, or with scripts, on two or three servers. With ten applications on twenty servers, the scripts become a large and fragile system of their own. Kubernetes is that system, written once and shared by thousands of companies.

## Desired state

The central idea in Kubernetes is the **desired state**. You describe the result you want, for example "three copies of the notes app", and Kubernetes works to make it true and keep it true. It decides which server runs each copy.

You write the description in a YAML file called a **manifest**. Here is the manifest for the example application of this book, which you will write in the Deployments chapter:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: notes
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

The important line is `replicas: 3`. It says "I want three copies of the `notes:1.0` container running at all times". You send this file to Kubernetes with one command, `kubectl apply -f notes-deployment.yaml`. From then on, Kubernetes compares what runs in the cluster with what you asked for. If a container crashes, it starts a new one. If a server goes down, it starts the lost copies on the other servers. If you change `replicas` to 5, it starts two more.

This is called a **declarative** approach: you declare the result, and the system finds the steps. The opposite is the **imperative** approach, where you run each step yourself (`docker run`, `docker stop`, and so on). The declarative approach is what makes Kubernetes reliable, because the work of fixing problems never stops.

<!-- diagram: desired-state: a manifest with replicas 3 on the left, Kubernetes in the middle comparing it with the cluster, and three containers spread over three servers on the right, with one crashed container being replaced -->

## What Kubernetes does for you

A group of servers managed by Kubernetes is called a **cluster**, and each server in it is a **node**. On a cluster, Kubernetes gives you:

- **Scheduling**: it picks a node with enough free CPU and memory for each container.
- **Self-healing**: it restarts crashed containers and replaces the ones lost with a failed node.
- **Scaling**: you change one number to run more or fewer copies, or let Kubernetes change it based on load.
- **Service discovery and load balancing**: the copies of an application get one stable name and address, and traffic is spread over the healthy copies.
- **Rolling updates and rollbacks**: new versions replace old ones step by step, and you can go back with one command.
- **Configuration and secrets**: settings and passwords live outside the image and are given to the containers when they start.
- **Storage**: containers can ask for disks that keep their data when the container is replaced.

You will use each of these in this book.

## What Kubernetes does not do

Kubernetes runs containers. It leaves many other jobs to other tools:

- It does not build your images. You still write a Dockerfile and run `docker build`, or let a CI pipeline do it.
- It does not deploy your code when you push to Git. CI/CD tools and GitOps tools such as Argo CD do that, and you will meet Argo CD in the GitOps with Argo CD chapter.
- It does not come with a full logging and monitoring system. It shows the logs of a container and basic events, and you add tools such as Prometheus or a hosted service for more.
- It does not fix your application. If the app keeps its data in memory or cannot run as more than one copy, running it on Kubernetes will not change that.

Kubernetes is often called "a platform for building platforms". It gives you the building blocks, and you or your cloud provider add the rest. The [Kubernetes overview](https://kubernetes.io/docs/concepts/overview/) in the official docs describes both lists in more detail.

## A short history

Google ran its own services in containers for many years before Docker existed. Its internal system for this is called **Borg**, and it runs most of Google's services. In June 2014, Google released Kubernetes as an open-source project, based on the lessons from Borg. Version 1.0 came out in July 2015.

At the same time, Google and other companies created the **Cloud Native Computing Foundation (CNCF)**, part of the Linux Foundation, and gave Kubernetes to it as its first project. Since then, Kubernetes has been developed in the open by thousands of contributors from many companies. A new minor version comes out about three times a year, and each version gets patches for about 14 months. This book uses Kubernetes 1.37.

You will often see the name written as **K8s**: a K, then the 8 letters "ubernete", then an s.

## When not to use Kubernetes

Kubernetes solves real problems, but it also adds work. You need to learn it, keep the cluster up to date, and pay for the servers it runs on. It is a poor fit when:

- You run one or two small applications that fit on one server. Docker Compose on that server is enough.
- Your team is small and nobody has time to look after a cluster. A platform service that runs containers for you is often a better choice.
- Your application cannot run as more than one copy and does not need to. Most of the benefits of Kubernetes come from running many copies.

Kubernetes starts to pay off when you have several applications, several servers, and a need for updates without downtime. Even then, a managed cluster from a cloud provider removes much of the work, as you will see below.

## Ways to run Kubernetes

There are three common ways to get a cluster:

- **On your computer**, for learning and testing. **kind** (Kubernetes in Docker) runs each node as a Docker container, and this book uses it. **minikube** runs a cluster in a container or a virtual machine. **k3d** runs **k3s**, a small Kubernetes distribution, in Docker. **Docker Desktop** and **OrbStack** have a built-in cluster that you turn on in the settings.
- **Self-managed on your own servers**, with tools such as kubeadm or k3s. You install and upgrade everything yourself, including the control plane that runs the cluster.
- **Managed by a cloud provider**: DigitalOcean Kubernetes (DOKS), Amazon EKS, Google GKE and Azure AKS. The provider runs the control plane, upgrades it, and connects the cluster to its load balancers and disks. You pay for the worker nodes and use the cluster with the same tools as a local one.

The manifests and commands in this book work the same way on all of them. You will build everything on kind first, and in the A Managed Cluster chapter you will deploy the same application to a managed cluster in the cloud.

## Summary

- Kubernetes runs containers on a cluster of nodes and keeps them in the state you describe.
- You write the desired state in YAML manifests, and Kubernetes keeps fixing the cluster to match it.
- It handles scheduling, self-healing, scaling, load balancing, updates, configuration and storage, and leaves image builds, CI/CD and monitoring to other tools.
- For one small application on one server, Docker Compose is often enough.

In the next chapter, you will look at the parts a cluster is made of and how they work together to keep your desired state.
