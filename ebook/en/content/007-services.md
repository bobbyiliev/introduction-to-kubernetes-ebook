# Services

Your notes app runs in three Pods, but nothing connects to them yet. A Service gives a group of Pods one stable name and address, and spreads the requests between them. This chapter shows the Service types you will use most and how to test them on kind. You need the `notes` Deployment from the Deployments chapter.

## Why Pod IPs are not enough

Every Pod gets its own IP address. List the notes Pods with their IPs, delete one, and list them again:

```bash
kubectl get pods -o wide
kubectl delete pod notes-b64646465-bzfff
kubectl get pods -o wide
```

```text
NAME                    READY   STATUS    RESTARTS   AGE    IP            NODE           NOMINATED NODE   READINESS GATES
notes-b64646465-bzfff   1/1     Running   0          4m2s   10.244.2.12   kind-worker    <none>           <none>
notes-b64646465-j279s   1/1     Running   0          4m3s   10.244.1.15   kind-worker2   <none>           <none>
notes-b64646465-qcgtk   1/1     Running   0          4m3s   10.244.2.11   kind-worker    <none>           <none>
pod "notes-b64646465-bzfff" deleted from default namespace
NAME                    READY   STATUS    RESTARTS   AGE    IP            NODE           NOMINATED NODE   READINESS GATES
notes-b64646465-j279s   1/1     Running   0          4m4s   10.244.1.15   kind-worker2   <none>           <none>
notes-b64646465-pdvsv   1/1     Running   0          1s     10.244.1.18   kind-worker2   <none>           <none>
notes-b64646465-qcgtk   1/1     Running   0          4m4s   10.244.2.11   kind-worker    <none>           <none>
```

The Deployment replaced the Pod, but the new Pod has a new IP address. Pods also change during every rolling update and every scale. If another application had saved `10.244.2.12`, it would now point at nothing. A Service solves this.

## A ClusterIP Service

Save this as `notes-service.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: notes
spec:
  type: ClusterIP
  selector:
    app: notes
  ports:
    - port: 80
      targetPort: 8080
```

The `selector` picks the Pods that receive traffic: every Pod with the label `app: notes`, the same label the Deployment puts on its Pods. `port` is the port of the Service, and `targetPort` is the port the container listens on. `ClusterIP` is the default type: the Service gets a virtual IP address that works only inside the cluster.

```bash
kubectl apply -f notes-service.yaml
kubectl get services
```

```text
service/notes created
NAME         TYPE        CLUSTER-IP    EXTERNAL-IP   PORT(S)   AGE
kubernetes   ClusterIP   10.96.0.1     <none>        443/TCP   11m
notes        ClusterIP   10.96.8.114   <none>        80/TCP    0s
```

The `kubernetes` Service is created by the cluster and points to the API server. The cluster IP of `notes` stays the same for as long as the Service exists, however often its Pods change.

![A client Pod sends a request to port 80 of the notes Service at 10.96.8.114, which forwards it to port 8080 of one of the three Pods with the label app=notes](../assets/images/clusterip-service.png)

## Testing from a temporary Pod

A cluster IP is not reachable from your computer, so test the Service from inside the cluster. Start a temporary Pod with curl and open a shell in it. `--rm` deletes the Pod when you leave the shell, and `-it` connects your terminal:

```bash
kubectl run tmp --image=curlimages/curl:8.23.0 --rm -it --restart=Never -- sh
```

```text
All commands and output from this session will be recorded in container logs, including credentials and sensitive information passed through the command prompt.
If you don't see a command prompt, try pressing enter.
~ $
```

At the `~ $` prompt, call the Service by its name a few times, look at the DNS settings of the Pod, call the Service by its full name, and leave the shell:

```bash
for i in 1 2 3 4 5 6; do curl -s http://notes; done
cat /etc/resolv.conf
curl -s http://notes.default.svc.cluster.local
exit
```

```text
Hello from notes 1.0 on notes-b64646465-j279s
Hello from notes 1.0 on notes-b64646465-qcgtk
Hello from notes 1.0 on notes-b64646465-qcgtk
Hello from notes 1.0 on notes-b64646465-pdvsv
Hello from notes 1.0 on notes-b64646465-j279s
Hello from notes 1.0 on notes-b64646465-j279s
search default.svc.cluster.local svc.cluster.local cluster.local
nameserver 10.96.0.10
options ndots:5
Hello from notes 1.0 on notes-b64646465-j279s
pod "tmp" deleted from default namespace
```

The requests go to port 80 of the Service and arrive at port 8080 of the three Pods. The Service picks a Pod for each new connection, so the load is spread between them. When you leave the shell, Kubernetes deletes the temporary Pod.

## DNS names

The name `notes` works because the cluster runs a DNS server, CoreDNS, and every Service gets a DNS name: `<service>.<namespace>.svc.cluster.local`. The `search` line in `/etc/resolv.conf` lets short names work. From a Pod in the same namespace, `notes` is enough. From another namespace, use `notes.default`. You can read more in [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/).

## EndpointSlices

A Service does not keep the list of Pod addresses itself. A controller watches the Pods that match the selector and writes their addresses into EndpointSlice objects. Only Pods that are ready are used:

```bash
kubectl get endpointslices -l kubernetes.io/service-name=notes
```

```text
NAME          ADDRESSTYPE   PORTS   ENDPOINTS                             AGE
notes-d8mhb   IPv4          8080    10.244.2.11,10.244.1.18,10.244.1.15   0s
```

When a Pod is replaced, the EndpointSlice changes, and traffic goes to the new Pod. If a Service does not answer, check this list first: if it is empty, the selector matches no ready Pods. The Debugging chapter shows this case.

