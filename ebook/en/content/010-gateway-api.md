# Gateway API

A `LoadBalancer` Service gives one Service its own external IP address, and it forwards TCP traffic without looking at it. A web application needs more: many sites on one IP address, routing by host name and path, TLS, and a way to send part of the traffic to a new version. The **Gateway API** is the Kubernetes API for this kind of HTTP routing, and in this chapter you use it to send traffic from outside the cluster to the notes app.

You need the kind cluster with the `notes` Deployment and Service from the earlier chapters, and `cloud-provider-kind` running as shown in the Services chapter.

## The Gateway API objects

The Gateway API splits the work into three objects, so that the people who run the cluster and the people who deploy applications each manage their own part:

- A **GatewayClass** says which controller handles Gateways, for example Envoy Gateway. A cluster usually has one or two, set up by the cluster administrator.
- A **Gateway** is an entry point for traffic: an address with one or more **listeners** (a port and a protocol, such as HTTP on port 80). The controller creates a load balancer for it.
- An **HTTPRoute** attaches to a Gateway and says where requests go, based on the host name, the path, headers and more. Application teams usually own the routes.

<!-- diagram: gateway-api-objects: a client sends a request to the Gateway (created from GatewayClass eg), the HTTPRoute matches host notes.example.com and forwards it to the notes Service, which sends it to the notes Pods -->

The Gateway API object types are added to a cluster with **CustomResourceDefinitions** (CRDs), which teach the API server new kinds of objects, and a controller watches those objects and does the work. Many projects implement the Gateway API. This book uses Envoy Gateway, which runs the Envoy proxy.

## Installing Envoy Gateway

The Services chapter started `cloud-provider-kind` with `--gateway-channel disabled`. That flag keeps cloud-provider-kind from installing its own Gateway API support, so Envoy Gateway owns it. If you started it without the flag, stop it with `Ctrl+C` and start it again with `cloud-provider-kind --gateway-channel disabled`.