## NodePort

A `NodePort` Service is also a ClusterIP Service, but in addition it opens the same port on every node, from the range 30000 to 32767. Save this as `notes-nodeport.yaml`:

```yaml
apiVersion: v1
kind: Service
metadata:
  name: notes-nodeport
spec:
  type: NodePort
  selector:
    app: notes
  ports:
    - port: 80
      targetPort: 8080
      nodePort: 30080
```

If you leave out `nodePort`, Kubernetes picks a free port. Apply the file and find the IP addresses of the nodes:

```bash
kubectl apply -f notes-nodeport.yaml
kubectl get nodes -o custom-columns=NAME:.metadata.name,IP:.status.addresses[0].address
```

```text
service/notes-nodeport created
NAME                 IP
kind-control-plane   172.18.0.2
kind-worker          172.18.0.4
kind-worker2         172.18.0.3
```

The kind nodes are Docker containers. On Linux, your computer can reach their IPs, so `curl 172.18.0.4:30080` reaches the app through any node. On macOS and Windows, Docker runs inside a virtual machine and the node IPs are not reachable from your computer. Running curl inside a node container works on every system:

```bash
docker exec kind-control-plane curl -s localhost:30080
```

```text
Hello from notes 1.0 on notes-b64646465-qcgtk
```

## LoadBalancer

A NodePort Service is simple, but clients need to know a node IP and a high port number. A `LoadBalancer` Service asks the cloud provider for an external load balancer with its own IP address. On a managed cluster this is a real cloud load balancer, as you will see in the A Managed Cluster chapter. kind has no cloud, so the Service waits forever with `EXTERNAL-IP` set to `<pending>`. The [cloud-provider-kind](https://github.com/kubernetes-sigs/cloud-provider-kind) tool fills that gap: it runs on your computer, watches your kind clusters, and starts a small Envoy proxy container for each LoadBalancer Service.

On macOS, install it with `brew install cloud-provider-kind`. On Linux and Windows, download the archive for your system from the [v0.12.0 release page](https://github.com/kubernetes-sigs/cloud-provider-kind/releases/tag/v0.12.0). For example, on Linux on an x86 machine:

```bash
curl -LO https://github.com/kubernetes-sigs/cloud-provider-kind/releases/download/v0.12.0/cloud-provider-kind_0.12.0_linux_amd64.tar.gz
tar -xzf cloud-provider-kind_0.12.0_linux_amd64.tar.gz cloud-provider-kind
sudo install cloud-provider-kind /usr/local/bin/
```

Start it in a second terminal and leave it running. By default it also installs the Gateway API into your cluster. The Gateway API chapter installs its own version, so turn that part off:

```bash
cloud-provider-kind --gateway-channel disabled
```

On macOS you need `sudo cloud-provider-kind --gateway-channel disabled`, and on Windows a terminal opened with "Run as administrator". Then create a LoadBalancer Service. This time, let `kubectl expose` build it from the Deployment, with the same selector and ports as in your files, and check it after a few seconds:

```bash
kubectl expose deployment notes --name=notes-lb --type=LoadBalancer --port=80 --target-port=8080
kubectl get service notes-lb
```

```text
service/notes-lb exposed
NAME       TYPE           CLUSTER-IP      EXTERNAL-IP   PORT(S)        AGE
notes-lb   LoadBalancer   10.96.225.235   172.18.0.5    80:30417/TCP   15s
```

The Service now has an external IP, and it also got a node port, 30417, because a LoadBalancer Service builds on a NodePort Service. On Linux, `curl 172.18.0.5` reaches the app on port 80. On macOS and Windows that IP is inside the Docker virtual machine. cloud-provider-kind publishes the load balancer port on your computer instead. Find it with `docker ps`:

```bash
docker ps --filter name=kindccm --format "table {{.Names}}\t{{.Ports}}"
```

```text
NAMES                  PORTS
kindccm-e80384ed04b4   0.0.0.0:32769->80/tcp, 0.0.0.0:32770->10000/tcp, [::]:32770->10000/tcp
```

Port 80 of the load balancer is published as port 32769, so `curl localhost:32769` reaches the app. Your port number will be different.

>{notice} Each LoadBalancer Service on a cloud costs money, because each one creates a separate load balancer. To send traffic for many applications through one entry point, use the Gateway API, covered in its own chapter.

The rest of the book uses the ClusterIP Service `notes`. Delete the two extra Services with `kubectl delete service notes-lb notes-nodeport`, and stop cloud-provider-kind with `Ctrl+C`.

## port-forward to a Service

To reach a ClusterIP Service from your own computer while you work, use `kubectl port-forward` with the Service. This forwards local port 8080 to port 80 of the Service. The output shows 8080 on both sides, because kubectl connects to the Pod port behind the Service:

```bash
kubectl port-forward service/notes 8080:80
```

```text
Forwarding from 127.0.0.1:8080 -> 8080
Forwarding from [::1]:8080 -> 8080
```

In a second terminal:

```bash
curl localhost:8080
```

```text
Hello from notes 1.0 on notes-b64646465-j279s
```

Unlike a real Service, port-forward connects to one Pod and does not spread the load. Use it for testing only, and press `Ctrl+C` to stop it.

## Headless Services

If you set `clusterIP: None`, you get a headless Service: it has no virtual IP, and its DNS name returns the IPs of the Pods themselves. The Storage and StatefulSets chapter uses one so that each PostgreSQL Pod gets its own DNS name. The [Service](https://kubernetes.io/docs/concepts/services-networking/service/) page in the Kubernetes docs covers all the options. Your app now has a stable address. In the next chapter, you change its settings without building a new image, with ConfigMaps and Secrets.