Envoy Gateway is installed with a Helm chart. Helm is a package manager for Kubernetes, and the Helm and Kustomize chapter explains it. For now you only need this one command, from the [Envoy Gateway install guide](https://gateway.envoyproxy.io/v1.10/install/install-helm/). It installs the Gateway API CRDs, the Envoy Gateway CRDs and the Envoy Gateway controller into the `envoy-gateway-system` namespace:

```bash
helm install eg oci://docker.io/envoyproxy/gateway-helm --version v1.10.0 -n envoy-gateway-system --create-namespace
```

```text
Pulled: docker.io/envoyproxy/gateway-helm:v1.10.0
Digest: sha256:dcb82a14c04b426615a71d97222c7edf9f5ff58b800d241e71ac5784ae6dc7b7
NAME: eg
LAST DEPLOYED: Tue Dec  8 23:40:01 2026
NAMESPACE: envoy-gateway-system
STATUS: deployed
...
```

Wait until the controller is ready:

```bash
kubectl wait --timeout=5m -n envoy-gateway-system deployment/envoy-gateway --for=condition=Available
```

```text
deployment.apps/envoy-gateway condition met
```

`kubectl api-resources --api-group=gateway.networking.k8s.io` now lists the new object types, such as `gatewayclasses`, `gateways` and `httproutes`.

## GatewayClass and Gateway

Save the GatewayClass as `gatewayclass.yaml`. The `controllerName` is the name Envoy Gateway looks for:

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: GatewayClass
metadata:
  name: eg
spec:
  controllerName: gateway.envoyproxy.io/gatewayclass-controller
```

```bash
kubectl apply -f gatewayclass.yaml
kubectl get gatewayclass
```

```text
gatewayclass.gateway.networking.k8s.io/eg created
NAME   CONTROLLER                                      ACCEPTED   AGE
eg     gateway.envoyproxy.io/gatewayclass-controller   True       0s
```

`ACCEPTED True` means the controller has taken the class. Now save a Gateway with one HTTP listener as `notes-gateway.yaml`:

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata:
  name: notes-gateway
spec:
  gatewayClassName: eg
  listeners:
    - name: http
      protocol: HTTP
      port: 80
```

```bash
kubectl apply -f notes-gateway.yaml
kubectl wait --for=condition=Programmed gateway/notes-gateway
kubectl get gateway
```

```text
gateway.gateway.networking.k8s.io/notes-gateway created
gateway.gateway.networking.k8s.io/notes-gateway condition met
NAME            CLASS   ADDRESS      PROGRAMMED   AGE
notes-gateway   eg      172.18.0.5   True         11s
```

For this Gateway, Envoy Gateway started an Envoy Pod and a `LoadBalancer` Service in the `envoy-gateway-system` namespace, and cloud-provider-kind gave that Service the address `172.18.0.5`. On a cloud cluster, the address comes from the cloud load balancer.

## Routing to the notes app

Save the route as `notes-route.yaml`. It sends every request for `notes.example.com` to port 80 of the `notes` Service:

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: notes
spec:
  parentRefs:
    - name: notes-gateway
  hostnames:
    - notes.example.com
  rules:
    - backendRefs:
        - name: notes
          port: 80
```

Apply it, save the Gateway address in a variable, and send a few requests. You do not own `notes.example.com`, so curl sends the host name in the `Host` header:

```bash
kubectl apply -f notes-route.yaml
GATEWAY_HOST=$(kubectl get gateway notes-gateway -o jsonpath='{.status.addresses[0].value}')
for i in 1 2 3; do curl -s -H "Host: notes.example.com" http://$GATEWAY_HOST/; done
```

```text
Hi from notes 1.0 on notes-76c948457b-bwnkj
Hi from notes 1.0 on notes-76c948457b-sbs88
Hi from notes 1.0 on notes-76c948457b-bwnkj
```

The requests reach different Pods through the `notes` Service. A request with another host name, such as `other.example.com`, matches no route, and Envoy answers with `404 Not Found`.

>{notice} On macOS and Windows, Docker runs in a virtual machine and the Gateway address is not reachable from your terminal. Forward a local port to the Envoy Service instead, and use `localhost:8888` in place of `$GATEWAY_HOST`: `kubectl -n envoy-gateway-system port-forward $(kubectl get svc -n envoy-gateway-system -l gateway.envoyproxy.io/owning-gateway-name=notes-gateway -o name) 8888:80`.

## Routing by path

To try path routing and traffic splitting, run version 2.0 of the app next to version 1.0. Create it with a different label, `app: notes-v2`, so the `notes` Service does not select its Pods:

```bash
kubectl create deployment notes-v2 --image=notes:2.0 --port=8080
kubectl expose deployment notes-v2 --port=80 --target-port=8080
```

`kubectl create deployment` sets the `app: notes-v2` label for you. This Deployment has no ConfigMap and no database, so it greets with `Hello` and keeps notes in memory. That is fine for a demo.

Now add a rule to `notes-route.yaml` that sends paths starting with `/v2` to the new Service. The `URLRewrite` filter removes the `/v2` prefix, because the app itself serves `/`. Rules are matched by the most specific match, and the rule without `matches` catches everything else. Replace the `rules` section with:

```yaml
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /v2
      filters:
        - type: URLRewrite
          urlRewrite:
            path:
              type: ReplacePrefixMatch
              replacePrefixMatch: /
      backendRefs:
        - name: notes-v2
          port: 80
    - backendRefs:
        - name: notes
          port: 80
```

```bash
kubectl apply -f notes-route.yaml
curl -s -H "Host: notes.example.com" http://$GATEWAY_HOST/v2
curl -s -H "Host: notes.example.com" http://$GATEWAY_HOST/
```

```text
httproute.gateway.networking.k8s.io/notes configured
Hello from notes 2.0 on notes-v2-ffc7cbd7c-tv2jn
Hi from notes 1.0 on notes-76c948457b-wlk7s
```

## Splitting traffic by weight

A route can send a share of the requests to each backend. This lets you try a new version on a small part of your users before you move everyone to it, which is called a canary release. Change the last rule so 80% of the requests go to 1.0 and 20% to 2.0:

```yaml
    - backendRefs:
        - name: notes
          port: 80
          weight: 80
        - name: notes-v2
          port: 80
          weight: 20
```

Apply it and send 100 requests, counting the answers:

```bash
kubectl apply -f notes-route.yaml
for i in $(seq 100); do curl -s -H "Host: notes.example.com" http://$GATEWAY_HOST/ | cut -d" " -f1-4; done | sort | uniq -c
```

```text
     22 Hello from notes 2.0
     78 Hi from notes 1.0
```

The split is close to 80/20. To finish the release, you change the weights step by step until 2.0 gets all the traffic.

## TLS with cert-manager

For HTTPS, you add a listener on port 443 that ends TLS at the Gateway with a certificate from a Secret. The `notes` route does not name a listener in its `parentRefs`, so it attaches to both. In production, [cert-manager](https://cert-manager.io/docs/usage/gateway/) gets the certificate for you: you install it with its Gateway API support turned on, create a `ClusterIssuer` for Let's Encrypt, and add one annotation to the Gateway. cert-manager then creates the Secret named in `certificateRefs` and renews it before it expires. In `notes-gateway.yaml`, add the annotation `cert-manager.io/cluster-issuer: letsencrypt` under `metadata.annotations`, and add a second listener under `listeners`:

```yaml
    - name: https
      protocol: HTTPS
      port: 443
      hostname: notes.example.com
      tls:
        mode: Terminate
        certificateRefs:
          - name: notes-example-com-tls
```

Let's Encrypt only issues certificates for domains you own. On kind, create a self-signed certificate yourself, store it in the Secret, and apply the Gateway (the annotation does nothing without cert-manager):

```bash
openssl req -x509 -newkey rsa:2048 -nodes -keyout tls.key -out tls.crt -days 30 \
  -subj "/CN=notes.example.com" -addext "subjectAltName=DNS:notes.example.com"
kubectl create secret tls notes-example-com-tls --cert=tls.crt --key=tls.key
kubectl apply -f notes-gateway.yaml
curl -s -k --resolve notes.example.com:443:$GATEWAY_HOST https://notes.example.com/
```

```text
secret/notes-example-com-tls created
gateway.gateway.networking.k8s.io/notes-gateway configured
Hi from notes 1.0 on notes-76c948457b-sbs88
```

`--resolve` makes curl connect to the Gateway address for `notes.example.com`, and `-k` accepts the self-signed certificate.

## Ingress and the ingress-nginx retirement

Before the Gateway API, Kubernetes used the **Ingress** object (`networking.k8s.io/v1`) for HTTP routing, and you will still find it in many guides and clusters. An Ingress has rules with a host, a path and a backend Service, and it needs an Ingress controller to work. Ingress is stable and still part of Kubernetes, but it is frozen: it only covers host and path routing and TLS, and everything else, such as weights or header matching, was added with controller-specific annotations. The most used controller, ingress-nginx, was retired by the Kubernetes project: it stopped receiving updates and security fixes in March 2026, its last release was controller-v1.15.1, and its repository is archived ([announcement](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/)). If you run ingress-nginx, plan a move to the Gateway API. The [ingress2gateway](https://github.com/kubernetes-sigs/ingress2gateway) tool converts Ingress objects into Gateway API objects to help with that.

## Cleaning up

Put `notes-route.yaml` back to its first version, with one rule to the `notes` Service, and apply it. Then delete version 2.0 with `kubectl delete deployment,service notes-v2`. Keep Envoy Gateway and the `notes-gateway` Gateway if you want to reach the app from outside in later chapters. The [Gateway API docs](https://gateway-api.sigs.k8s.io/) cover the other route types and features. In the next chapter you tell Kubernetes how to check that the notes app is healthy and how much CPU and memory it needs.
